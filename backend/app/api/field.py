"""I2 — application mobile terrain : envois hors ligne idempotents, photos, kits, données de démarrage."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles, residency_guard
from app.models import Alert, Animal, Organization, Role, Sample, Site, User
from app.models_features import HealthEvent
from app.models_interfaces import FieldSubmission, Kit, SampleMedia
from app.services import passport
from app.services.surveillance import recompute_site_risk

router = APIRouter(prefix="/field", tags=["Application mobile terrain"])
WRITERS = (Role.OWNER, Role.ADMIN, Role.SCIENTIST, Role.VETERINARIAN, Role.FARMER)
SAMPLE_TYPES = ["water", "air", "surface", "feces", "feather", "swab", "tissue", "blood", "soil", "leaf"]
KIT_FOR_TYPE = {"water_filter": "water", "air_sampler": "air", "swab": "swab", "tissue": "tissue"}
MAX_PHOTO = 8 * 1024 * 1024
TRAIT_KEYS = {"weight_kg", "eggs_per_week", "milk_l_per_day", "body_condition", "litter_size", "notes"}


class FieldSample(BaseModel):
    kit_barcode: str | None = Field(default=None, max_length=80)
    sample_type: str
    site_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    host_species: str | None = None
    consent_data_sharing: bool = False
    notes: str = Field(default="", max_length=2000)


class FieldTraits(BaseModel):
    animal_id: int
    traits: dict[str, Any] = {}
    disease: str | None = Field(default=None, max_length=200)
    outcome: Literal["sick", "died", "recovered", "exposed_healthy"] | None = None

    @model_validator(mode="after")
    def check(self):
        unknown = set(self.traits) - TRAIT_KEYS
        if unknown:
            raise ValueError(f"Caractères inconnus : {', '.join(sorted(unknown))}")
        for k, v in self.traits.items():
            if k != "notes" and (not isinstance(v, (int, float)) or v < 0):
                raise ValueError(f"{k} doit être un nombre positif")
        if bool(self.disease) != bool(self.outcome):
            raise ValueError("Maladie et issue vont ensemble")
        return self


class FieldObservation(BaseModel):
    site_id: int
    mortality_reported: bool | None = None
    dead_animals: int | None = Field(default=None, ge=0)
    symptoms: list[str] = []
    notes: str = Field(default="", max_length=2000)


class SubmissionIn(BaseModel):
    client_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    kind: Literal["sample", "traits", "observation"]
    captured_at: datetime | None = None
    sample: FieldSample | None = None
    traits: FieldTraits | None = None
    observation: FieldObservation | None = None

    @model_validator(mode="after")
    def one_payload(self):
        if getattr(self, self.kind) is None:
            raise ValueError(f"Le champ « {self.kind} » est requis pour ce type d'envoi")
        return self


def _code_for(org_id: int, captured: datetime) -> str:
    return f"TER-{org_id}-{captured.strftime('%Y%m%d-%H%M%S')}"


@router.get("/bootstrap")
def bootstrap(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tout ce que l'application garde en cache pour travailler sans réseau."""
    org_id = org_scope(user)
    org = db.get(Organization, org_id)
    sites = list(db.scalars(select(Site).where(Site.org_id == org_id).order_by(Site.name)))
    alerts = list(db.scalars(select(Alert).where(Alert.org_id == org_id, Alert.status.notin_(["dismissed", "closed"]))
                             .order_by(Alert.id.desc()).limit(10)))
    animals = list(db.scalars(select(Animal).where(Animal.org_id == org_id).order_by(Animal.tag).limit(500)))
    site_names = {s.id: s.name for s in sites}
    return {
        "organization": {"id": org_id, "name": org.name if org else ""},
        "user": {"name": user.full_name or user.email, "role": user.role},
        "sites": [{"id": s.id, "name": s.name, "species": s.species, "risk_level": s.risk_level,
                   "risk_score": s.risk_score, "latitude": s.latitude, "longitude": s.longitude} for s in sites],
        "alerts": [{"id": a.id, "level": a.level, "title": a.title, "site": site_names.get(a.site_id),
                    "status": a.status, "recommendations": a.recommendations or [], "created_at": a.created_at}
                   for a in alerts],
        "animals": [{"id": a.id, "tag": a.tag, "species": a.species, "sex": a.sex, "breed": a.breed,
                     "traits": a.traits or {}} for a in animals],
        "sample_types": SAMPLE_TYPES,
        "generated_at": datetime.now(timezone.utc),
    }


@router.get("/kits/{barcode}")
def check_kit(barcode: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    kit = db.scalar(select(Kit).where(Kit.barcode == barcode.strip()))
    if not kit:
        return {"known": False, "message": "Code inconnu : il sera enregistré tel quel comme code d'échantillon."}
    if kit.status == "used":
        return {"known": True, "usable": False, "kit_type": kit.kit_type, "message": "Ce kit a déjà été utilisé."}
    if kit.sold_to_org_id not in (None, org_id):
        return {"known": True, "usable": False, "kit_type": kit.kit_type, "message": "Ce kit appartient à une autre organisation."}
    return {"known": True, "usable": True, "kit_type": kit.kit_type,
            "suggested_sample_type": KIT_FOR_TYPE.get(kit.kit_type), "message": "Kit reconnu et disponible."}


@router.post("/submissions")
def submit(body: SubmissionIn, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db),
           _: User = Depends(residency_guard)):
    """Un envoi déjà reçu (même client_id) renvoie le résultat d'origine : la synchronisation peut être rejouée."""
    org_id = org_scope(user)
    prev = db.scalar(select(FieldSubmission).where(FieldSubmission.org_id == org_id,
                                                   FieldSubmission.client_id == body.client_id))
    if prev:
        return {"duplicate": True, "kind": prev.kind, "entity_id": prev.entity_id}

    captured = body.captured_at or datetime.now(timezone.utc)
    if captured.tzinfo is None:
        captured = captured.replace(tzinfo=timezone.utc)
    result: dict[str, Any] = {}

    if body.kind == "sample":
        f = body.sample
        if f.sample_type not in SAMPLE_TYPES:
            raise HTTPException(422, f"Type d'échantillon inconnu : {f.sample_type}")
        site = get_owned(db, Site, f.site_id, user) if f.site_id else None
        kit = db.scalar(select(Kit).where(Kit.barcode == f.kit_barcode.strip())) if f.kit_barcode else None
        if kit and (kit.status == "used" or kit.sold_to_org_id not in (None, org_id)):
            raise HTTPException(409, "Ce kit n'est pas utilisable (déjà utilisé ou appartenant à une autre organisation)")
        code = (f.kit_barcode or "").strip() or _code_for(org_id, captured)
        if not re.fullmatch(r"[A-Za-z0-9._\-/]{1,80}", code):
            raise HTTPException(422, "Code-barres illisible")
        org = db.get(Organization, org_id)
        s = Sample(org_id=org_id, created_by=user.id, code=code, sample_type=f.sample_type,
                   site_id=site.id if site else None, host_species=f.host_species or (site.species if site else None),
                   latitude=f.latitude if f.latitude is not None else (site.latitude if site else None),
                   longitude=f.longitude if f.longitude is not None else (site.longitude if site else None),
                   country=(org.country if org else None), collected_at=captured,
                   consent_data_sharing=f.consent_data_sharing, status="collected",
                   metadata_json={"source": "mobile", "kit_barcode": f.kit_barcode, "gps_accuracy_m": f.accuracy_m,
                                  "notes": f.notes, "client_id": body.client_id})
        db.add(s)
        db.flush()
        if kit:
            from app.services.partners import on_kit_used

            kit.status, kit.sample_id, kit.sold_to_org_id = "used", s.id, org_id
            on_kit_used(db, kit, org_id)
        passport.append(db, s, "collected", code=s.code, type=s.sample_type, country=s.country,
                        consent=s.consent_data_sharing, permit=s.access_permit_ref, source="mobile")
        entity_id = s.id
        result = {"sample_id": s.id, "code": s.code}

    elif body.kind == "traits":
        t = body.traits
        a = get_owned(db, Animal, t.animal_id, user)
        if t.traits:
            history = list((a.traits or {}).get("_history", []))[-49:]
            history.append({"at": captured.isoformat(), **t.traits})
            a.traits = {**(a.traits or {}), **t.traits, "_history": history}
        if t.disease:
            db.add(HealthEvent(org_id=org_id, animal_id=a.id, disease=t.disease, outcome=t.outcome, observed_at=captured))
        entity_id = a.id
        result = {"animal_id": a.id, "tag": a.tag}

    else:
        o = body.observation
        site = get_owned(db, Site, o.site_id, user)
        ctx = dict(site.context or {})
        if o.mortality_reported is not None:
            ctx["mortality_reported"] = o.mortality_reported
        obs = list(ctx.get("field_observations", []))[-19:]
        obs.append({"at": captured.isoformat(), "dead": o.dead_animals, "symptoms": o.symptoms, "notes": o.notes,
                    "by": user.id})
        ctx["field_observations"] = obs
        site.context = ctx
        risk = recompute_site_risk(db, site)
        entity_id = site.id
        result = {"site_id": site.id, "risk_level": risk.level, "risk_score": risk.score}

    db.add(FieldSubmission(org_id=org_id, client_id=body.client_id, kind=body.kind, entity_id=entity_id,
                           user_id=user.id, captured_at=captured))
    audit(db, user, "field_submission", body.kind, entity_id, client_id=body.client_id)
    db.commit()
    return {"duplicate": False, "kind": body.kind, "entity_id": entity_id, **result}


@router.post("/samples/{sample_id}/photo", status_code=201)
async def upload_photo(sample_id: int, file: UploadFile = File(...), user: User = Depends(require_roles(*WRITERS)),
                       db: Session = Depends(get_db)):
    s = get_owned(db, Sample, sample_id, user)
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(415, "Seules les images sont acceptées")
    data = await file.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise HTTPException(413, "Photo trop lourde (8 Mo au maximum)")
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(SampleMedia).where(SampleMedia.sample_id == s.id, SampleMedia.sha256 == digest))
    if existing:
        return {"id": existing.id, "sha256": digest, "duplicate": True}
    ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(file.content_type, ".img")
    folder = Path(get_settings().storage_dir) / f"org_{s.org_id}" / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"sample_{s.id}_{digest[:16]}{ext}"
    path.write_bytes(data)
    m = SampleMedia(org_id=s.org_id, sample_id=s.id, path=str(path), content_type=file.content_type,
                    size=len(data), sha256=digest)
    db.add(m)
    db.flush()
    audit(db, user, "sample_photo", "sample", s.id, sha256=digest)
    db.commit()
    return {"id": m.id, "sha256": digest, "duplicate": False}


@router.get("/samples/{sample_id}/photos")
def list_photos(sample_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_owned(db, Sample, sample_id, user)
    return [{"id": m.id, "content_type": m.content_type, "size": m.size, "sha256": m.sha256, "created_at": m.created_at}
            for m in db.scalars(select(SampleMedia).where(SampleMedia.sample_id == s.id))]
