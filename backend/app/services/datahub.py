"""Service de la place de marché de données (métier 1)."""
from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Analysis, Dataset, Detection, Sample
from app.science.compliance import check_samples_for_dataset


def build_dataset(db: Session, org_id: int, name: str, niche: str, description: str, sample_ids: list[int],
                  license_type: str, price_usd: float, revenue_share: float) -> Dataset:
    samples = list(db.scalars(select(Sample).where(Sample.org_id == org_id, Sample.id.in_(sample_ids))))
    found = {s.id for s in samples}
    missing = [sid for sid in sample_ids if sid not in found]

    dets: dict[int, list] = {}
    rows = db.execute(
        select(Analysis.sample_id, Detection)
        .join(Detection, Detection.analysis_id == Analysis.id)
        .where(Analysis.sample_id.in_(list(found)))
    ).all()
    for sid, det in rows:
        dets.setdefault(sid, []).append(det)

    report = check_samples_for_dataset(samples, dets)
    eligible = [s for s in samples if s.id in report.eligible]
    stats = {
        "n_samples": len(eligible),
        "countries": dict(Counter(s.country or "??" for s in eligible)),
        "sample_types": dict(Counter(s.sample_type for s in eligible)),
        "platforms": dict(Counter(s.platform for s in eligible)),
        "needs_biosecurity_review": report.needs_biosecurity_review,
        "compliance_notes": report.notes,
    }
    excluded = report.excluded + [{"sample_id": sid, "reason": "introuvable"} for sid in missing]
    ds = Dataset(org_id=org_id, name=name, niche=niche, description=description,
                 sample_ids=report.eligible, excluded=excluded, stats=stats, license_type=license_type,
                 price_usd=price_usd, contributor_revenue_share=revenue_share, status="draft")
    db.add(ds)
    db.flush()
    from app.services.passport import append

    for s in eligible:
        append(db, s, "included_in_dataset", dataset_id=ds.id, niche=niche)
    return ds


def suggest_price(stats: dict, license_type: str) -> float:
    """Prix indicatif proposé par l'agent commercial (à valider par un humain)."""
    base = 40.0 * stats.get("n_samples", 0)
    diversity = 1 + 0.1 * len(stats.get("countries", {}))
    mult = {"non_exclusive": 1.0, "subscription": 1.4, "exclusive_niche": 4.0, "secure_enclave": 1.8}.get(license_type, 1.0)
    return round(max(500.0, base * diversity * mult), -1)
