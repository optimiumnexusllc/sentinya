"""I5 — portail de données des acheteurs : fiche, contrats, téléchargement, clés et accès programmatique."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope, require_roles
from app.models import Dataset, LicenseRequest, Organization, Role, User
from app.models_interfaces import ApiKey
from app.services import dataportal

router = APIRouter(tags=["Portail de données"])
SCOPES = {"data:read", "partner:write"}


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# --- Fiche et contrats -------------------------------------------------------------
@router.get("/datahub/catalog/{dataset_id}")
def dataset_detail(dataset_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ds = db.get(Dataset, dataset_id)
    if not ds or (ds.status != "published" and ds.org_id != user.org_id and user.role != Role.PLATFORM_ADMIN):
        raise HTTPException(404, "Jeu de données indisponible")
    out = dataportal.detail(db, ds)
    mine = None
    if user.org_id:
        lr = db.scalars(select(LicenseRequest).where(LicenseRequest.dataset_id == ds.id,
                                                     LicenseRequest.buyer_org_id == user.org_id)
                        .order_by(LicenseRequest.id.desc())).first()
        mine = {"id": lr.id, "status": lr.status} if lr else None
    return {**out, "my_license": mine}


@router.get("/datahub/contracts")
def contracts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    out = []
    for lr in db.scalars(select(LicenseRequest).where(LicenseRequest.buyer_org_id == org_id)
                         .order_by(LicenseRequest.id.desc())):
        ds = db.get(Dataset, lr.dataset_id)
        from app.core.config import get_settings
        from app.models_payments import Payment
        from app.payments.service import license_paid

        paid = lr.status == "approved" and (not get_settings().require_license_payment or license_paid(db, lr))
        pay = db.scalar(select(Payment).where(Payment.purpose == "license", Payment.ref_id == str(lr.id))
                        .order_by(Payment.id.desc()))
        terms = dataportal.ensure_terms(db, lr) if paid else None
        use = dataportal.usage(db, lr)
        now = datetime.now(timezone.utc)
        active = bool(terms and dataportal._aware(terms.ends_at) >= now)
        out.append({
            "id": lr.id, "dataset_id": lr.dataset_id, "dataset": ds.name if ds else None, "niche": ds.niche if ds else None,
            "license_type": ds.license_type if ds else None, "status": lr.status, "price_usd": lr.price_usd,
            "intended_use": lr.intended_use, "requested_at": lr.created_at,
            "starts_at": terms.starts_at if terms else None, "ends_at": terms.ends_at if terms else None,
            "max_downloads": terms.max_downloads if terms else None, "active": active, **use,
            "awaiting_payment": lr.status == "approved" and not paid,
            "payment": {"reference": pay.reference, "status": pay.status, "amount_usd": pay.amount_usd} if pay else None,
        })
    db.commit()
    return out


def _render(rows: list[dict], fmt: str, name: str) -> Response:
    if fmt == "json":
        return Response(json.dumps(rows, ensure_ascii=False, indent=1), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["record_id", "sample_type", "host_species", "platform", "country", "collected_month", "latitude",
                "longitude", "n_reads", "mean_quality", "taxon", "category", "relative_abundance", "confidence"])
    for r in rows:
        q = r.get("qc") or {}
        base = [r["record_id"], r["sample_type"], r["host_species"], r["platform"], r["country"], r["collected_month"],
                r["latitude"], r["longitude"], q.get("n_reads"), q.get("mean_quality")]
        for t in r["taxa"] or [{}]:
            w.writerow(base + [t.get("taxon"), t.get("category"), t.get("relative_abundance"), t.get("confidence")])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/datahub/licenses/{license_id}/download")
def download(license_id: int, format: str = Query("csv", pattern="^(csv|json)$"),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lr = db.get(LicenseRequest, license_id)
    if not lr:
        raise HTTPException(404, "Licence introuvable")
    ds = db.get(Dataset, lr.dataset_id)
    rows = dataportal.records(db, ds)
    dataportal.consume(db, lr, org_scope(user), "web", len(rows))
    audit(db, user, "dataset_download", "license_request", lr.id, format=format, records=len(rows))
    db.commit()
    return _render(rows, format, f"sentinya-{ds.niche}-licence-{lr.id}")


# --- Clés d'accès -----------------------------------------------------------------
class KeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = ["data:read"]


def _key_out(k: ApiKey) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "revoked": k.revoked,
            "last_used_at": k.last_used_at, "created_at": k.created_at}


@router.post("/keys", status_code=201)
def create_key(body: KeyIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    bad = set(body.scopes) - SCOPES
    if bad or not body.scopes:
        raise HTTPException(422, f"Portée inconnue : {', '.join(sorted(bad)) or 'aucune'}")
    raw = "sk_live_" + secrets.token_urlsafe(32)
    k = ApiKey(org_id=org_scope(user), name=body.name, prefix=raw[:14], key_hash=_key_hash(raw),
               scopes=sorted(set(body.scopes)), created_by=user.id)
    db.add(k)
    db.flush()
    audit(db, user, "create_api_key", "api_key", k.id, scopes=k.scopes)
    db.commit()
    return {**_key_out(k), "key": raw}


@router.get("/keys")
def list_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_key_out(k) for k in db.scalars(select(ApiKey).where(ApiKey.org_id == org_scope(user)).order_by(ApiKey.id.desc()))]


@router.delete("/keys/{key_id}")
def revoke_key(key_id: int, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    k = db.get(ApiKey, key_id)
    if not k or k.org_id != user.org_id:
        raise HTTPException(404, "Introuvable")
    k.revoked = True
    audit(db, user, "revoke_api_key", "api_key", k.id)
    db.commit()
    return _key_out(k)


def api_key_auth(scope: str):
    def dep(x_api_key: str = Header(...), db: Session = Depends(get_db)) -> ApiKey:
        k = db.scalar(select(ApiKey).where(ApiKey.key_hash == _key_hash(x_api_key)))
        if not k or k.revoked:
            raise HTTPException(401, "Clé d'accès invalide ou révoquée")
        if scope not in (k.scopes or []):
            raise HTTPException(403, f"Cette clé n'a pas la portée {scope}")
        k.last_used_at = datetime.now(timezone.utc)
        return k
    return dep


# --- Accès programmatique (clé d'accès) ----------------------------------------------
@router.get("/v1/data/licenses")
def api_licenses(key: ApiKey = Depends(api_key_auth("data:read")), db: Session = Depends(get_db)):
    out = []
    from app.core.config import get_settings
    from app.payments.service import license_paid

    for lr in db.scalars(select(LicenseRequest).where(LicenseRequest.buyer_org_id == key.org_id,
                                                      LicenseRequest.status == "approved")):
        if get_settings().require_license_payment and not license_paid(db, lr):
            continue
        ds = db.get(Dataset, lr.dataset_id)
        t = dataportal.ensure_terms(db, lr)
        out.append({"license_id": lr.id, "dataset": ds.name, "niche": ds.niche, "ends_at": t.ends_at,
                    "records": len(ds.sample_ids or [])})
    db.commit()
    return {"organization": db.get(Organization, key.org_id).name, "licenses": out}


@router.get("/v1/data/licenses/{license_id}/records")
def api_records(license_id: int, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000),
                key: ApiKey = Depends(api_key_auth("data:read")), db: Session = Depends(get_db)):
    lr = db.get(LicenseRequest, license_id)
    if not lr:
        raise HTTPException(404, "Licence introuvable")
    rows = dataportal.records(db, db.get(Dataset, lr.dataset_id))
    page = rows[offset:offset + limit]
    # Une lecture complète compte pour un téléchargement : seule la première page est décomptée.
    dataportal.consume(db, lr, key.org_id, "api", len(page), api_key_id=key.id, count=offset == 0)
    db.commit()
    nxt = offset + limit if offset + limit < len(rows) else None
    return {"license_id": lr.id, "total": len(rows), "offset": offset, "next_offset": nxt, "records": page}
