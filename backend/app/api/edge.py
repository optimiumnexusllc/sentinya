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
from app.models import Analysis, AuditLog, Organization, Role, Sample, Site, User
from app.models_features import EdgeDevice, EdgeRecord
from app.schemas import DetectionIn, SampleIn
from app.services import passport
from app.services.surveillance import ingest_detections

router = APIRouter(prefix="/edge", tags=["Agent embarqué hors ligne"])


REVOKED = "revoked:"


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
             "active": not d.key_hash.startswith(REVOKED), "created_at": d.created_at} for d in devs]


def _ingest(db: Session, dev: EdgeDevice, records: list[EdgeRecordIn], user: User | None) -> dict:
    """Intègre les enregistrements d'un poste ; un local_id déjà reçu est ignoré (synchronisation rejouable)."""
    org = db.get(Organization, dev.org_id)
    created, skipped, deferred = [], [], []
    for rec in records:
        if db.scalar(select(EdgeRecord).where(EdgeRecord.device_id == dev.id, EdgeRecord.local_id == rec.local_id)):
            skipped.append(rec.local_id)
            continue
        if org.analysis_credits <= 0:
            deferred.append(rec.local_id)
            continue
        if rec.sample.site_id:
            site = db.get(Site, rec.sample.site_id)
            if not site or site.org_id != dev.org_id:
                raise HTTPException(404, f"Site {rec.sample.site_id} introuvable")
        sample = Sample(org_id=dev.org_id, created_by=user.id if user else None, status="sequenced",
                        **rec.sample.model_dump())
        db.add(sample)
        db.flush()
        passport.append(db, sample, "collected", code=sample.code, source="edge", device_id=dev.id,
                        consent=sample.consent_data_sharing, permit=sample.access_permit_ref)
        now = datetime.now(timezone.utc)
        if rec.qc:
            db.add(Analysis(org_id=dev.org_id, sample_id=sample.id, kind="qc", pipeline="qc-builtin",
                            pipeline_version=rec.pipeline_version, result={**rec.qc, "source": "edge"},
                            status="completed" if rec.qc.get("passed") else "needs_review",
                            created_by=user.id if user else None,
                            created_at=rec.analyzed_at or now, completed_at=rec.analyzed_at or now))
        analysis_id = None
        if rec.detections:
            a = Analysis(org_id=dev.org_id, sample_id=sample.id, kind="pathogen_panel", pipeline="pathogen-panel",
                         pipeline_version=rec.pipeline_version, status="running", created_by=user.id if user else None,
                         params={"source": "edge", "device_id": dev.id}, created_at=rec.analyzed_at or now)
            db.add(a)
            db.flush()
            ingest_detections(db, a, [d.model_dump() for d in rec.detections], bool(rec.qc.get("passed", True)), user)
            from app.services.partners import on_analysis

            on_analysis(db, a)
            a.report = rec.offline_report or None
            analysis_id = a.id
        org.analysis_credits -= 1
        db.add(EdgeRecord(org_id=dev.org_id, device_id=dev.id, local_id=rec.local_id, sample_id=sample.id,
                          analysis_id=analysis_id, offline_report=rec.offline_report, analyzed_at=rec.analyzed_at))
        created.append(rec.local_id)
    dev.records_synced += len(created)
    dev.last_sync_at = datetime.now(timezone.utc)
    return {"created": created, "skipped": skipped, "deferred": deferred}


def _check_key(dev: EdgeDevice | None, key: str) -> EdgeDevice:
    if dev is None or dev.key_hash.startswith(REVOKED) or not hmac.compare_digest(dev.key_hash, _hash(key)):
        raise HTTPException(401, "Poste inconnu, clé invalide ou révoquée")
    return dev


@router.post("/sync")
def sync(body: SyncIn, x_device_key: str = Header(...), user: User = Depends(require_roles(
        Role.OWNER, Role.ADMIN, Role.SCIENTIST, Role.VETERINARIAN, Role.FARMER)), db: Session = Depends(get_db),
         _: User = Depends(residency_guard)):
    dev = _check_key(get_owned(db, EdgeDevice, body.device_id, user), x_device_key)
    out = _ingest(db, dev, body.records, user)
    audit(db, user, "edge_sync", "edge_device", dev.id, created=len(out["created"]), skipped=len(out["skipped"]),
          deferred=len(out["deferred"]))
    db.commit()
    return out


@router.post("/device-sync")
def device_sync(body: SyncIn, x_device_key: str = Header(...), db: Session = Depends(get_db)):
    """Synchronisation de l'application de bureau : la clé du poste suffit, sans session qui expire."""
    dev = _check_key(db.get(EdgeDevice, body.device_id), x_device_key)
    out = _ingest(db, dev, body.records, None)
    db.add(AuditLog(org_id=dev.org_id, user_id=None, action="edge_device_sync", entity="edge_device", entity_id=dev.id,
                    detail={"created": len(out["created"]), "skipped": len(out["skipped"]), "deferred": len(out["deferred"])}))
    db.commit()
    return out


@router.get("/device-status")
def device_status(x_device_id: int = Header(...), x_device_key: str = Header(...), db: Session = Depends(get_db)):
    """Permet à l'application de bureau de vérifier sa clé et d'afficher l'organisation et ses sites."""
    dev = _check_key(db.get(EdgeDevice, x_device_id), x_device_key)
    org = db.get(Organization, dev.org_id)
    sites = db.scalars(select(Site).where(Site.org_id == dev.org_id).order_by(Site.name))
    return {"device": {"id": dev.id, "name": dev.name, "records_synced": dev.records_synced},
            "organization": {"name": org.name, "credits": org.analysis_credits, "country": org.country},
            "sites": [{"id": s.id, "name": s.name, "species": s.species} for s in sites]}


@router.delete("/devices/{device_id}")
def revoke_device(device_id: int, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)),
                  db: Session = Depends(get_db)):
    dev = get_owned(db, EdgeDevice, device_id, user)
    dev.key_hash = REVOKED + secrets.token_hex(8)
    audit(db, user, "revoke_edge_device", "edge_device", dev.id)
    db.commit()
    return {"id": dev.id, "active": False}
