"""F2 — calcule la fiabilité d'une analyse et produit un certificat signé, rejouable à l'identique."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Analysis, Detection, Sample
from app.models_features import Benchmark
from app.pipelines.registry import PIPELINES
from app.science.reliability import BenchmarkStats, Reliability, compute_reliability, sha256_file, sign_manifest

CERT_VERSION = "sentinya-cert/1"


def benchmark_stats(db: Session, pipeline_key: str, version: str) -> BenchmarkStats | None:
    row = db.execute(
        select(func.sum(Benchmark.true_pos), func.sum(Benchmark.false_neg), func.sum(Benchmark.true_neg),
               func.sum(Benchmark.false_pos))
        .where(Benchmark.pipeline_key == pipeline_key, Benchmark.pipeline_version == version)
    ).one()
    if row[0] is None:
        return None
    return BenchmarkStats(*(int(x or 0) for x in row))


def _qc_for(db: Session, sample_id: int) -> dict | None:
    qc = db.scalars(select(Analysis).where(Analysis.sample_id == sample_id, Analysis.kind == "qc")
                    .order_by(Analysis.id.desc())).first()
    return qc.result if qc else None


def evaluate(db: Session, analysis: Analysis) -> Reliability:
    qc = analysis.result if analysis.kind == "qc" else _qc_for(db, analysis.sample_id)
    dets = [] if analysis.kind == "qc" else [
        {"target": d.target, "reads": d.reads, "confidence": d.confidence}
        for d in db.scalars(select(Detection).where(Detection.analysis_id == analysis.id))
    ]
    bench = benchmark_stats(db, analysis.pipeline, analysis.pipeline_version)
    pipe = PIPELINES.get(analysis.pipeline)
    validated = bool(pipe and pipe.engine == "builtin") or bool(bench and bench.n >= 30
                                                                and bench.sensitivity >= 0.9 and bench.specificity >= 0.9)
    return compute_reliability(qc, dets, bench, validated)


def attach_reliability(db: Session, analysis: Analysis) -> dict:
    rel = evaluate(db, analysis).to_dict()
    analysis.result = {**(analysis.result or {}), "reliability": rel}
    return rel


def certificate(db: Session, analysis: Analysis) -> dict:
    sample = db.get(Sample, analysis.sample_id)
    settings = get_settings()
    dets = list(db.scalars(select(Detection).where(Detection.analysis_id == analysis.id).order_by(Detection.id)))
    manifest = {
        "version": CERT_VERSION,
        "analysis_id": analysis.id,
        "organization_id": analysis.org_id,
        "sample": {"id": sample.id, "code": sample.code, "type": sample.sample_type, "country": sample.country,
                   "collected_at": sample.collected_at.isoformat() if sample.collected_at else None},
        "input_sha256": (analysis.result or {}).get("input_sha256") or sha256_file(sample.raw_file_path),
        "pipeline": {"key": analysis.pipeline, "version": analysis.pipeline_version},
        "parameters": analysis.params or {},
        "ai": {"mode": "llm" if settings.llm_enabled else "offline",
               "model": settings.llm_model if settings.llm_enabled else None},
        "results": [{"target": d.target, "reads": d.reads, "relative_abundance": d.relative_abundance,
                     "confidence": d.confidence, "notifiable": d.notifiable} for d in dets],
        "qc": {k: (analysis.result or {}).get(k) for k in ("n_reads", "mean_quality", "n50", "passed")}
        if analysis.kind == "qc" else None,
        "reliability": evaluate(db, analysis).to_dict(),
        "issued_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    return {"manifest": manifest, "signature": sign_manifest(manifest, settings.secret_key), "algorithm": "HMAC-SHA256"}
