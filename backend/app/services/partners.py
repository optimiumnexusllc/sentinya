"""I6 — partenaires : parrainage, commissions automatiques, marque blanche."""
from __future__ import annotations

import re
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models_interfaces import Kit, PartnerProfile, PartnerSale, Referral

# Prix catalogue d'une analyse (USD, zone A) servant de base aux commissions des partenaires.
ANALYSIS_LIST_PRICE = {"pathogen_panel": 35.0, "metagenomics_16s": 45.0, "barcoding": 15.0, "genotyping": 25.0,
                       "amr": 40.0, "qc": 0.0}
KIT_ACTIVATION_BONUS = 2.0
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def referral_code(db: Session, brand: str) -> str:
    base = re.sub(r"[^A-Z0-9]", "", brand.upper())[:6] or "SENT"
    while True:
        code = f"{base}-{secrets.randbelow(9000) + 1000}"
        if not db.scalar(select(PartnerProfile).where(PartnerProfile.referral_code == code)):
            return code


def active_partner_by_code(db: Session, code: str | None) -> PartnerProfile | None:
    if not code:
        return None
    p = db.scalar(select(PartnerProfile).where(PartnerProfile.referral_code == code.strip().upper()))
    return p if p and p.status == "active" else None


def partner_of(db: Session, client_org_id: int) -> PartnerProfile | None:
    ref = db.scalar(select(Referral).where(Referral.client_org_id == client_org_id))
    if not ref:
        return None
    p = db.scalar(select(PartnerProfile).where(PartnerProfile.org_id == ref.partner_org_id))
    return p if p and p.status == "active" else None


def _record(db: Session, partner: PartnerProfile, client_org_id: int | None, kind: str, ref: str, amount: float,
            commission: float) -> PartnerSale | None:
    if db.scalar(select(PartnerSale).where(PartnerSale.partner_org_id == partner.org_id, PartnerSale.kind == kind,
                                           PartnerSale.ref == ref)):
        return None  # déjà comptée : une vente ne rapporte qu'une fois
    sale = PartnerSale(partner_org_id=partner.org_id, client_org_id=client_org_id, kind=kind, ref=ref,
                       amount_usd=round(amount, 2), commission_usd=round(commission, 2))
    try:
        with db.begin_nested():
            db.add(sale)
    except IntegrityError:
        return None
    return sale


def on_analysis(db: Session, analysis) -> PartnerSale | None:
    """Une analyse lancée par un client apporté rapporte une commission au partenaire."""
    partner = partner_of(db, analysis.org_id)
    price = ANALYSIS_LIST_PRICE.get(analysis.kind, 0.0)
    if not partner or price <= 0:
        return None
    return _record(db, partner, analysis.org_id, "analysis", f"analysis:{analysis.id}", price, price * partner.commission_rate)


def on_kit_used(db: Session, kit: Kit, client_org_id: int) -> PartnerSale | None:
    """Un kit du partenaire activé sur le terrain lui rapporte une prime fixe."""
    if not kit.partner_org_id:
        return None
    partner = db.scalar(select(PartnerProfile).where(PartnerProfile.org_id == kit.partner_org_id))
    if not partner or partner.status != "active":
        return None
    return _record(db, partner, client_org_id, "kit", f"kit:{kit.barcode}", KIT_ACTIVATION_BONUS, KIT_ACTIVATION_BONUS)


def brand(p: PartnerProfile | None) -> dict | None:
    if not p or p.status != "active":
        return None
    return {"name": p.brand_name, "tagline": p.brand_tagline, "primary_color": p.primary_color,
            "accent_color": p.accent_color, "logo_url": p.logo_url, "support_email": p.support_email,
            "referral_code": p.referral_code}
