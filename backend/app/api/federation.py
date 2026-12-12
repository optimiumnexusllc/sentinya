"""F10 — Nœuds souverains et requêtes fédérées par agrégats signés."""
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, require_platform_admin
from app.models import Detection, Sample, Site, User
from app.models_features import FederatedNode
from app.science.federation import k_anonymize, merge, sign, verify

router = APIRouter(prefix="/federation", tags=["Déploiement souverain et fédéré"])


class QueryIn(BaseModel):
    query: str = Field(pattern="^(detection_counts|sample_counts)$")
    days: int = Field(default=90, ge=1, le=3650)
    target: str | None = None


class NodeIn(BaseModel):
    name: str
    region: str
    url: str = Field(pattern=r"^https?://")


def run_local(db: Session, q: QueryIn) -> dict:
    """Exécute la requête sur les données de ce nœud et ne renvoie que des agrégats k-anonymes."""
    since = datetime.now(timezone.utc) - timedelta(days=q.days)
    groups: dict[tuple, set] = {}
    if q.query == "detection_counts":
        stmt = (select(Detection.target, Site.country, Site.id).join(Site, Site.id == Detection.site_id)
                .where(Detection.created_at >= since))
        if q.target:
            stmt = stmt.where(Detection.target == q.target)
        for target, country, site_id in db.execute(stmt):
            groups.setdefault((country, target), set()).add(site_id)
    else:
        stmt = select(Sample.country, Sample.sample_type, Sample.id).where(
            Sample.created_at >= since, Sample.consent_data_sharing.is_(True))
        for country, stype, sid in db.execute(stmt):
            groups.setdefault((country or "??", stype), set()).add(sid)
    rows, suppressed = k_anonymize(groups)
    s = get_settings()
    return {"node_id": s.node_id, "region": s.node_region, "query": q.query, "rows": rows, "suppressed": suppressed}


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    s = get_settings()
    return {"node_id": s.node_id, "region": s.node_region, "enforce_residency": s.enforce_residency,
            "federation_enabled": bool(s.federation_secret)}


@router.post("/query")
def node_query(body: QueryIn, x_federation_signature: str = Header(...), x_federation_timestamp: int = Header(...),
               db: Session = Depends(get_db)):
    """Point d'entrée appelé par le coordinateur ; requête signée, horodatée (anti-rejeu)."""
    secret = get_settings().federation_secret
    if not secret or not verify(body.model_dump(), x_federation_signature, x_federation_timestamp, secret):
        raise HTTPException(401, "Requête fédérée non authentifiée ou expirée")
    return run_local(db, body)


@router.post("/nodes", status_code=201)
def add_node(body: NodeIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    n = FederatedNode(**body.model_dump())
    db.add(n)
    db.flush()
    audit(db, user, "add_node", "federated_node", n.id, region=body.region)
    db.commit()
    return {"id": n.id}


class NodeUpdate(BaseModel):
    enabled: bool


@router.patch("/nodes/{node_id}")
def update_node(node_id: int, body: NodeUpdate, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    n = db.get(FederatedNode, node_id)
    if not n:
        raise HTTPException(404, "Introuvable")
    n.enabled = body.enabled
    audit(db, user, "update_node", "federated_node", n.id, enabled=body.enabled)
    db.commit()
    return {"id": n.id, "enabled": n.enabled}


@router.get("/nodes")
def list_nodes(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    return [{"id": n.id, "name": n.name, "region": n.region, "url": n.url, "enabled": n.enabled,
             "last_seen_at": n.last_seen_at} for n in db.scalars(select(FederatedNode))]


def _post(url: str, json_body: dict, headers: dict) -> dict:
    r = httpx.post(url, json=json_body, headers=headers, timeout=30)
    r.raise_for_status()
    return r.json()


@router.post("/fanout")
def fanout(body: QueryIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    """Envoie la requête à tous les nœuds actifs et fusionne leurs agrégats avec ceux du nœud local."""
    secret = get_settings().federation_secret
    if not secret:
        raise HTTPException(400, "Fédération non configurée (SENTINYA_FEDERATION_SECRET)")
    results, errors = [run_local(db, body)], []
    payload = body.model_dump()
    for n in db.scalars(select(FederatedNode).where(FederatedNode.enabled.is_(True))):
        sig, ts = sign(payload, secret)
        try:
            results.append(_post(f"{n.url.rstrip('/')}/api/federation/query", payload,
                                 {"X-Federation-Signature": sig, "X-Federation-Timestamp": str(ts)}))
            n.last_seen_at = datetime.now(timezone.utc)
        except httpx.HTTPStatusError as exc:  # un nœud indisponible ne bloque pas les autres
            errors.append({"node": n.name, "error": f"injoignable (réponse HTTP {exc.response.status_code})"})
        except Exception as exc:
            errors.append({"node": n.name, "error": f"injoignable ({type(exc).__name__})"})
    audit(db, user, "federated_query", "federation", None, query=body.query, nodes=len(results))
    db.commit()
    return {**merge(results), "errors": errors}
