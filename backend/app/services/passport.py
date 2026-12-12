"""F6 — Passeport de données : chaîne de hachage par échantillon et partage des revenus."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dataset, LicenseRequest, Sample
from app.models_features import PassportEvent, Payout

GENESIS = "0" * 64


def _digest(prev: str, sample_id: int, event: str, detail: dict, at: str) -> str:
    payload = json.dumps({"prev": prev, "sample": sample_id, "event": event, "detail": detail, "at": at},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def append(db: Session, sample: Sample, event: str, **detail) -> PassportEvent:
    last = db.scalars(select(PassportEvent).where(PassportEvent.sample_id == sample.id)
                      .order_by(PassportEvent.id.desc())).first()
    prev = last.hash if last else GENESIS
    at = datetime.now(timezone.utc).replace(microsecond=0)
    ev = PassportEvent(org_id=sample.org_id, sample_id=sample.id, event=event, detail=detail, prev_hash=prev,
                       hash=_digest(prev, sample.id, event, detail, at.isoformat()), created_at=at)
    db.add(ev)
    db.flush()
    return ev


def verify_chain(events: list[PassportEvent]) -> tuple[bool, int | None]:
    prev = GENESIS
    for e in events:
        at = e.created_at.replace(tzinfo=timezone.utc) if e.created_at.tzinfo is None else e.created_at
        if e.prev_hash != prev or e.hash != _digest(prev, e.sample_id, e.event, e.detail, at.isoformat()):
            return False, e.id
        prev = e.hash
    return True, None


def distribute(db: Session, lr: LicenseRequest) -> list[Payout]:
    """Répartit la part contributeurs du prix au prorata du nombre d'échantillons fournis."""
    ds = db.get(Dataset, lr.dataset_id)
    samples = list(db.scalars(select(Sample).where(Sample.id.in_(ds.sample_ids or []))))
    if not samples:
        return []
    pool = round(lr.price_usd * ds.contributor_revenue_share, 2)
    groups: dict[tuple[int, str | None], int] = defaultdict(int)
    for s in samples:
        groups[(s.org_id, (s.metadata_json or {}).get("collector_phone"))] += 1
    payouts = []
    total = len(samples)
    allocated = 0.0
    items = sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or ""))
    for i, ((org_id, collector), n) in enumerate(items):
        amount = round(pool * n / total, 2) if i < len(items) - 1 else round(pool - allocated, 2)
        allocated += amount
        p = Payout(license_request_id=lr.id, dataset_id=ds.id, beneficiary_org_id=org_id, collector=collector,
                   n_samples=n, amount_usd=amount, method="mobile_money" if collector else "bank")
        db.add(p)
        payouts.append(p)
    for s in samples:
        append(db, s, "licensed", license_request_id=lr.id, buyer_org_id=lr.buyer_org_id, dataset_id=ds.id)
    db.flush()
    return payouts
