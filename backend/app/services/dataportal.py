"""I5 — portail de données : fiche détaillée, enregistrements pseudonymisés, conditions et consommation des licences."""
from __future__ import annotations

import hashlib
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Analysis, Dataset, Detection, LicenseRequest, Sample
from app.models_interfaces import DataAccess, LicenseTerms

DEFAULT_MONTHS = {"non_exclusive": 12, "exclusive": 24, "research": 12, "subscription": 12}
DEFAULT_DOWNLOADS = 50


def _pseudo(sample_id: int, dataset_id: int) -> str:
    """Identifiant stable par jeu de données, impossible à relier au code d'échantillon du contributeur."""
    raw = f"{get_settings().secret_key}:{dataset_id}:{sample_id}".encode()
    return "rec_" + hashlib.sha256(raw).hexdigest()[:16]


def records(db: Session, ds: Dataset) -> list[dict]:
    ids = [int(i) for i in (ds.sample_ids or [])]
    if not ids:
        return []
    samples = {s.id: s for s in db.scalars(select(Sample).where(Sample.id.in_(ids)))}
    # Un échantillon dont le consentement a été retiré disparaît des livraisons suivantes.
    samples = {k: s for k, s in samples.items() if s.consent_data_sharing}
    taxa: dict[int, list[dict]] = {}
    qc: dict[int, dict] = {}
    for a in db.scalars(select(Analysis).where(Analysis.sample_id.in_(list(samples)))):
        if a.kind == "qc" and a.result:
            qc[a.sample_id] = {"n_reads": a.result.get("n_reads"), "mean_quality": a.result.get("mean_quality"),
                               "n50": a.result.get("n50")}
    for sid, d in db.execute(select(Analysis.sample_id, Detection).join(Detection, Detection.analysis_id == Analysis.id)
                             .where(Analysis.sample_id.in_(list(samples)))).all():
        taxa.setdefault(sid, []).append({"taxon": d.target, "category": d.category,
                                         "relative_abundance": round(d.relative_abundance, 5),
                                         "confidence": round(d.confidence, 3)})
    out = []
    for sid in ids:
        s = samples.get(sid)
        if not s:
            continue
        out.append({
            "record_id": _pseudo(s.id, ds.id),
            "sample_type": s.sample_type,
            "host_species": s.host_species,
            "platform": s.platform,
            "country": s.country,
            "collected_month": s.collected_at.strftime("%Y-%m") if s.collected_at else (s.created_at.strftime("%Y-%m") if s.created_at else None),
            "latitude": round(s.latitude, 1) if s.latitude is not None else None,
            "longitude": round(s.longitude, 1) if s.longitude is not None else None,
            "qc": qc.get(s.id),
            "taxa": sorted(taxa.get(s.id, []), key=lambda t: -t["relative_abundance"]),
        })
    return out


def detail(db: Session, ds: Dataset) -> dict:
    recs = records(db, ds)
    taxa = Counter(t["taxon"] for r in recs for t in r["taxa"])
    months = sorted(r["collected_month"] for r in recs if r["collected_month"])
    reads = [r["qc"]["n_reads"] for r in recs if r["qc"] and r["qc"].get("n_reads")]
    return {
        "id": ds.id, "name": ds.name, "niche": ds.niche, "description": ds.description,
        "license_type": ds.license_type, "price_usd": ds.price_usd, "status": ds.status,
        "stats": {
            **(ds.stats or {}),
            "n_records": len(recs),
            "period": {"from": months[0], "to": months[-1]} if months else None,
            "top_taxa": [{"taxon": t, "n_records": n} for t, n in taxa.most_common(10)],
            "with_gps": sum(r["latitude"] is not None for r in recs),
            "median_reads": sorted(reads)[len(reads) // 2] if reads else None,
        },
        "schema": [
            ["record_id", "Identifiant pseudonyme, stable dans ce jeu"], ["sample_type", "Matrice prélevée"],
            ["host_species", "Espèce hôte"], ["platform", "Technologie de séquençage"], ["country", "Pays (ISO 3166)"],
            ["collected_month", "Mois de prélèvement"], ["latitude / longitude", "Position arrondie au dixième de degré"],
            ["qc", "Lectures, qualité Phred moyenne, N50"], ["taxa", "Taxons détectés, abondance relative, confiance"],
        ],
        "preview": recs[:5],
        "terms": {"months": DEFAULT_MONTHS.get(ds.license_type, 12), "max_downloads": DEFAULT_DOWNLOADS,
                  "excluded": "Données humaines, séquences brutes de pathogènes réglementés, codes d'échantillon"},
    }


def ensure_terms(db: Session, lr: LicenseRequest) -> LicenseTerms:
    t = db.scalar(select(LicenseTerms).where(LicenseTerms.license_id == lr.id))
    if t:
        return t
    ds = db.get(Dataset, lr.dataset_id)
    start = datetime.now(timezone.utc)
    t = LicenseTerms(license_id=lr.id, starts_at=start,
                     ends_at=start + timedelta(days=30 * DEFAULT_MONTHS.get(ds.license_type if ds else "", 12)),
                     max_downloads=DEFAULT_DOWNLOADS)
    db.add(t)
    db.flush()
    return t


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def usage(db: Session, lr: LicenseRequest) -> dict:
    n = db.scalar(select(func.count()).select_from(DataAccess).where(DataAccess.license_id == lr.id)) or 0
    last = db.scalar(select(func.max(DataAccess.created_at)).where(DataAccess.license_id == lr.id))
    return {"downloads": n, "last_access_at": last}


def consume(db: Session, lr: LicenseRequest, org_id: int, channel: str, n_records: int, api_key_id: int | None = None,
            count: bool = True) -> LicenseTerms:
    """Vérifie que la licence autorise l'accès maintenant, puis l'enregistre au registre des accès."""
    if lr.buyer_org_id != org_id:
        raise HTTPException(404, "Licence introuvable")
    if lr.status != "approved":
        raise HTTPException(403, "Licence non accordée")
    from app.core.config import get_settings
    from app.payments.service import license_paid

    if get_settings().require_license_payment and not license_paid(db, lr):
        raise HTTPException(402, "Licence accordée, en attente de paiement")
    t = ensure_terms(db, lr)
    now = datetime.now(timezone.utc)
    if not (_aware(t.starts_at) <= now <= _aware(t.ends_at)):
        raise HTTPException(403, "Licence expirée")
    if count:
        if usage(db, lr)["downloads"] >= t.max_downloads:
            raise HTTPException(429, "Plafond de téléchargements atteint pour ce contrat")
        db.add(DataAccess(license_id=lr.id, buyer_org_id=org_id, channel=channel, api_key_id=api_key_id,
                          records=n_records))
    return t
