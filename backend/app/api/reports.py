"""I1 — rapport d'analyse imprimable et liens de partage en lecture seule."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned
from app.models import Analysis, User
from app.models_interfaces import ShareLink
from app.services.reports import build_report

router = APIRouter(tags=["Rapports et partage"])


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class ShareIn(BaseModel):
    label: str = Field(default="", max_length=200)
    expires_days: int = Field(default=14, ge=1, le=90)


def _share_out(s: ShareLink) -> dict:
    now = datetime.now(timezone.utc)
    state = "revoked" if s.revoked else ("expired" if _aware(s.expires_at) < now else "active")
    return {"id": s.id, "analysis_id": s.analysis_id, "label": s.label, "expires_at": s.expires_at,
            "state": state, "views": s.views, "last_viewed_at": s.last_viewed_at, "created_at": s.created_at}


@router.get("/analyses/{analysis_id}/report")
def report(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_report(db, get_owned(db, Analysis, analysis_id, user))


@router.post("/analyses/{analysis_id}/shares", status_code=201)
def create_share(analysis_id: int, body: ShareIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = get_owned(db, Analysis, analysis_id, user)
    token = "shr_" + secrets.token_urlsafe(24)
    s = ShareLink(org_id=a.org_id, analysis_id=a.id, token_hash=_hash(token), label=body.label, created_by=user.id,
                  expires_at=datetime.now(timezone.utc) + timedelta(days=body.expires_days))
    db.add(s)
    db.flush()
    audit(db, user, "create_share", "analysis", a.id, share_id=s.id, days=body.expires_days)
    db.commit()
    return {**_share_out(s), "token": token, "path": f"/partage/{token}"}


@router.get("/analyses/{analysis_id}/shares")
def list_shares(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = get_owned(db, Analysis, analysis_id, user)
    return [_share_out(s) for s in db.scalars(select(ShareLink).where(ShareLink.analysis_id == a.id)
                                               .order_by(ShareLink.id.desc()))]


@router.delete("/shares/{share_id}")
def revoke_share(share_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_owned(db, ShareLink, share_id, user)
    s.revoked = True
    audit(db, user, "revoke_share", "share_link", s.id)
    db.commit()
    return _share_out(s)


@router.get("/public/reports/{token}")
def public_report(token: str, db: Session = Depends(get_db)):
    """Accès sans compte : jeton valide, non révoqué, non expiré. Position arrondie, identifiants retirés."""
    s = db.scalar(select(ShareLink).where(ShareLink.token_hash == _hash(token)))
    if not s or s.revoked or _aware(s.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(404, "Lien de partage invalide, expiré ou révoqué")
    s.views += 1
    s.last_viewed_at = datetime.now(timezone.utc)
    db.commit()
    rep = build_report(db, db.get(Analysis, s.analysis_id), public=True)
    rep["shared"] = {"label": s.label, "expires_at": s.expires_at}
    return rep
