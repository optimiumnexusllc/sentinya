"""F1 — Agent embarqué hors ligne : enregistrement des postes de terrain et synchronisation idempotente."""
import hashlib
import hmac
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles, residency_guard
from app.models import Analysis, Organization, Role, Sample, Site, User
from app.models_features import EdgeDevice, EdgeRecord
from app.schemas import DetectionIn, SampleIn
from app.services import passport
from app.services.surveillance import ingest_detections

router = APIRouter(prefix="/edge", tags=["Agent embarqué hors ligne"])


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class DeviceIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class EdgeRecordIn(BaseModel):
    local_id: str = Field(min_length=1, max_length=80)
    analyzed_at: datetime | None = None
    sample: SampleIn
    qc: dict = {}
    detections: list[DetectionIn] = []
    pipeline_version: str = "edge-0.1.0"
    offline_report: str = ""


class SyncIn(BaseModel):
    device_id: int
    records: list[EdgeRecordIn] = Field(max_length=500)


@router.post("/devices", status_code=201)
def register_device(body: DeviceIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.SCIENTIST)),
                    db: Session = Depends(get_db)):
    key = "edge_" + secrets.token_urlsafe(32)
    dev = EdgeDevice(org_id=org_scope(user), name=body.name, key_hash=_hash(key))
    db.add(dev)
    db.flush()
    audit(db, user, "register_edge_device", "edge_device", dev.id, name=body.name)
    db.commit()
    # La clé n'est affichée qu'une seule fois : seule son empreinte est conservée.
    return {"id": dev.id, "name": dev.name, "device_key": key}


@router.get("/devices")
def list_devices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    devs = db.scalars(select(EdgeDevice).where(EdgeDevice.org_id == org_scope(user)).order_by(EdgeDevice.id))
    return [{"id": d.id, "name": d.name, "records_synced": d.records_synced, "last_sync_at": d.last_sync_at,
             "created_at": d.created_at} for d in devs]


@router.post("/sync")
def sync(body: SyncIn, x_device_key: str = Header(...), user: User = Depends(require_roles(
        Role.OWNER, Role.ADMIN, Role.SCIENTIST, Role.VETERINARIAN, Role.FARMER)), db: Session = Depends(get_db),
         _: User = Depends(residency_guard)):
    dev = get_owned(db, EdgeDevice, body.device_id, user)
    if not hmac.compare_digest(dev.key_hash, _hash(x_device_key)):
        raise HTTPException(401, "Clé de poste invalide")
    org = db.get(Organization, dev.org_id)
    created, skipped, deferred = [], [], []

    for rec in body.records:
        if db.scalar(select(EdgeRecord).where(EdgeRecord.device_id == dev.id, EdgeRecord.local_id == rec.local_id)):
            skipped.append(rec.local_id)
            continue
        if org.analysis_credits <= 0:
            deferred.append(rec.local_id)
            continue
        if rec.sample.site_id:
            get_owned(db, Site, rec.sample.site_id, user)
        sample = Sample(org_id=dev.org_id, created_by=user.id, status="sequenced",
                        **rec.sample.model_dump())
        db.add(sample)
        db.flush()
        passport.append(db, sample, "collected", code=sample.code, source="edge", device_id=dev.id,
                        consent=sample.consent_data_sharing, permit=sample.access_permit_ref)
        now = datetime.now(timezone.utc)
        if rec.qc:
            db.add(Analysis(org_id=dev.org_id, sample_id=sample.id, kind="qc", pipeline="qc-builtin",
                            pipeline_version=rec.pipeline_version, result={**rec.qc, "source": "edge"},
                            status="completed" if rec.qc.get("passed") else "needs_review", created_by=user.id,
                            created_at=rec.analyzed_at or now, completed_at=rec.analyzed_at or now))
        analysis_id = None
        if rec.detections:
            a = Analysis(org_id=dev.org_id, sample_id=sample.id, kind="pathogen_panel", pipeline="pathogen-panel",
                         pipeline_version=rec.pipeline_version, status="running", created_by=user.id,
                         params={"source": "edge", "device_id": dev.id}, created_at=rec.analyzed_at or now)
            db.add(a)
            db.flush()
            ingest_detections(db, a, [d.model_dump() for d in rec.detections], bool(rec.qc.get("passed", True)), user)
            a.report = rec.offline_report or None
            analysis_id = a.id
        org.analysis_credits -= 1
        db.add(EdgeRecord(org_id=dev.org_id, device_id=dev.id, local_id=rec.local_id, sample_id=sample.id,
                          analysis_id=analysis_id, offline_report=rec.offline_report, analyzed_at=rec.analyzed_at))
        created.append(rec.local_id)

    dev.records_synced += len(created)
    dev.last_sync_at = datetime.now(timezone.utc)
    audit(db, user, "edge_sync", "edge_device", dev.id, created=len(created), skipped=len(skipped), deferred=len(deferred))
    db.commit()
    return {"created": created, "skipped": skipped, "deferred": deferred}
