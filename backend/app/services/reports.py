"""I1 — rapport d'analyse complet, utilisé par le laboratoire et par les liens de partage."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, Analysis, Detection, Organization, Sample, Site
from app.pipelines.registry import PIPELINES
from app.services.reliability import evaluate

STATUS_LABELS = {"queued": "En file d'attente", "running": "En cours", "needs_review": "À valider",
                 "completed": "Terminée", "failed": "Échec"}
SAMPLE_LABELS = {"water": "Eau", "air": "Air", "soil": "Sol", "tissue": "Tissu", "blood": "Sang", "swab": "Écouvillon",
                 "feather": "Plume", "leaf": "Feuille", "feces": "Fèces", "surface": "Surface"}
KIND_LABELS = {
    "qc": "Contrôle qualité des lectures",
    "pathogen_panel": "Panel de pathogènes",
    "metagenomics_16s": "Métagénomique 16S",
    "barcoding": "Identification d'espèce (barcoding)",
    "genotyping": "Génotypage",
}


def _conclusion(analysis: Analysis, dets: list[Detection], qc: dict | None) -> tuple[str, str]:
    """Phrase de conclusion et niveau (ok, watch, alert, fail) lisibles par un non-spécialiste."""
    if analysis.status == "failed":
        return "fail", "L'analyse a échoué : refaites le prélèvement ou contactez le laboratoire."
    if analysis.kind == "qc":
        if qc and qc.get("passed"):
            return "ok", "Les données de séquençage sont de qualité suffisante pour l'analyse."
        return "fail", "Qualité insuffisante : les résultats ne seraient pas fiables. Un nouveau séquençage est conseillé."
    if analysis.status in ("queued", "running"):
        return "watch", "Analyse en cours : le rapport sera complété à la fin du traitement."
    notifiable = [d for d in dets if d.notifiable]
    if notifiable:
        names = ", ".join(sorted({d.target for d in notifiable}))
        return "alert", (f"Agent réglementé suspecté ({names}). Ne déplacez pas d'animaux, prévenez votre vétérinaire : "
                         "une confirmation par un laboratoire agréé est obligatoire.")
    if dets:
        names = ", ".join(d.target for d in sorted(dets, key=lambda d: -d.relative_abundance)[:3])
        return "watch", f"Détections à surveiller : {names}. Renforcez la biosécurité et suivez l'évolution."
    return "ok", "Aucun agent ciblé n'a été détecté au-dessus des seuils du panel."


def build_report(db: Session, analysis: Analysis, *, public: bool = False) -> dict:
    """Rapport structuré ; en version publique, la position est arrondie et les identifiants internes retirés."""
    sample = db.get(Sample, analysis.sample_id)
    org = db.get(Organization, analysis.org_id)
    site = db.get(Site, sample.site_id) if sample and sample.site_id else None
    dets = list(db.scalars(select(Detection).where(Detection.analysis_id == analysis.id)
                           .order_by(Detection.relative_abundance.desc())))
    qc_analysis = analysis if analysis.kind == "qc" else db.scalars(
        select(Analysis).where(Analysis.sample_id == analysis.sample_id, Analysis.kind == "qc")
        .order_by(Analysis.id.desc())).first()
    qc = (qc_analysis.result or {}) if qc_analysis else None
    rel = evaluate(db, analysis).to_dict()
    level, conclusion = _conclusion(analysis, dets, qc)
    pipe = PIPELINES.get(analysis.pipeline)

    def pos(v: float | None) -> float | None:
        if v is None:
            return None
        return round(v, 1) if public else round(v, 5)

    alerts = []
    if site and not public:
        for a in db.scalars(select(Alert).where(Alert.site_id == site.id).order_by(Alert.id.desc()).limit(3)):
            alerts.append({"id": a.id, "level": a.level, "title": a.title, "status": a.status})

    # Les consignes d'une alerte du site ne valent que si cette analyse conclut elle-même à une alerte.
    recommendations: list[str] = []
    if level == "alert" and site:
        last = db.scalars(select(Alert).where(Alert.site_id == site.id, Alert.notifiable.is_(True))
                          .order_by(Alert.id.desc())).first()
        recommendations = list(last.recommendations or []) if last else []
    if not recommendations:
        recommendations = {
            "ok": ["Poursuivre la surveillance au rythme habituel."],
            "watch": ["Renforcer la biosécurité (pédiluves, visiteurs, nettoyage).", "Refaire un prélèvement sous 7 jours."],
            "alert": ["Isoler le lot concerné.", "Prévenir le vétérinaire sanitaire.",
                      "Faire confirmer par un laboratoire agréé."],
            "fail": ["Refaire le prélèvement en suivant la notice du kit."],
        }[level]

    return {
        "organization": org.name if org else None,
        "analysis": {
            "id": None if public else analysis.id,
            "kind": analysis.kind,
            "kind_label": KIND_LABELS.get(analysis.kind, analysis.kind),
            "pipeline": analysis.pipeline,
            "pipeline_name": pipe.name if pipe else analysis.pipeline,
            "pipeline_version": analysis.pipeline_version,
            "status": analysis.status,
            "status_label": STATUS_LABELS.get(analysis.status, analysis.status),
            "created_at": analysis.created_at,
            "completed_at": analysis.completed_at,
        },
        "sample": {
            "code": sample.code if sample else None,
            "type": sample.sample_type if sample else None,
            "type_label": SAMPLE_LABELS.get(sample.sample_type, sample.sample_type) if sample else None,
            "host_species": sample.host_species if sample else None,
            "platform": sample.platform if sample else None,
            "collected_at": sample.collected_at if sample else None,
            "country": sample.country if sample else None,
            "latitude": pos(sample.latitude) if sample else None,
            "longitude": pos(sample.longitude) if sample else None,
            "site": site.name if site else None,
        },
        "qc": {k: qc.get(k) for k in ("n_reads", "total_bases", "mean_length", "n50", "mean_quality", "gc_percent",
                                       "pct_reads_q_ok", "passed", "issues")} if qc else None,
        "detections": [{"target": d.target, "category": d.category, "reads": d.reads,
                        "relative_abundance": d.relative_abundance, "confidence": d.confidence,
                        "notifiable": d.notifiable} for d in dets],
        "reliability": rel,
        "conclusion": {"level": level, "text": conclusion},
        "recommendations": recommendations,
        "alerts": alerts,
        "integrity": {"input_sha256": (analysis.result or {}).get("input_sha256")
                      or ((qc_analysis.result or {}).get("input_sha256") if qc_analysis else None)},
        "disclaimer": ("Résultat d'aide à la décision, non diagnostic officiel. Les maladies réglementées doivent être "
                       "confirmées par un laboratoire agréé et déclarées par un vétérinaire."),
    }
