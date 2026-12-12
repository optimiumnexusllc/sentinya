from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import Alert, Role, Site, User
from app.schemas import AlertOut, SamplingPlanIn, SiteIn, SiteOut
from app.science.risk import sampling_plan
from app.services.surveillance import recompute_site_risk

router = APIRouter(prefix="/surveillance", tags=["Surveillance des élevages"])


@router.post("/sites", response_model=SiteOut, status_code=201)
def create_site(body: SiteIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.VETERINARIAN, Role.FARMER, Role.SCIENTIST)),
                db: Session = Depends(get_db)):
    site = Site(org_id=org_scope(user), **body.model_dump())
    db.add(site)
    db.flush()
    audit(db, user, "create_site", "site", site.id)
    db.commit()
    return site


@router.get("/sites", response_model=list[SiteOut])
def list_sites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Site).where(Site.org_id == org_scope(user)).order_by(Site.risk_score.desc())))


@router.patch("/sites/{site_id}/context", response_model=SiteOut)
def update_context(site_id: int, context: dict, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.VETERINARIAN, Role.FARMER)),
                   db: Session = Depends(get_db)):
    """Mise à jour du contexte (mortalité signalée, foyer proche, saison à risque) puis recalcul du risque."""
    site = get_owned(db, Site, site_id, user)
    site.context = {**(site.context or {}), **context}
    recompute_site_risk(db, site)
    audit(db, user, "update_site_context", "site", site.id, **context)
    db.commit()
    return site


@router.get("/sites/{site_id}/risk")
def site_risk(site_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    site = get_owned(db, Site, site_id, user)
    r = recompute_site_risk(db, site)
    db.commit()
    return {"site_id": site.id, "score": r.score, "level": r.level, "drivers": r.drivers,
            "recommendations": r.recommendations, "requires_human": r.requires_human,
            "notifiable_targets": r.notifiable_targets}


@router.post("/sampling-plan")
def plan(body: SamplingPlanIn, user: User = Depends(get_current_user)):
    return sampling_plan(body.species, body.site_type, body.head_count, body.season_risk, body.nearby_outbreak)


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(status: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Alert).where(Alert.org_id == org_scope(user))
    if status:
        q = q.where(Alert.status == status)
    return list(db.scalars(q.order_by(Alert.created_at.desc())))


@router.get("/map")
def risk_map(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Données géographiques pour la carte (GeoJSON)."""
    sites = db.scalars(select(Site).where(Site.org_id == org_scope(user), Site.latitude.is_not(None)))
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [s.longitude, s.latitude]},
                "properties": {"id": s.id, "name": s.name, "species": s.species,
                               "risk_level": s.risk_level, "risk_score": s.risk_score},
            }
            for s in sites
        ],
    }


@router.get("/sites/{site_id}/history")
def site_history(site_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Historique du score de risque (F8) pour les courbes de tendance."""
    from app.models_features import RiskSnapshot

    get_owned(db, Site, site_id, user)
    rows = db.scalars(select(RiskSnapshot).where(RiskSnapshot.site_id == site_id).order_by(RiskSnapshot.at).limit(500))
    return [{"at": r.at, "score": r.score, "level": r.level} for r in rows]
