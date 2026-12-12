"""Service de surveillance : ingestion des résultats, calcul du risque, alertes et validation."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.models import Alert, Analysis, Detection, ReviewTask, Sample, Site, User
from app.science.risk import DetectionSignal, RiskResult, compute_site_risk


def recompute_site_risk(db: Session, site: Site) -> RiskResult:
    """Recalcule le risque à partir des détections des deux dernières analyses du site."""
    analysis_ids = db.scalars(
        select(Analysis.id)
        .join(Sample, Sample.id == Analysis.sample_id)
        .where(Sample.site_id == site.id, Analysis.status.in_(["completed", "needs_review"]),
               Analysis.kind != "qc")  # seules les analyses qui produisent des détections comptent
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
        .limit(2)
    ).all()
    rank = {aid: i for i, aid in enumerate(analysis_ids)}
    signals = []
    if analysis_ids:
        for d in db.scalars(select(Detection).where(Detection.analysis_id.in_(analysis_ids))):
            signals.append(
                DetectionSignal(d.target, d.relative_abundance, d.confidence, d.notifiable, rank[d.analysis_id])
            )
    result = compute_site_risk(signals, site.context or {})
    site.risk_score = result.score
    site.risk_level = result.level
    from app.models_features import RiskSnapshot  # F8 : historique pour l'assurance paramétrique

    db.add(RiskSnapshot(org_id=site.org_id, site_id=site.id, score=result.score, level=result.level))
    return result


def ingest_detections(db: Session, analysis: Analysis, detections: list[dict], qc_passed: bool,
                      user: User | None, pipeline_version: str | None = None) -> tuple[RiskResult | None, Alert | None]:
    sample = db.get(Sample, analysis.sample_id)
    site = db.get(Site, sample.site_id) if sample and sample.site_id else None

    for d in detections:
        db.add(Detection(org_id=analysis.org_id, analysis_id=analysis.id,
                         site_id=site.id if site else None, **d))
    if pipeline_version:
        analysis.pipeline_version = pipeline_version
    analysis.result = {**(analysis.result or {}), "qc_passed": qc_passed, "n_detections": len(detections)}
    analysis.status = "completed" if qc_passed else "needs_review"
    analysis.completed_at = datetime.now(timezone.utc)
    db.flush()

    risk, alert = None, None
    if site:
        risk = recompute_site_risk(db, site)
        analysis.result = {**analysis.result, "site_risk": {"score": risk.score, "level": risk.level}}
        if risk.level != "green":
            alert = Alert(
                org_id=analysis.org_id,
                site_id=site.id,
                level=risk.level,
                title=f"{site.name} : risque {'élevé' if risk.level == 'red' else 'modéré'} ({risk.score}/100)",
                detail="\n".join(risk.drivers),
                recommendations=risk.recommendations,
                requires_human=risk.requires_human,
                notifiable=bool(risk.notifiable_targets),
                status="pending_review" if risk.requires_human else "confirmed",
            )
            db.add(alert)
            db.flush()
            if risk.requires_human:
                db.add(ReviewTask(
                    org_id=analysis.org_id, kind="alert", ref_id=alert.id, scope="org",
                    title=f"Confirmer l'alerte : {alert.title}",
                    payload={"site_id": site.id, "notifiable_targets": risk.notifiable_targets,
                             "drivers": risk.drivers},
                ))
    from app.services.reliability import attach_reliability  # import local : évite un cycle

    attach_reliability(db, analysis)
    if sample:
        from app.services.passport import append

        append(db, sample, "analyzed", analysis_id=analysis.id, pipeline=analysis.pipeline,
               version=analysis.pipeline_version, n_detections=len(detections))
    audit(db, user, "ingest_detections", "analysis", analysis.id, n=len(detections),
          risk=risk.level if risk else None)
    return risk, alert
