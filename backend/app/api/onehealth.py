"""F3 — Réseau d'alerte précoce One Health (signaux anonymisés entre organisations)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope, require_roles
from app.models import Detection, Organization, Role, Site, User
from app.science.onehealth import Signal, aggregate, cell_of, neighbours

router = APIRouter(prefix="/onehealth", tags=["Réseau One Health"])


class ConsentIn(BaseModel):
    share_signals: bool


def _signals(db: Session, days: int) -> list[Signal]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(
        select(Detection, Site)
        .join(Site, Site.id == Detection.site_id)
        .join(Organization, Organization.id == Site.org_id)
        .where(Organization.share_signals.is_(True), Detection.created_at >= since,
               Site.latitude.is_not(None), Site.longitude.is_not(None), Detection.category == "pathogen")
    ).all()
    return [Signal(s.org_id, s.id, s.site_type, s.latitude, s.longitude, d.target, d.confidence, d.notifiable)
            for d, s in rows]


@router.get("/consent")
def get_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"share_signals": db.get(Organization, org_scope(user)).share_signals}


@router.patch("/consent")
def set_consent(body: ConsentIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    org = db.get(Organization, org_scope(user))
    org.share_signals = body.share_signals
    audit(db, user, "onehealth_consent", "organization", org.id, share=body.share_signals)
    db.commit()
    return {"share_signals": org.share_signals}


@router.get("/regions")
def regions(days: int = Query(30, ge=1, le=365), cell: float = Query(1.0, ge=0.25, le=5.0),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Carte régionale anonymisée. Réservée aux organisations qui partagent elles-mêmes leurs signaux."""
    org = db.get(Organization, user.org_id) if user.org_id else None
    if user.role != Role.PLATFORM_ADMIN and not (org and org.share_signals):
        return {"cells": [], "suppressed_groups": 0, "locked": True,
                "message": "Activez le partage anonymisé de vos signaux pour accéder à la carte du réseau."}
    return {**aggregate(_signals(db, days), cell), "locked": False, "days": days}


@router.get("/nearby")
def nearby(days: int = Query(30, ge=1, le=365), cell: float = Query(1.0, ge=0.25, le=5.0),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Signaux du réseau autour de mes sites (ma cellule et les 8 voisines)."""
    org = db.get(Organization, org_scope(user))
    if not org.share_signals:
        return {"locked": True, "sites": []}
    agg = aggregate(_signals(db, days), cell)
    out = []
    for site in db.scalars(select(Site).where(Site.org_id == org.id, Site.latitude.is_not(None))):
        around = neighbours(site.latitude, site.longitude, cell)
        hits = [c for c in agg["cells"] if (round(c["cell"]["south"], 6), round(c["cell"]["west"], 6)) in around]
        own = cell_of(site.latitude, site.longitude, cell)
        out.append({"site_id": site.id, "site_name": site.name, "signals": [
            {**c, "same_cell": (c["cell"]["south"], c["cell"]["west"]) == own} for c in hits]})
    return {"locked": False, "sites": out}
