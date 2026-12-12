"""F7 — Brouillon de déclaration officielle, pré-rempli à partir d'une alerte confirmée.

La structure reprend les rubriques habituelles d'une notification immédiate aux autorités vétérinaires
(pays, maladie, espèce, localisation, dates, tests, mesures). Le vétérinaire complète les effectifs et la
confirmation du laboratoire agréé, puis signe. La transmission reste faite par les canaux officiels du pays.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, Analysis, Detection, Organization, Sample, Site
from app.models_features import Declaration

REQUIRED_FOR_SIGNATURE = ("susceptible", "cases", "deaths", "confirmatory_lab", "lab_reference")


def draft_from_alert(db: Session, alert: Alert) -> Declaration | None:
    if not alert.notifiable or db.scalar(select(Declaration).where(Declaration.alert_id == alert.id)):
        return None
    site = db.get(Site, alert.site_id) if alert.site_id else None
    org = db.get(Organization, alert.org_id)
    dets = list(db.scalars(select(Detection).where(Detection.site_id == alert.site_id, Detection.notifiable.is_(True))
                           .order_by(Detection.created_at)))
    analyses = sorted({d.analysis_id for d in dets})
    samples = [db.get(Analysis, a).sample_id for a in analyses]
    sample_rows = [db.get(Sample, s) for s in samples]
    data = {
        "report_type": "notification immédiate",
        "reporting_country": (site.country if site else org.country),
        "reporting_organization": org.name,
        "disease_suspected": sorted({d.target for d in dets}),
        "species": site.species if site else None,
        "epidemiological_unit": {"name": site.name if site else None, "type": site.site_type if site else None,
                                 "latitude": site.latitude if site else None, "longitude": site.longitude if site else None},
        "first_detection_date": dets[0].created_at.date().isoformat() if dets else None,
        "diagnostic": {"method": "séquençage (panel de pathogènes)", "analyses": analyses,
                       "samples": [{"code": s.code, "type": s.sample_type} for s in sample_rows if s],
                       "screening_result": "positif (dépistage, à confirmer)"},
        "control_measures": alert.recommendations[:4],
        # À compléter par le vétérinaire :
        "susceptible": None, "cases": None, "deaths": None,
        "confirmatory_lab": None, "lab_reference": None, "remarks": "",
    }
    d = Declaration(org_id=alert.org_id, alert_id=alert.id, site_id=alert.site_id, data=data)
    db.add(d)
    db.flush()
    return d


def missing_fields(d: Declaration) -> list[str]:
    return [k for k in REQUIRED_FOR_SIGNATURE if d.data.get(k) in (None, "")]


def sign(d: Declaration, user_id: int) -> str:
    at = datetime.now(timezone.utc).replace(microsecond=0)
    canonical = json.dumps({"data": d.data, "user": user_id, "at": at.isoformat(), "id": d.id},
                           sort_keys=True, ensure_ascii=False, default=str)
    d.signature = hashlib.sha256(canonical.encode()).hexdigest()
    d.signed_by, d.signed_at, d.status = user_id, at, "signed"
    return d.signature


def to_text(d: Declaration) -> str:
    x = d.data
    u = x["epidemiological_unit"]
    lines = [
        f"DÉCLARATION — {x['report_type'].upper()}",
        f"Pays : {x['reporting_country']} · Déclarant : {x['reporting_organization']}",
        f"Maladie suspectée : {', '.join(x['disease_suspected'])}",
        f"Espèce : {x['species']} · Unité : {u['name']} ({u['type']}) · Position : {u['latitude']}, {u['longitude']}",
        f"Première détection : {x['first_detection_date']}",
        f"Effectifs : sensibles {x['susceptible']}, cas {x['cases']}, morts {x['deaths']}",
        f"Diagnostic : {x['diagnostic']['method']} — {x['diagnostic']['screening_result']}",
        f"Confirmation : {x['confirmatory_lab']} (réf. {x['lab_reference']})",
        "Mesures : " + " ; ".join(x["control_measures"]),
    ]
    if x.get("remarks"):
        lines.append(f"Remarques : {x['remarks']}")
    lines.append(f"Statut : {d.status}" + (f" — signé le {d.signed_at:%Y-%m-%d %H:%M} UTC, empreinte {d.signature[:16]}…"
                                           if d.signature else ""))
    return "\n".join(lines)
