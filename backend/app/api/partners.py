"""I6 — portail partenaires : candidature, marque blanche, clients apportés, kits, ventes et commissions."""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope, require_platform_admin, require_roles
from app.models import Analysis, Organization, ReviewTask, Role, User
from app.models_features import Payout
from app.models_interfaces import Kit, PartnerProfile, PartnerSale, Referral
from app.services import partners as svc

router = APIRouter(tags=["Portail partenaires"])
KIT_TYPES = {"water_filter", "air_sampler", "swab", "tissue"}


class BrandIn(BaseModel):
    brand_name: str = Field(min_length=2, max_length=80)
    brand_tagline: str = Field(default="", max_length=160)
    primary_color: str = "#2cf2c0"
    accent_color: str = "#8b5cf6"
    logo_url: str | None = Field(default=None, max_length=500)
    support_email: EmailStr | None = None

    @field_validator("primary_color", "accent_color")
    @classmethod
    def hex_color(cls, v: str) -> str:
        if not svc.HEX.match(v):
            raise ValueError("Couleur attendue au format #RRGGBB")
        return v.lower()

    @field_validator("logo_url")
    @classmethod
    def https_logo(cls, v: str | None) -> str | None:
        if v and not re.match(r"^https://[^\s\"'<>]+$", v):
            raise ValueError("Le logo doit être une adresse https://")
        return v or None


class ApplyIn(BrandIn):
    partner_type: Literal["kit_maker", "distributor", "contributor_network"]


class KitBatchIn(BaseModel):
    kit_type: str
    count: int = Field(ge=1, le=1000)
    prefix: str = Field(default="", max_length=20, pattern=r"^[A-Z0-9-]*$")


class KitSellIn(BaseModel):
    barcodes: list[str] = Field(min_length=1, max_length=1000)
    client_org_id: int | None = None


def _profile(db: Session, user: User) -> PartnerProfile:
    p = db.scalar(select(PartnerProfile).where(PartnerProfile.org_id == org_scope(user)))
    if not p:
        raise HTTPException(404, "Votre organisation n'est pas encore partenaire")
    return p


def _profile_out(p: PartnerProfile) -> dict:
    return {"partner_type": p.partner_type, "status": p.status, "referral_code": p.referral_code,
            "commission_rate": p.commission_rate, "brand": {
                "name": p.brand_name, "tagline": p.brand_tagline, "primary_color": p.primary_color,
                "accent_color": p.accent_color, "logo_url": p.logo_url, "support_email": p.support_email}}


@router.post("/partners/apply", status_code=201)
def apply(body: ApplyIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    if db.scalar(select(PartnerProfile).where(PartnerProfile.org_id == org_id)):
        raise HTTPException(409, "Candidature déjà déposée")
    p = PartnerProfile(org_id=org_id, partner_type=body.partner_type, referral_code=svc.referral_code(db, body.brand_name),
                       **body.model_dump(exclude={"partner_type"}))
    db.add(p)
    db.flush()
    db.add(ReviewTask(org_id=org_id, kind="partner_application", ref_id=p.id, scope="platform",
                      title=f"Candidature partenaire : {body.brand_name}",
                      payload={"type": body.partner_type, "brand": body.brand_name}))
    audit(db, user, "partner_apply", "partner", p.id)
    db.commit()
    return _profile_out(p)


@router.get("/partners/me")
def me(days: int = 90, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    since = datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))
    clients = [r.client_org_id for r in db.scalars(select(Referral).where(Referral.partner_org_id == p.org_id))]
    sales = list(db.scalars(select(PartnerSale).where(PartnerSale.partner_org_id == p.org_id)))
    kits = Counter(k.status for k in db.scalars(select(Kit).where(Kit.partner_org_id == p.org_id)))
    analyses = db.scalar(select(func.count()).select_from(Analysis).where(Analysis.org_id.in_(clients),
                                                                          Analysis.created_at >= since)) if clients else 0
    contributors = db.scalar(select(func.coalesce(func.sum(Payout.amount_usd), 0)).where(
        Payout.beneficiary_org_id.in_(clients + [p.org_id]))) or 0
    by_month: dict[str, float] = {}
    for s in sales:
        key = s.created_at.strftime("%Y-%m")
        by_month[key] = round(by_month.get(key, 0) + s.commission_usd, 2)
    return {
        **_profile_out(p),
        "kpis": {"clients": len(clients), "analyses_period": analyses, "kits": dict(kits),
                 "sales_usd": round(sum(s.amount_usd for s in sales), 2),
                 "commission_pending_usd": round(sum(s.commission_usd for s in sales if s.status == "pending"), 2),
                 "commission_paid_usd": round(sum(s.commission_usd for s in sales if s.status == "paid"), 2),
                 "contributors_revenue_usd": round(float(contributors), 2)},
        "commission_by_month": [{"month": k, "commission_usd": v} for k, v in sorted(by_month.items())][-12:],
        "pricing": {"analysis_list_price": svc.ANALYSIS_LIST_PRICE, "kit_activation_bonus": svc.KIT_ACTIVATION_BONUS},
    }


@router.patch("/partners/me/branding")
def update_branding(body: BrandIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    p = _profile(db, user)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    audit(db, user, "partner_branding", "partner", p.id)
    db.commit()
    return _profile_out(p)


@router.get("/partners/clients")
def clients(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    out = []
    for r in db.scalars(select(Referral).where(Referral.partner_org_id == p.org_id).order_by(Referral.id.desc())):
        org = db.get(Organization, r.client_org_id)
        n = db.scalar(select(func.count()).select_from(Analysis).where(Analysis.org_id == org.id)) or 0
        last = db.scalar(select(func.max(Analysis.created_at)).where(Analysis.org_id == org.id))
        com = db.scalar(select(func.coalesce(func.sum(PartnerSale.commission_usd), 0)).where(
            PartnerSale.partner_org_id == p.org_id, PartnerSale.client_org_id == org.id)) or 0
        out.append({"id": org.id, "name": org.name, "country": org.country, "kind": org.kind, "since": r.created_at,
                    "analyses": n, "last_activity_at": last, "commission_usd": round(float(com), 2)})
    return out


@router.get("/partners/sales")
def sales(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    names = {}
    out = []
    for s in db.scalars(select(PartnerSale).where(PartnerSale.partner_org_id == p.org_id).order_by(PartnerSale.id.desc()).limit(500)):
        if s.client_org_id and s.client_org_id not in names:
            o = db.get(Organization, s.client_org_id)
            names[s.client_org_id] = o.name if o else None
        out.append({"id": s.id, "kind": s.kind, "ref": s.ref, "client": names.get(s.client_org_id), "amount_usd": s.amount_usd,
                    "commission_usd": s.commission_usd, "status": s.status, "created_at": s.created_at})
    return out


@router.get("/partners/kits")
def kits(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, user)
    names = {}
    out = []
    for k in db.scalars(select(Kit).where(Kit.partner_org_id == p.org_id).order_by(Kit.id.desc()).limit(1000)):
        if k.sold_to_org_id and k.sold_to_org_id not in names:
            names[k.sold_to_org_id] = db.get(Organization, k.sold_to_org_id).name
        out.append({"barcode": k.barcode, "kit_type": k.kit_type, "status": k.status, "client": names.get(k.sold_to_org_id),
                    "created_at": k.created_at})
    return out


@router.post("/partners/kits", status_code=201)
def create_kits(body: KitBatchIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    p = _profile(db, user)
    if p.status != "active":
        raise HTTPException(403, "Partenariat pas encore validé")
    if p.partner_type not in ("kit_maker", "distributor"):
        raise HTTPException(403, "Réservé aux fabricants et distributeurs de kits")
    if body.kit_type not in KIT_TYPES:
        raise HTTPException(422, "Type de kit inconnu")
    prefix = body.prefix or p.referral_code.split("-")[0]
    start = (db.scalar(select(func.count()).select_from(Kit).where(Kit.partner_org_id == p.org_id)) or 0) + 1
    codes = []
    for i in range(start, start + body.count):
        code = f"{prefix}-{body.kit_type[:1].upper()}-{i:05d}"
        while db.scalar(select(Kit).where(Kit.barcode == code)):
            code += "X"
        db.add(Kit(barcode=code, kit_type=body.kit_type, partner_org_id=p.org_id))
        codes.append(code)
    audit(db, user, "partner_kits", "partner", p.id, count=body.count)
    db.commit()
    return {"created": len(codes), "first": codes[0], "last": codes[-1], "barcodes": codes}


@router.post("/partners/kits/sell")
def sell_kits(body: KitSellIn, user: User = Depends(require_roles(Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    p = _profile(db, user)
    if body.client_org_id and not db.scalar(select(Referral).where(Referral.partner_org_id == p.org_id,
                                                                    Referral.client_org_id == body.client_org_id)):
        raise HTTPException(404, "Client inconnu de votre réseau")
    done, refused = [], []
    for code in body.barcodes:
        k = db.scalar(select(Kit).where(Kit.barcode == code.strip(), Kit.partner_org_id == p.org_id))
        if not k or k.status != "available":
            refused.append(code)
            continue
        k.status, k.sold_to_org_id = "sold", body.client_org_id
        done.append(code)
    audit(db, user, "partner_kits_sold", "partner", p.id, count=len(done))
    db.commit()
    return {"sold": done, "refused": refused}


# --- Public : marque blanche sur l'écran de connexion --------------------------------
@router.get("/public/brand/{code}")
def public_brand(code: str, db: Session = Depends(get_db)):
    b = svc.brand(svc.active_partner_by_code(db, code))
    if not b:
        raise HTTPException(404, "Code partenaire inconnu")
    return b


@router.get("/branding")
def my_branding(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Marque affichée à l'utilisateur : celle de son partenaire, ou la sienne s'il est partenaire."""
    if not user.org_id:
        return {"brand": None}
    own = db.scalar(select(PartnerProfile).where(PartnerProfile.org_id == user.org_id))
    return {"brand": svc.brand(own) or svc.brand(svc.partner_of(db, user.org_id))}


# --- Console : versement des commissions ----------------------------------------------
@router.post("/admin/partners/{partner_org_id}/commissions/paid")
def pay_commissions(partner_org_id: int, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(PartnerSale).where(PartnerSale.partner_org_id == partner_org_id,
                                                     PartnerSale.status == "pending")))
    from app.models_payments import PayoutClaim

    engaged = set(db.scalars(select(PayoutClaim.source_id).where(PayoutClaim.kind == "partner")))
    rows = [s for s in rows if s.id not in engaged]  # déjà dans un virement en cours : ne pas payer deux fois
    for s in rows:
        s.status = "paid"
    audit(db, user, "partner_commissions_paid", "partner", partner_org_id, n=len(rows))
    db.commit()
    return {"paid": len(rows), "amount_usd": round(sum(s.commission_usd for s in rows), 2)}


@router.get("/admin/partners")
def list_partners(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(PartnerProfile).order_by(PartnerProfile.id)):
        pending = db.scalar(select(func.coalesce(func.sum(PartnerSale.commission_usd), 0)).where(
            PartnerSale.partner_org_id == p.org_id, PartnerSale.status == "pending")) or 0
        n = db.scalar(select(func.count()).select_from(Referral).where(Referral.partner_org_id == p.org_id)) or 0
        out.append({"org_id": p.org_id, "brand": p.brand_name, "type": p.partner_type, "status": p.status,
                    "referral_code": p.referral_code, "clients": n, "commission_pending_usd": round(float(pending), 2)})
    return out
