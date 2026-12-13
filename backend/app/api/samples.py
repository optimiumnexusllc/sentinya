import hashlib
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles, residency_guard
from app.models import Analysis, Detection, Organization, Role, Sample, Site, User
from app.pipelines.registry import PIPELINES, pipeline_for
from app.schemas import (
    AnalysisIn,
    AnalysisOut,
    DetectionOut,
    DetectionsIngest,
    SampleIn,
    SampleOut,
)
from app.science.fastq_qc import compute_qc
from app.services import passport
from app.services.surveillance import ingest_detections

router = APIRouter(tags=["Échantillons et analyses"])
WRITERS = (Role.OWNER, Role.ADMIN, Role.SCIENTIST, Role.VETERINARIAN, Role.FARMER)


@router.post("/samples", response_model=SampleOut, status_code=201)
def create_sample(body: SampleIn, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db),
                  _: User = Depends(residency_guard)):
    org_id = org_scope(user)
    if body.site_id:
        get_owned(db, Site, body.site_id, user)
    s = Sample(org_id=org_id, created_by=user.id, **body.model_dump())
    db.add(s)
    db.flush()
    passport.append(db, s, "collected", code=s.code, type=s.sample_type, country=s.country,
                    consent=s.consent_data_sharing, permit=s.access_permit_ref)
    audit(db, user, "create_sample", "sample", s.id, code=s.code)
    db.commit()
    return s


@router.get("/samples", response_model=list[SampleOut])
def list_samples(site_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Sample).where(Sample.org_id == org_scope(user))
    if site_id:
        q = q.where(Sample.site_id == site_id)
    return list(db.scalars(q.order_by(Sample.id.desc())))


@router.get("/samples/{sample_id}", response_model=SampleOut)
def get_sample(sample_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_owned(db, Sample, sample_id, user)


@router.post("/samples/{sample_id}/reads", response_model=AnalysisOut, status_code=201)
async def upload_reads(sample_id: int, file: UploadFile = File(...), user: User = Depends(require_roles(*WRITERS)),
                       db: Session = Depends(get_db), _: User = Depends(residency_guard)):
    """Dépôt d'un fichier FASTQ (.fastq ou .fastq.gz) : contrôle qualité immédiat."""
    settings = get_settings()
    sample = get_owned(db, Sample, sample_id, user)
    org = db.get(Organization, sample.org_id)
    if org.analysis_credits <= 0:
        raise HTTPException(402, "Crédits d'analyse épuisés")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Fichier trop volumineux")
    folder = Path(settings.storage_dir) / f"org_{sample.org_id}" / f"sample_{sample.id}"
    folder.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "reads.fastq").name
    path = folder / safe_name
    path.write_bytes(data)
    sample.raw_file_path = str(path)
    sample.status = "sequenced"

    qc = compute_qc(data, sample.platform)
    pipe = PIPELINES["qc-builtin"]
    a = Analysis(org_id=sample.org_id, sample_id=sample.id, kind="qc", pipeline=pipe.key,
                 pipeline_version=pipe.version, status="completed" if qc.passed else "needs_review",
                 result={**qc.to_dict(), "input_sha256": hashlib.sha256(data).hexdigest()},
                 created_by=user.id, completed_at=datetime.now(timezone.utc))
    org.analysis_credits -= 1
    db.add(a)
    db.flush()
    passport.append(db, sample, "sequenced", input_sha256=a.result["input_sha256"], qc_passed=qc.passed)
    audit(db, user, "upload_reads", "sample", sample.id, bytes=len(data), qc_passed=qc.passed)
    db.commit()
    return a


@router.post("/analyses", response_model=AnalysisOut, status_code=201)
def queue_analysis(body: AnalysisIn, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    sample = get_owned(db, Sample, body.sample_id, user)
    pipe = pipeline_for(body.kind, sample.platform)
    if not pipe:
        raise HTTPException(400, f"Aucun pipeline validé pour {body.kind} / {sample.platform}")
    a = Analysis(org_id=sample.org_id, sample_id=sample.id, kind=body.kind, pipeline=pipe.key,
                 pipeline_version=pipe.version, status="queued", params=body.params, created_by=user.id)
    db.add(a)
    db.flush()
    from app.services.partners import on_analysis

    on_analysis(db, a)
    audit(db, user, "queue_analysis", "analysis", a.id, pipeline=pipe.key)
    db.commit()
    return a


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(status: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Analysis).where(Analysis.org_id == org_scope(user))
    if status:
        q = q.where(Analysis.status == status)
    return list(db.scalars(q.order_by(Analysis.id.desc())))


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_owned(db, Analysis, analysis_id, user)


@router.get("/analyses/{analysis_id}/detections", response_model=list[DetectionOut])
def list_detections(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned(db, Analysis, analysis_id, user)
    return list(db.scalars(select(Detection).where(Detection.analysis_id == analysis_id)))


@router.post("/analyses/{analysis_id}/results", response_model=AnalysisOut)
def post_results(analysis_id: int, body: DetectionsIngest, user: User = Depends(require_roles(*WRITERS)),
                 db: Session = Depends(get_db)):
    """Point d'entrée des workers de pipelines : enregistre les détections et met à jour le risque."""
    a = get_owned(db, Analysis, analysis_id, user)
    if a.status == "completed":
        raise HTTPException(409, "Résultats déjà enregistrés pour cette analyse")
    ingest_detections(db, a, [d.model_dump() for d in body.detections], body.qc_passed, user, body.pipeline_version)
    db.commit()
    return a


@router.post("/samples/{sample_id}/withdraw-consent", response_model=SampleOut)
def withdraw_consent(sample_id: int, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.FARMER, Role.SCIENTIST)),
                     db: Session = Depends(get_db)):
    """F6 — retrait du consentement : l'échantillon n'entrera plus dans aucun nouveau jeu de données."""
    sample = get_owned(db, Sample, sample_id, user)
    sample.consent_data_sharing = False
    passport.append(db, sample, "consent_withdrawn", by_user=user.id)
    audit(db, user, "withdraw_consent", "sample", sample.id)
    db.commit()
    return sample
