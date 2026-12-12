from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import Dataset, LicenseRequest, ReviewTask, Role, User
from app.schemas import DatasetIn, DatasetOut, LicenseRequestIn, LicenseRequestOut
from app.services.datahub import build_dataset, suggest_price

router = APIRouter(prefix="/datahub", tags=["Place de marché de données"])


@router.post("/datasets", response_model=DatasetOut, status_code=201)
def create_dataset(body: DatasetIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.SCIENTIST)),
                   db: Session = Depends(get_db)):
    ds = build_dataset(db, org_scope(user), body.name, body.niche, body.description, body.sample_ids,
                       body.license_type, body.price_usd, body.contributor_revenue_share)
    if not ds.price_usd:
        ds.price_usd = suggest_price(ds.stats, ds.license_type)
    audit(db, user, "create_dataset", "dataset", ds.id, eligible=len(ds.sample_ids), excluded=len(ds.excluded))
    db.commit()
    return ds


@router.get("/datasets", response_model=list[DatasetOut])
def my_datasets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Dataset).where(Dataset.org_id == org_scope(user)).order_by(Dataset.id.desc())))


@router.post("/datasets/{dataset_id}/submit", response_model=DatasetOut)
def submit_dataset(dataset_id: int, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)),
                   db: Session = Depends(get_db)):
    """Demande de publication : toujours validée par l'équipe Sentinya (conformité + biosécurité)."""
    ds = get_owned(db, Dataset, dataset_id, user)
    if ds.status != "draft":
        raise HTTPException(409, "Seul un brouillon peut être soumis")
    if not ds.sample_ids:
        raise HTTPException(400, "Aucun échantillon éligible dans ce jeu de données")
    ds.status = "pending_review"
    db.add(ReviewTask(org_id=ds.org_id, kind="dataset_publish", ref_id=ds.id, scope="platform",
                      title=f"Publier le jeu de données « {ds.name} »",
                      payload={"stats": ds.stats, "price_usd": ds.price_usd, "license_type": ds.license_type}))
    audit(db, user, "submit_dataset", "dataset", ds.id)
    db.commit()
    return ds


@router.get("/catalog", response_model=list[DatasetOut])
def catalog(niche: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Catalogue public des jeux de données publiés (statistiques visibles sans achat)."""
    q = select(Dataset).where(Dataset.status == "published")
    if niche:
        q = q.where(Dataset.niche == niche)
    return list(db.scalars(q.order_by(Dataset.id.desc())))


@router.post("/catalog/{dataset_id}/license", response_model=LicenseRequestOut, status_code=201)
def request_license(dataset_id: int, body: LicenseRequestIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)),
                    db: Session = Depends(get_db)):
    ds = db.get(Dataset, dataset_id)
    if not ds or ds.status != "published":
        raise HTTPException(404, "Jeu de données indisponible")
    lr = LicenseRequest(dataset_id=ds.id, buyer_org_id=org_scope(user), intended_use=body.intended_use,
                        price_usd=ds.price_usd)
    db.add(lr)
    db.flush()
    db.add(ReviewTask(org_id=None, kind="license_request", ref_id=lr.id, scope="platform",
                      title=f"Licence demandée sur « {ds.name} »",
                      payload={"buyer_org_id": lr.buyer_org_id, "intended_use": body.intended_use}))
    audit(db, user, "request_license", "dataset", ds.id)
    db.commit()
    return lr


@router.get("/licenses", response_model=list[LicenseRequestOut])
def my_licenses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(LicenseRequest).where(LicenseRequest.buyer_org_id == org_scope(user))))


# --- F6 : passeport de données et versements ---------------------------------------------
from app.models import Role as _Role, Sample  # noqa: E402
from app.models_features import PassportEvent, Payout  # noqa: E402
from app.services.passport import verify_chain  # noqa: E402


@router.get("/passport/{sample_id}")
def passport_of(sample_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sample = get_owned(db, Sample, sample_id, user)
    events = list(db.scalars(select(PassportEvent).where(PassportEvent.sample_id == sample.id).order_by(PassportEvent.id)))
    valid, broken = verify_chain(events)
    return {"sample": {"id": sample.id, "code": sample.code, "consent": sample.consent_data_sharing,
                       "permit": sample.access_permit_ref, "country": sample.country},
            "chain_valid": valid, "broken_at_event": broken,
            "events": [{"id": e.id, "event": e.event, "detail": e.detail, "hash": e.hash, "prev_hash": e.prev_hash,
                        "created_at": e.created_at} for e in events]}


@router.get("/payouts")
def payouts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Payout).order_by(Payout.id.desc())
    if user.role != _Role.PLATFORM_ADMIN:
        q = q.where(Payout.beneficiary_org_id == org_scope(user))
    rows = list(db.scalars(q))
    return {"total_usd": round(sum(p.amount_usd for p in rows), 2),
            "pending_usd": round(sum(p.amount_usd for p in rows if p.status == "pending"), 2),
            "payouts": [{"id": p.id, "dataset_id": p.dataset_id, "license_request_id": p.license_request_id,
                         "collector": p.collector, "n_samples": p.n_samples, "amount_usd": p.amount_usd,
                         "method": p.method, "status": p.status, "created_at": p.created_at} for p in rows]}
