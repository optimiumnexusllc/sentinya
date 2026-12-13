"""I4 — tableau de surveillance : vue d'ensemble, carte des détections, gestion des alertes avec chronologie."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope
from app.models import Alert, Detection, ReviewTask, Role, Site, User
from app.models_features import RiskSnapshot
from app.models_interfaces import AlertEvent

router = APIRouter(prefix="/surveillance", tags=["Tableau de surveillance"])

# Qui peut faire quoi : tout le monde suit, seuls les responsables tranchent, le vétérinaire seul confirme
# une maladie réglementée.
FOLLOWERS = {Role.OWNER, Role.ADMIN, Role.VETERINARIAN, Role.FARMER, Role.SCIENTIST}
DECIDERS = {Role.OWNER, Role.ADMIN, Role.VETERINARIAN}
TRANSITIONS = {
    "acknowledge": ({"pending_review"}, "acknowledged"),
    "confirm": ({"pending_review", "acknowledged"}, "confirmed"),
    "dismiss": ({"pending_review", "acknowledged"}, "dismissed"),
    "close": ({"confirmed", "dismissed"}, "closed"),
    "reopen": ({"dismissed", "closed"}, "acknowledged"),
}
ACTION_LABELS = {"created": "Alerte émise", "acknowledge": "Prise en charge", "confirm": "Confirmée",
                 "dismiss": "Écartée", "close": "Clôturée", "reopen": "Rouverte", "comment": "Commentaire"}


class AlertAction(BaseModel):
    action: Literal["acknowledge", "confirm", "dismiss", "close", "reopen", "comment"]
    note: str = Field(default="", max_length=2000)


def _event_out(e: AlertEvent, names: dict[int, str]) -> dict:
    return {"id": e.id, "action": e.action, "label": ACTION_LABELS.get(e.action, e.action), "note": e.note,
            "user": names.get(e.user_id) if e.user_id else "Sentinya", "created_at": e.created_at}


def _timeline(db: Session, alert: Alert) -> list[dict]:
    events = list(db.scalars(select(AlertEvent).where(AlertEvent.alert_id == alert.id).order_by(AlertEvent.id)))
    ids = {e.user_id for e in events if e.user_id}
    names = {u.id: (u.full_name or u.email) for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    created = {"id": 0, "action": "created", "label": ACTION_LABELS["created"], "note": alert.title, "user": "Sentinya",
               "created_at": alert.created_at}
    return [created] + [_event_out(e, names) for e in events]


@router.post("/alerts/{alert_id}/actions")
def act(alert_id: int, body: AlertAction, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alert = get_owned(db, Alert, alert_id, user)
    if user.role not in FOLLOWERS:
        raise HTTPException(403, "Droits insuffisants")
    if body.action == "comment":
        if not body.note.strip():
            raise HTTPException(422, "Le commentaire est vide")
    else:
        allowed_from, target = TRANSITIONS[body.action]
        if alert.status not in allowed_from:
            raise HTTPException(409, f"Action impossible depuis l'état « {alert.status} »")
        if body.action != "acknowledge" and user.role not in DECIDERS:
            raise HTTPException(403, "Seuls le vétérinaire et les responsables tranchent une alerte")
        if body.action == "confirm" and alert.notifiable and user.role != Role.VETERINARIAN:
            raise HTTPException(403, "Une maladie réglementée ne peut être confirmée que par un vétérinaire")
        if body.action in ("dismiss",) and not body.note.strip():
            raise HTTPException(422, "Indiquez pourquoi l'alerte est écartée")
        alert.status = target
        if body.action in ("confirm", "dismiss"):
            alert.reviewed_by = user.id
            task = db.scalar(select(ReviewTask).where(ReviewTask.kind == "alert", ReviewTask.ref_id == alert.id,
                                                      ReviewTask.status == "open"))
            if task:
                task.status = "approved" if body.action == "confirm" else "rejected"
                task.decided_by, task.decided_at = user.id, datetime.now(timezone.utc)
                task.decision_note = body.note or None
        if body.action == "confirm" and alert.notifiable:
            from app.services.declarations import draft_from_alert

            draft_from_alert(db, alert)
    db.add(AlertEvent(alert_id=alert.id, org_id=alert.org_id, user_id=user.id, action=body.action, note=body.note))
    audit(db, user, f"alert_{body.action}", "alert", alert.id)
    db.commit()
    return {"id": alert.id, "status": alert.status, "timeline": _timeline(db, alert)}


@router.get("/alerts/{alert_id}/timeline")
def timeline(alert_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _timeline(db, get_owned(db, Alert, alert_id, user))


@router.get("/overview")
def overview(days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tout le tableau de surveillance en un appel : sites géolocalisés, tendances, détections, alertes."""
    org_id = org_scope(user)
    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))
    sites = list(db.scalars(select(Site).where(Site.org_id == org_id).order_by(Site.risk_score.desc())))
    snaps: dict[int, list[dict]] = defaultdict(list)
    for r in db.scalars(select(RiskSnapshot).where(RiskSnapshot.org_id == org_id, RiskSnapshot.at >= since)
                        .order_by(RiskSnapshot.at)):
        snaps[r.site_id].append({"at": r.at, "score": r.score, "level": r.level})
    dets: dict[int, dict[str, dict]] = defaultdict(dict)
    for d in db.scalars(select(Detection).where(Detection.org_id == org_id, Detection.created_at >= since)
                        .order_by(Detection.created_at)):
        if d.site_id is None:
            continue
        cur = dets[d.site_id].get(d.target)
        if not cur or d.relative_abundance >= cur["relative_abundance"]:
            dets[d.site_id][d.target] = {"target": d.target, "relative_abundance": d.relative_abundance,
                                         "confidence": d.confidence, "notifiable": d.notifiable, "at": d.created_at}
    alerts = list(db.scalars(select(Alert).where(Alert.org_id == org_id).order_by(Alert.created_at.desc()).limit(100)))
    open_states = {"pending_review", "acknowledged", "confirmed"}
    by_site_open: dict[int, int] = defaultdict(int)
    for a in alerts:
        if a.status in open_states and a.site_id:
            by_site_open[a.site_id] += 1
    site_names = {s.id: s.name for s in sites}
    return {
        "kpis": {
            "sites": len(sites),
            "sites_red": sum(s.risk_level == "red" for s in sites),
            "sites_orange": sum(s.risk_level == "orange" for s in sites),
            "alerts_open": sum(a.status in open_states for a in alerts),
            "alerts_to_review": sum(a.status == "pending_review" for a in alerts),
            "notifiable_open": sum(a.notifiable and a.status in open_states for a in alerts),
        },
        "sites": [{"id": s.id, "name": s.name, "species": s.species, "site_type": s.site_type,
                   "latitude": s.latitude, "longitude": s.longitude, "country": s.country,
                   "risk_level": s.risk_level, "risk_score": s.risk_score, "open_alerts": by_site_open[s.id],
                   "mortality_reported": bool((s.context or {}).get("mortality_reported")),
                   "history": snaps.get(s.id, [])[-60:],
                   "detections": sorted(dets.get(s.id, {}).values(), key=lambda x: -x["relative_abundance"])[:5]}
                  for s in sites],
        "alerts": [{"id": a.id, "site_id": a.site_id, "site": site_names.get(a.site_id), "level": a.level,
                    "title": a.title, "detail": a.detail, "status": a.status, "notifiable": a.notifiable,
                    "recommendations": a.recommendations or [], "created_at": a.created_at} for a in alerts],
        "generated_at": datetime.now(timezone.utc),
    }
