"""F9 — Place de marché de pipelines et d'agents publiés par des tiers, validés par l'équipe Sentinya."""
import re
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.specialists import AGENTS
from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import Analysis, ReviewTask, Role, Sample, User
from app.models_features import Installation, Publication
from app.pipelines.registry import PIPELINES

router = APIRouter(prefix="/marketplace", tags=["Place de marché de pipelines et d'agents"])

TRUSTED_HOSTS = {"github.com", "gitlab.com", "ghcr.io", "quay.io", "hub.docker.com", "bitbucket.org"}
ALLOWED_TOOLS = sorted({t for a in AGENTS for t in a.tools})
KINDS = {"qc", "pathogen_panel", "metagenomics_16s", "barcoding", "genotyping", "amr", "virome", "other"}


class PublicationIn(BaseModel):
    item_type: str = Field(pattern="^(pipeline|agent)$")
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9\-]{2,60}$")
    name: str = Field(min_length=3, max_length=200)
    kind: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(min_length=20)
    source_url: str | None = None
    platforms: list[str] = []
    tools: list[str] = []
    instructions: str = ""
    price_per_run_usd: float = Field(default=0.0, ge=0, le=1000)
    validation: dict = {}  # ex. {"true_pos": 48, "false_neg": 2, "true_neg": 49, "false_pos": 1, "reference": "..."}


def _check(body: PublicationIn) -> None:
    if body.key in PIPELINES:
        raise HTTPException(409, "Clé réservée à un pipeline intégré")
    if body.item_type == "pipeline":
        if body.kind not in KINDS:
            raise HTTPException(400, f"Type d'analyse inconnu : {body.kind}")
        host = urlparse(body.source_url or "").hostname or ""
        if not body.source_url or urlparse(body.source_url).scheme != "https" or host not in TRUSTED_HOSTS:
            raise HTTPException(400, "Le code source doit être hébergé en HTTPS sur un dépôt reconnu "
                                     f"({', '.join(sorted(TRUSTED_HOSTS))})")
        if not body.platforms:
            raise HTTPException(400, "Indiquez au moins une plateforme de séquençage")
    else:
        unknown = set(body.tools) - set(ALLOWED_TOOLS)
        if not body.tools or unknown:
            raise HTTPException(400, f"Outils non autorisés : {sorted(unknown) or 'aucun outil'}. "
                                     f"Outils disponibles : {', '.join(ALLOWED_TOOLS)}")
        if re.search(r"ignore (all|previous)|désactive|disable (safety|guard)", body.instructions, re.I):
            raise HTTPException(400, "Les consignes ne peuvent pas contourner les garde-fous")


def _out(p: Publication) -> dict:
    v = p.validation or {}
    pos, neg = v.get("true_pos", 0) + v.get("false_neg", 0), v.get("true_neg", 0) + v.get("false_pos", 0)
    return {"id": p.id, "item_type": p.item_type, "key": p.key, "name": p.name, "kind": p.kind, "version": p.version,
            "description": p.description, "source_url": p.source_url, "platforms": p.platforms, "tools": p.tools,
            "price_per_run_usd": p.price_per_run_usd, "publisher_share": p.publisher_share, "status": p.status,
            "publisher_org_id": p.publisher_org_id,
            "sensitivity": round(v["true_pos"] / pos, 3) if pos else None,
            "specificity": round(v["true_neg"] / neg, 3) if neg else None, "n_reference": pos + neg}


@router.post("/publications", status_code=201)
def publish(body: PublicationIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN, Role.SCIENTIST)),
            db: Session = Depends(get_db)):
    _check(body)
    if db.scalar(select(Publication).where(Publication.key == body.key)):
        raise HTTPException(409, "Clé déjà utilisée")
    p = Publication(publisher_org_id=org_scope(user), **body.model_dump())
    db.add(p)
    db.flush()
    db.add(ReviewTask(org_id=None, kind="publication", ref_id=p.id, scope="platform",
                      title=f"Valider {('le pipeline' if p.item_type == 'pipeline' else 'l agent')} « {p.name} » v{p.version}",
                      payload={"source_url": p.source_url, "tools": p.tools, "validation": p.validation}))
    audit(db, user, "publish", "publication", p.id, key=p.key)
    db.commit()
    return _out(p)


@router.get("")
def catalog(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    builtin = [{"key": p.key, "name": p.name, "kind": p.kind, "version": p.version, "description": p.description,
                "platforms": list(p.platforms), "item_type": "pipeline", "builtin": True, "price_per_run_usd": 0}
               for p in PIPELINES.values()]
    org_id = user.org_id
    installed = {i.publication_id for i in db.scalars(select(Installation).where(Installation.org_id == org_id))} if org_id else set()
    third = [{**_out(p), "builtin": False, "installed": p.id in installed}
             for p in db.scalars(select(Publication).where(Publication.status == "approved").order_by(Publication.id))]
    return {"builtin": builtin, "community": third}


@router.get("/mine")
def my_publications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pubs = list(db.scalars(select(Publication).where(Publication.publisher_org_id == org_scope(user))))
    out = []
    for p in pubs:
        runs = sum(i.runs for i in db.scalars(select(Installation).where(Installation.publication_id == p.id)))
        out.append({**_out(p), "runs": runs, "revenue_usd": round(runs * p.price_per_run_usd * p.publisher_share, 2)})
    return out


@router.post("/{publication_id}/install", status_code=201)
def install(publication_id: int, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    p = db.get(Publication, publication_id)
    if not p or p.status != "approved":
        raise HTTPException(404, "Publication indisponible")
    org_id = org_scope(user)
    if not db.scalar(select(Installation).where(Installation.org_id == org_id, Installation.publication_id == p.id)):
        db.add(Installation(org_id=org_id, publication_id=p.id))
        audit(db, user, "install", "publication", p.id)
        db.commit()
    return {"installed": True, "key": p.key}


class RunIn(BaseModel):
    sample_id: int
    params: dict = {}


@router.post("/{publication_id}/run", status_code=201)
def run_pipeline(publication_id: int, body: RunIn, user: User = Depends(require_roles(
        Role.OWNER, Role.ADMIN, Role.SCIENTIST, Role.VETERINARIAN)), db: Session = Depends(get_db)):
    """Met en file une analyse avec un pipeline installé ; l'usage est compté pour l'éditeur."""
    p = db.get(Publication, publication_id)
    sample = get_owned(db, Sample, body.sample_id, user)
    inst = db.scalar(select(Installation).where(Installation.org_id == sample.org_id, Installation.publication_id == publication_id))
    if not p or p.item_type != "pipeline" or p.status != "approved" or not inst:
        raise HTTPException(400, "Pipeline non installé ou non validé")
    if p.platforms and sample.platform not in p.platforms:
        raise HTTPException(400, f"Pipeline incompatible avec la plateforme {sample.platform}")
    a = Analysis(org_id=sample.org_id, sample_id=sample.id, kind=p.kind, pipeline=p.key, pipeline_version=p.version,
                 status="queued", created_by=user.id,
                 params={**body.params, "marketplace_publication_id": p.id, "source_url": p.source_url})
    inst.runs += 1
    db.add(a)
    db.flush()
    from app.services.partners import on_analysis

    on_analysis(db, a)
    audit(db, user, "marketplace_run", "analysis", a.id, publication=p.key)
    db.commit()
    return {"analysis_id": a.id, "pipeline": p.key, "version": p.version, "price_usd": p.price_per_run_usd}
