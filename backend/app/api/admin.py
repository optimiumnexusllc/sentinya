"""Console d'administration : files de validation humaine, audit, organisations, statistiques."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, require_platform_admin
from app.models import (
    AgentRun,
    Alert,
    Analysis,
    AuditLog,
    Dataset,
    LicenseRequest,
    Organization,
    ReviewTask,
    Role,
    Sample,
    Site,
    User,
)
from app.schemas import AuditOut, OrganizationOut, ReviewDecision, ReviewTaskOut

router = APIRouter(prefix="/admin", tags=["Console d'administration"])


def _can_see(task: ReviewTask, user: User) -> bool:
    if user.role == Role.PLATFORM_ADMIN:
        return True
    return task.scope == "org" and task.org_id == user.org_id and user.role in Role.REVIEWERS


@router.get("/reviews", response_model=list[ReviewTaskOut])
def list_reviews(status: str = "open", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(ReviewTask).where(ReviewTask.status == status)
    if user.role != Role.PLATFORM_ADMIN:
        if user.role not in Role.REVIEWERS:
            raise HTTPException(403, "Droits insuffisants")
        q = q.where(ReviewTask.scope == "org", ReviewTask.org_id == user.org_id)
    return list(db.scalars(q.order_by(ReviewTask.created_at)))


@router.post("/reviews/{task_id}/decide", response_model=ReviewTaskOut)
def decide(task_id: int, body: ReviewDecision, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.get(ReviewTask, task_id)
    if not task or not _can_see(task, user):
        raise HTTPException(404, "Introuvable")
    if task.status != "open":
        raise HTTPException(409, "Déjà traitée")

    if task.kind == "alert":
        alert = db.get(Alert, task.ref_id)
        if alert:
            alert.status = "confirmed" if body.approve else "dismissed"
            alert.reviewed_by = user.id
            if body.approve and alert.notifiable:
                from app.services.declarations import draft_from_alert

                draft_from_alert(db, alert)
    elif task.kind == "dataset_publish":
        ds = db.get(Dataset, task.ref_id)
        if ds:
            ds.status = "published" if body.approve else "draft"
    elif task.kind == "license_request":
        lr = db.get(LicenseRequest, task.ref_id)
        if lr:
            lr.status = "approved" if body.approve else "rejected"
            if body.approve:
                from app.core.config import get_settings

                if get_settings().require_license_payment:
                    # Facture émise : accès aux données et partage des revenus après encaissement.
                    from app.payments.service import license_invoice

                    license_invoice(db, lr)
                else:
                    from app.services.dataportal import ensure_terms
                    from app.services.passport import distribute

                    distribute(db, lr)
                    ensure_terms(db, lr)
    elif task.kind == "publication":
        from app.models_features import Publication

        pub = db.get(Publication, task.ref_id)
        if pub:
            pub.status = "approved" if body.approve else "rejected"
    elif task.kind == "partner_application":
        from app.models_interfaces import PartnerProfile

        p = db.get(PartnerProfile, task.ref_id)
        if p:
            p.status = "active" if body.approve else "rejected"
    elif task.kind == "analysis":
        a = db.get(Analysis, task.ref_id)
        if a:
            a.status = "completed" if body.approve else "failed"

    task.status = "approved" if body.approve else "rejected"
    task.decided_by = user.id
    task.decision_note = body.note
    task.decided_at = datetime.now(timezone.utc)
    audit(db, user, "review_decision", task.kind, task.ref_id, approve=body.approve, note=body.note)
    db.commit()
    return task


@router.get("/audit", response_model=list[AuditOut])
def audit_log(limit: int = 200, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))
    if user.role != Role.PLATFORM_ADMIN:
        if user.role not in Role.ORG_ADMINS:
            raise HTTPException(403, "Droits insuffisants")
        q = q.where(AuditLog.org_id == user.org_id)
    return list(db.scalars(q))


@router.get("/organizations", response_model=list[OrganizationOut])
def organizations(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return list(db.scalars(select(Organization).order_by(Organization.id)))


class OrgUpdate(BaseModel):
    plan: str | None = None
    analysis_credits: int | None = None
    pricing_zone: str | None = None
    data_region: str | None = None


@router.patch("/organizations/{org_id}", response_model=OrganizationOut)
def update_org(org_id: int, body: OrgUpdate, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Introuvable")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(org, k, v)
    audit(db, user, "update_org", "organization", org.id, **body.model_dump(exclude_none=True))
    db.commit()
    return org


@router.get("/stats")
def stats(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    return {
        "organizations": count(Organization),
        "users": count(User),
        "sites": count(Site),
        "samples": count(Sample),
        "analyses": count(Analysis),
        "analyses_needing_review": count(Analysis, Analysis.status == "needs_review"),
        "alerts_red": count(Alert, Alert.level == "red"),
        "alerts_pending": count(Alert, Alert.status == "pending_review"),
        "datasets_published": count(Dataset, Dataset.status == "published"),
        "open_reviews": count(ReviewTask, ReviewTask.status == "open"),
        "agent_runs": count(AgentRun),
        "agent_runs_llm": count(AgentRun, AgentRun.mode == "llm"),
        "samples_with_consent": count(Sample, Sample.consent_data_sharing.is_(True)),
    }


@router.post("/payouts/{payout_id}/paid")
def mark_paid(payout_id: int, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    from app.models_features import Payout

    p = db.get(Payout, payout_id)
    if not p:
        raise HTTPException(404, "Introuvable")
    p.status, p.paid_at = "paid", datetime.now(timezone.utc)
    audit(db, user, "payout_paid", "payout", p.id, amount=p.amount_usd)
    db.commit()
    return {"id": p.id, "status": p.status}
