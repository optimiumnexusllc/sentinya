"""F8 — Assurance paramétrique et score de biosécurité pour le financement des éleveurs."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import ReviewTask, Role, Sample, Site, User
from app.models_features import InsurancePolicy, InsuranceTrigger, RiskSnapshot
from app.science.parametric import biosecurity_score, current_streak

router = APIRouter(tags=["Assurance et financement"])


class PolicyIn(BaseModel):
    site_id: int
    insurer: str
    trigger_level: str = Field(default="red", pattern="^(orange|red)$")
    trigger_days: int = Field(default=3, ge=1, le=60)
    payout_usd: float = Field(gt=0)
    premium_usd: float = Field(default=0, ge=0)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.post("/insurance/policies", status_code=201)
def create_policy(body: PolicyIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    get_owned(db, Site, body.site_id, user)
    p = InsurancePolicy(org_id=org_scope(user), **body.model_dump())
    db.add(p)
    db.flush()
    audit(db, user, "create_policy", "insurance_policy", p.id, insurer=body.insurer)
    db.commit()
    return {"id": p.id}


@router.get("/insurance/policies")
def list_policies(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    out = []
    for p in db.scalars(select(InsurancePolicy).where(InsurancePolicy.org_id == org_scope(user))):
        snaps = [(_aware(s.at), s.level) for s in db.scalars(select(RiskSnapshot).where(RiskSnapshot.site_id == p.site_id))]
        streak, _ = current_streak(snaps, p.trigger_level, today)
        out.append({"id": p.id, "site_id": p.site_id, "insurer": p.insurer, "trigger_level": p.trigger_level,
                    "trigger_days": p.trigger_days, "payout_usd": p.payout_usd, "premium_usd": p.premium_usd,
                    "status": p.status, "current_streak_days": streak,
                    "progress": round(min(1.0, streak / p.trigger_days), 2)})
    return out


@router.post("/insurance/evaluate")
def evaluate(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Vérifie chaque police active ; un déclencheur n'est émis qu'une fois par épisode."""
    today = datetime.now(timezone.utc).date()
    q = select(InsurancePolicy).where(InsurancePolicy.status == "active")
    if user.role != Role.PLATFORM_ADMIN:
        q = q.where(InsurancePolicy.org_id == org_scope(user))
    fired = []
    for p in db.scalars(q):
        snaps = [(_aware(s.at), s.level) for s in db.scalars(select(RiskSnapshot).where(RiskSnapshot.site_id == p.site_id))]
        streak, start = current_streak(snaps, p.trigger_level, today)
        if streak < p.trigger_days or start is None:
            continue
        start_dt = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
        already = db.scalar(select(InsuranceTrigger).where(InsuranceTrigger.policy_id == p.id,
                                                           InsuranceTrigger.streak_start == start_dt))
        if already:
            continue
        t = InsuranceTrigger(policy_id=p.id, org_id=p.org_id, streak_start=start_dt, days=streak, payout_usd=p.payout_usd,
                             evidence={"site_id": p.site_id, "trigger_level": p.trigger_level,
                                       "snapshots": [{"at": a.isoformat(), "level": lvl} for a, lvl in sorted(snaps)[-20:]]})
        db.add(t)
        db.flush()
        audit(db, user, "insurance_trigger", "insurance_policy", p.id, days=streak, payout=p.payout_usd)
        fired.append({"trigger_id": t.id, "policy_id": p.id, "days": streak, "payout_usd": p.payout_usd})
    db.commit()
    return {"triggered": fired}


@router.get("/insurance/triggers")
def triggers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(InsuranceTrigger).where(InsuranceTrigger.org_id == org_scope(user)).order_by(InsuranceTrigger.id.desc()))
    return [{"id": t.id, "policy_id": t.policy_id, "days": t.days, "payout_usd": t.payout_usd, "status": t.status,
             "streak_start": t.streak_start, "created_at": t.created_at} for t in rows]


@router.get("/finance/score")
def finance_score(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    now = datetime.now(timezone.utc)
    since = now - timedelta(weeks=8)
    sites = list(db.scalars(select(Site).where(Site.org_id == org_id)))
    weeks = set()
    for (created,) in db.execute(select(Sample.created_at).where(Sample.org_id == org_id, Sample.created_at >= since)):
        weeks.add(_aware(created).isocalendar()[:2])
    # Temps de réaction : de la création d'une alerte à la décision humaine qui la confirme ou l'écarte.
    responses = [(_aware(d) - _aware(c)).total_seconds() / 3600 for c, d in db.execute(
        select(ReviewTask.created_at, ReviewTask.decided_at).where(
            ReviewTask.org_id == org_id, ReviewTask.kind == "alert", ReviewTask.decided_at.is_not(None)))]
    n_samples = db.scalar(select(func.count()).select_from(Sample).where(Sample.org_id == org_id)) or 0
    n_consent = db.scalar(select(func.count()).select_from(Sample).where(Sample.org_id == org_id,
                                                                        Sample.consent_data_sharing.is_(True))) or 0
    result = biosecurity_score(
        sampling_weeks_covered=len(weeks) / 8,
        alert_response_hours=responses,
        site_geo_ratio=(sum(1 for s in sites if s.latitude is not None) / len(sites)) if sites else 0.0,
        mean_risk=(sum(s.risk_score for s in sites) / len(sites)) if sites else 0.0,
        consent_ratio=(n_consent / n_samples) if n_samples else 0.0,
    )
    return {**result, "period_weeks": 8, "note": "Partagé avec un prêteur uniquement à la demande de l'organisation."}
