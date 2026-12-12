"""F2 — Fiabilité, étalonnage des pipelines et certificats vérifiables."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, require_platform_admin
from app.models import Analysis, User
from app.models_features import Benchmark
from app.science.reliability import verify_manifest
from app.services.reliability import certificate, evaluate

router = APIRouter(tags=["Fiabilité et certificats"])


class BenchmarkIn(BaseModel):
    pipeline_key: str
    pipeline_version: str
    description: str = ""
    true_pos: int = Field(ge=0)
    false_neg: int = Field(ge=0)
    true_neg: int = Field(ge=0)
    false_pos: int = Field(ge=0)


class CertificateIn(BaseModel):
    manifest: dict
    signature: str


@router.post("/admin/benchmarks", status_code=201)
def add_benchmark(body: BenchmarkIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    b = Benchmark(created_by=user.id, **body.model_dump())
    db.add(b)
    db.flush()
    audit(db, user, "add_benchmark", "benchmark", b.id, pipeline=body.pipeline_key)
    db.commit()
    return {"id": b.id}


@router.get("/admin/benchmarks")
def list_benchmarks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    out = []
    for b in db.scalars(select(Benchmark).order_by(Benchmark.id.desc())):
        pos, neg = b.true_pos + b.false_neg, b.true_neg + b.false_pos
        out.append({"id": b.id, "pipeline_key": b.pipeline_key, "pipeline_version": b.pipeline_version,
                    "description": b.description, "n": pos + neg,
                    "sensitivity": round(b.true_pos / pos, 3) if pos else None,
                    "specificity": round(b.true_neg / neg, 3) if neg else None, "created_at": b.created_at})
    return out


@router.get("/analyses/{analysis_id}/reliability")
def reliability(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return evaluate(db, get_owned(db, Analysis, analysis_id, user)).to_dict()


@router.get("/analyses/{analysis_id}/certificate")
def get_certificate(analysis_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = get_owned(db, Analysis, analysis_id, user)
    cert = certificate(db, a)
    audit(db, user, "issue_certificate", "analysis", a.id, grade=cert["manifest"]["reliability"]["grade"])
    db.commit()
    return cert


@router.post("/certificates/verify")
def verify(body: CertificateIn, user: User = Depends(get_current_user)):
    ok = verify_manifest(body.manifest, body.signature, get_settings().secret_key)
    return {"valid": ok, "message": "Certificat authentique et non modifié" if ok else "Certificat invalide ou modifié"}
