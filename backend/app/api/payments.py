"""Paiements : facturation des organisations, notifications des passerelles, versements, réglages de la console."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope, require_platform_admin, require_roles
from app.models import LicenseRequest, Organization, Role, User
from app.models_features import Payout
from app.models_interfaces import PartnerProfile, PartnerSale
from app.models_payments import Payment, PaymentSettings, PayoutAccount, PayoutTransfer
from app.payments import service as svc
from app.payments.base import Verification
from app.payments.providers import PROVIDERS

router = APIRouter(tags=["Paiements"])
PAYERS = (Role.OWNER, Role.ADMIN)


def _pay_out(p: Payment) -> dict:
    return {"reference": p.reference, "purpose": p.purpose, "ref_id": p.ref_id, "description": p.description,
            "amount_usd": p.amount_usd, "currency": p.currency, "amount": p.amount,
            "amount_display": svc.format_amount(p.amount, p.currency) if p.amount is not None and p.currency else None,
            "provider": p.provider, "provider_label": PROVIDERS[p.provider].info.label if p.provider in PROVIDERS else None,
            "status": p.status, "failure_reason": p.failure_reason, "checkout_url": p.checkout_url if p.status == "pending" else None,
            "created_at": p.created_at, "paid_at": p.paid_at}


def _own(db: Session, ref: str, user: User) -> Payment:
    p = db.scalar(select(Payment).where(Payment.reference == ref))
    if not p or (user.role != Role.PLATFORM_ADMIN and p.org_id != user.org_id):
        raise HTTPException(404, "Paiement introuvable")
    return p


# --- Facturation de l'organisation ---------------------------------------------------
@router.get("/billing")
def billing(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = db.get(Organization, org_scope(user))
    row = svc.settings_row(db)
    packs = []
    for pk in row.credit_packs or []:
        packs.append({**pk, "unit_price_usd": round(pk["price_usd"] / max(1, pk["credits"]), 2),
                      "options": svc.options(db, org, pk["price_usd"])})
    db.commit()
    hist = db.scalars(select(Payment).where(Payment.org_id == org.id).order_by(Payment.id.desc()).limit(50))
    return {"credits": org.analysis_credits, "country": org.country, "packs": packs,
            "payments": [_pay_out(p) for p in hist],
            "bank_instructions": svc.get_settings().bank_transfer_instructions}


class CreditsIn(BaseModel):
    pack_id: str
    provider: str


@router.post("/billing/credits", status_code=201)
def buy_credits(body: CreditsIn, user: User = Depends(require_roles(*PAYERS)), db: Session = Depends(get_db)):
    pack = next((x for x in svc.settings_row(db).credit_packs or [] if x["id"] == body.pack_id), None)
    if not pack:
        raise HTTPException(404, "Offre inconnue")
    p = svc.new_payment(db, org_scope(user), user, "credits", pack["id"],
                        f"{pack['credits']} crédits d'analyse ({pack.get('name', pack['id'])})", float(pack["price_usd"]))
    svc.start_checkout(db, p, body.provider, user)
    return _pay_out(p)


@router.get("/payments/{ref}")
def get_payment(ref: str, refresh: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, ref, user)
    if refresh:
        svc.refresh(db, p)
    org = db.get(Organization, p.org_id)
    out = _pay_out(p)
    if p.status in ("open", "failed", "expired", "cancelled"):
        out["options"] = svc.options(db, org, p.amount_usd)
        db.commit()
    return out


class CheckoutIn(BaseModel):
    provider: str


@router.post("/payments/{ref}/checkout")
def checkout(ref: str, body: CheckoutIn, user: User = Depends(require_roles(*PAYERS)), db: Session = Depends(get_db)):
    p = _own(db, ref, user)
    if p.purpose == "license" and p.status != "succeeded":
        lr = db.get(LicenseRequest, int(p.ref_id))
        if lr and svc.license_paid(db, lr):
            raise HTTPException(409, "Cette licence est déjà payée")
    if p.status == "pending" and p.provider == body.provider and p.checkout_url:
        return _pay_out(p)
    if p.status == "pending":
        # Nouvelle tentative avec un autre moyen : nouvelle référence, l'ancienne session est abandonnée.
        old = p
        p = svc.new_payment(db, old.org_id, user, old.purpose, old.ref_id, old.description, old.amount_usd)
        old.status, old.failure_reason = "cancelled", "Remplacé par un autre moyen de paiement"
    elif p.status in ("failed", "expired", "cancelled"):
        old = p
        p = svc.new_payment(db, old.org_id, user, old.purpose, old.ref_id, old.description, old.amount_usd)
    svc.start_checkout(db, p, body.provider, user)
    return _pay_out(p)


class SandboxIn(BaseModel):
    succeed: bool = True


@router.post("/payments/sandbox/{ref}/complete")
def sandbox_complete(ref: str, body: SandboxIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _pay_out(svc.sandbox_complete(db, _own(db, ref, user), body.succeed))


# --- Notifications des passerelles (sans compte, signature obligatoire) --------------------
@router.get("/payments/webhooks/{provider}")
def webhook_ping(provider: str):
    """CinetPay vérifie la disponibilité de l'adresse par une requête GET."""
    return {"ok": provider in PROVIDERS}


@router.post("/payments/webhooks/{provider}")
async def webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    if len(body) > 256 * 1024:
        raise HTTPException(413, "Notification trop volumineuse")
    return svc.handle_webhook(db, provider, dict(request.headers), body)


# --- Compte de versement ------------------------------------------------------------
class AccountIn(BaseModel):
    method: Literal["mobile_money", "bank", "stripe"]
    provider: Literal["wave", "flutterwave", "stripe", "manual"]
    holder_name: str = Field(min_length=2, max_length=120)
    phone: str | None = None
    bank_code: str | None = Field(default=None, max_length=40)
    account_number: str | None = Field(default=None, max_length=60)
    stripe_account: str | None = None
    currency: str = Field(default="XOF", pattern=r"^[A-Z]{3}$")

    @field_validator("phone")
    @classmethod
    def e164(cls, v):
        if v and not re.fullmatch(r"\+\d{8,15}", v):
            raise ValueError("Numéro au format international, ex. +2250700000001")
        return v

    @field_validator("stripe_account")
    @classmethod
    def acct(cls, v):
        if v and not re.fullmatch(r"acct_[A-Za-z0-9]{6,40}", v):
            raise ValueError("Identifiant de compte Stripe attendu (acct_…)")
        return v


def _mask(v: str | None) -> str | None:
    return None if not v else ("•" * max(0, len(v) - 4) + v[-4:])


def _acct_out(a: PayoutAccount | None) -> dict | None:
    if not a:
        return None
    return {"method": a.method, "provider": a.provider, "holder_name": a.holder_name, "phone": a.phone,
            "bank_code": a.bank_code, "account_number": _mask(a.account_number), "stripe_account": a.stripe_account,
            "currency": a.currency, "updated_at": a.updated_at}


@router.get("/payout-account")
def get_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"account": _acct_out(db.scalar(select(PayoutAccount).where(PayoutAccount.org_id == org_scope(user))))}


@router.put("/payout-account")
def put_account(body: AccountIn, user: User = Depends(require_roles(*PAYERS)), db: Session = Depends(get_db)):
    need = {"wave": ["phone"], "flutterwave": ["bank_code", "account_number"], "stripe": ["stripe_account"], "manual": []}
    missing = [f for f in need[body.provider] if not getattr(body, f)]
    if missing:
        raise HTTPException(422, f"Champs requis pour {body.provider} : {', '.join(missing)}")
    a = db.scalar(select(PayoutAccount).where(PayoutAccount.org_id == org_scope(user)))
    if not a:
        a = PayoutAccount(org_id=org_scope(user))
        db.add(a)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    audit(db, user, "payout_account_update", "organization", a.org_id, provider=body.provider)
    db.commit()
    return {"account": _acct_out(a)}


# --- Console : passerelles, réglages, encaissements, versements --------------------------
def _busy_sources(db: Session, kind: str) -> set[int]:
    ids: set[int] = set()
    for t in db.scalars(select(PayoutTransfer).where(PayoutTransfer.kind == kind,
                                                      PayoutTransfer.status.in_(["processing", "succeeded"]))):
        ids.update(t.source_ids or [])
    return ids


@router.get("/admin/payments")
def admin_overview(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    row = svc.settings_row(db)
    db.commit()
    names = {o.id: o.name for o in db.scalars(select(Organization))}
    pays = list(db.scalars(select(Payment).order_by(Payment.id.desc()).limit(100)))
    totals = defaultdict(float)
    for p in db.scalars(select(Payment).where(Payment.status == "succeeded")):
        totals[p.provider or "?"] += p.amount_usd
    busy_c, busy_p = _busy_sources(db, "contributor"), _busy_sources(db, "partner")
    contributors = []
    for po in db.scalars(select(Payout).where(Payout.status == "pending").order_by(Payout.id)):
        if po.id in busy_c:
            continue
        b = svc.beneficiary_for(db, po.beneficiary_org_id, po.collector, None)
        contributors.append({"id": po.id, "organization": names.get(po.beneficiary_org_id), "collector": po.collector,
                             "amount_usd": po.amount_usd, "method": po.method, "beneficiary_ready": bool(b)})
    partners = []
    for prof in db.scalars(select(PartnerProfile).where(PartnerProfile.status == "active")):
        sales = [s for s in db.scalars(select(PartnerSale).where(PartnerSale.partner_org_id == prof.org_id,
                                                                 PartnerSale.status == "pending")) if s.id not in busy_p]
        if sales:
            acct = db.scalar(select(PayoutAccount).where(PayoutAccount.org_id == prof.org_id))
            partners.append({"org_id": prof.org_id, "brand": prof.brand_name, "n_sales": len(sales),
                             "amount_usd": round(sum(s.commission_usd for s in sales), 2), "account": _acct_out(acct)})
    transfers = [{"id": t.id, "reference": t.reference, "kind": t.kind, "beneficiary": t.beneficiary.get("name"),
                  "organization": names.get(t.beneficiary_org_id), "amount_usd": t.amount_usd,
                  "amount_display": svc.format_amount(t.amount, t.currency), "provider": t.provider, "status": t.status,
                  "error": t.error, "created_at": t.created_at}
                 for t in db.scalars(select(PayoutTransfer).order_by(PayoutTransfer.id.desc()).limit(50))]
    return {"providers": svc.provider_status(db),
            "settings": {"disabled_providers": row.disabled_providers, "routing": row.routing, "fx_rates": row.fx_rates,
                         "credit_packs": row.credit_packs, "payout_max_usd": svc.get_settings().payout_max_usd,
                         "require_license_payment": svc.get_settings().require_license_payment},
            "totals_usd": {k: round(v, 2) for k, v in totals.items()},
            "payments": [{**_pay_out(p), "organization": names.get(p.org_id)} for p in pays],
            "payable": {"contributors": contributors, "partners": partners}, "transfers": transfers}


class SettingsIn(BaseModel):
    disabled_providers: list[str] | None = None
    fx_rates: dict[str, float] | None = None
    credit_packs: list[dict] | None = None
    routing: list[dict] | None = None


@router.put("/admin/payments/settings")
def admin_settings(body: SettingsIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    row = svc.settings_row(db)
    if body.disabled_providers is not None:
        unknown = set(body.disabled_providers) - set(PROVIDERS)
        if unknown:
            raise HTTPException(422, f"Passerelles inconnues : {', '.join(sorted(unknown))}")
        row.disabled_providers = sorted(set(body.disabled_providers))
    if body.fx_rates is not None:
        if any(not re.fullmatch(r"[A-Z]{3}", k) or not (0 < v < 1e7) for k, v in body.fx_rates.items()):
            raise HTTPException(422, "Taux invalides")
        row.fx_rates = body.fx_rates
    if body.credit_packs is not None:
        seen = set()
        for pk in body.credit_packs:
            price = pk.get("price_usd")
            credits = pk.get("credits")
            if not re.fullmatch(r"[a-z0-9-]{2,30}", str(pk.get("id", ""))) or pk["id"] in seen or \
                    isinstance(credits, bool) or not isinstance(credits, int) or not 0 < credits <= 100000 or \
                    isinstance(price, bool) or not isinstance(price, (int, float)) or not 0 < price <= 1_000_000 or \
                    not isinstance(pk.get("name", ""), str) or len(pk.get("name", "")) > 60:
                raise HTTPException(422, "Offre de crédits invalide")
            seen.add(pk["id"])
        row.credit_packs = body.credit_packs
    if body.routing is not None:
        for r in body.routing:
            if not isinstance(r.get("countries"), list) or not isinstance(r.get("providers"), list) or \
                    any(not isinstance(c, str) or not re.fullmatch(r"[A-Z]{2}|\*", c) for c in r["countries"]) or \
                    any(not isinstance(k, str) for k in r["providers"]) or set(r["providers"]) - set(PROVIDERS):
                raise HTTPException(422, "Règle de routage invalide")
        row.routing = body.routing
    audit(db, user, "payment_settings", "payment_settings", 1)
    db.commit()
    return {"ok": True}


class MarkPaidIn(BaseModel):
    note: str = Field(min_length=3, max_length=300)


@router.post("/admin/payments/{ref}/mark-paid")
def mark_paid(ref: str, body: MarkPaidIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    p = _own(db, ref, user)
    if p.provider != "manual":
        raise HTTPException(409, "Seuls les virements se confirment à la main ; les autres passerelles confirment d'elles-mêmes")
    svc.apply(db, p, Verification("succeeded", p.amount, p.currency, p.provider_ref))
    audit(db, user, "payment_mark_paid", "payment", p.id, note=body.note)
    db.commit()
    return _pay_out(p)


@router.post("/admin/payments/reconcile")
def reconcile(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=2)
    n = changed = 0
    for p in db.scalars(select(Payment).where(Payment.status == "pending", Payment.provider.notin_(["manual", "sandbox"]))):
        created = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
        if created > cutoff:
            continue
        n += 1
        before = p.status
        svc.refresh(db, p)
        changed += p.status != before
    return {"checked": n, "updated": changed}


class PayoutIn(BaseModel):
    kind: Literal["contributor", "partner"]
    provider: str
    payout_id: int | None = None
    partner_org_id: int | None = None
    confirm: bool = False


@router.post("/admin/payouts", status_code=201)
def create_payout(body: PayoutIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(422, "Confirmation explicite requise pour envoyer de l'argent")
    if body.kind == "contributor":
        po = db.get(Payout, body.payout_id or 0)
        if not po or po.status != "pending" or po.id in _busy_sources(db, "contributor"):
            raise HTTPException(409, "Versement introuvable ou déjà en cours")
        b = svc.beneficiary_for(db, po.beneficiary_org_id, po.collector, None)
        if not b:
            raise HTTPException(422, "Aucun compte de versement pour ce bénéficiaire")
        t = svc.execute_payout(db, user, "contributor", [po.id], body.provider, po.beneficiary_org_id, b, po.amount_usd)
    else:
        sales = [s for s in db.scalars(select(PartnerSale).where(PartnerSale.partner_org_id == body.partner_org_id,
                                                                 PartnerSale.status == "pending"))
                 if s.id not in _busy_sources(db, "partner")]
        if not sales:
            raise HTTPException(409, "Aucune commission à verser")
        b = svc.beneficiary_for(db, body.partner_org_id, None, None)
        if not b:
            raise HTTPException(422, "Le partenaire n'a pas renseigné de compte de versement")
        t = svc.execute_payout(db, user, "partner", [s.id for s in sales], body.provider, body.partner_org_id, b,
                               round(sum(s.commission_usd for s in sales), 2))
    return {"reference": t.reference, "status": t.status, "error": t.error,
            "amount_display": svc.format_amount(t.amount, t.currency)}


class ConfirmIn(BaseModel):
    succeeded: bool
    provider_ref: str | None = Field(default=None, max_length=120)


@router.post("/admin/payouts/{transfer_id}/confirm")
def confirm_payout(transfer_id: int, body: ConfirmIn, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    t = db.get(PayoutTransfer, transfer_id)
    if not t or t.status != "processing":
        raise HTTPException(409, "Virement introuvable ou déjà clos")
    t.status = "succeeded" if body.succeeded else "failed"
    t.provider_ref = body.provider_ref or t.provider_ref
    if body.succeeded:
        svc.settle_sources(db, t)
    else:
        svc.release_claims(db, t)
    audit(db, user, "payout_confirm", "payout_transfer", t.id, succeeded=body.succeeded)
    db.commit()
    return {"reference": t.reference, "status": t.status}
