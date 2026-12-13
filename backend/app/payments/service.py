"""Orchestration des paiements : routage, conversion, encaissement idempotent, livraison, versements."""
from __future__ import annotations

import math
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException
import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.models import AuditLog, LicenseRequest, Organization, User
from app.models_payments import Payment, PaymentEvent, PaymentSettings, PayoutAccount, PayoutClaim, PayoutTransfer
from app.payments.base import ProviderError, ProviderUncertain, SignatureError, Verification, WebhookEvent, minor


def _call(fn, *args):
    """Appelle une passerelle ; une panne réseau devient une erreur à l'issue incertaine, jamais une erreur 500."""
    try:
        return fn(*args)
    except httpx.HTTPError as exc:
        raise ProviderUncertain(f"Passerelle injoignable ({type(exc).__name__})") from exc
from app.payments.providers import PROVIDERS

UEMOA = ["CI", "SN", "ML", "BF", "BJ", "TG", "NE", "GW"]
CEMAC = ["CM", "GA", "CG", "TD", "CF", "GQ"]
COUNTRY_CURRENCY = {**{c: "XOF" for c in UEMOA}, **{c: "XAF" for c in CEMAC}, "NG": "NGN", "GH": "GHS", "KE": "KES",
                    "ZA": "ZAR", "UG": "UGX", "TZ": "TZS", "GN": "GNF", "CD": "CDF"}
DEFAULT_FX = {"XOF": 600.0, "XAF": 600.0, "EUR": 0.92, "GBP": 0.79, "NGN": 1550.0, "GHS": 15.5, "KES": 129.0,
              "ZAR": 18.2, "UGX": 3750.0, "TZS": 2650.0, "GNF": 8600.0, "CDF": 2850.0}
DEFAULT_PACKS = [{"id": "decouverte", "name": "Découverte", "credits": 20, "price_usd": 49},
                 {"id": "cooperative", "name": "Coopérative", "credits": 100, "price_usd": 199},
                 {"id": "reseau", "name": "Réseau", "credits": 500, "price_usd": 790}]
DEFAULT_ROUTING = [
    {"countries": UEMOA, "providers": ["wave", "cinetpay", "flutterwave", "stripe", "manual", "sandbox"]},
    {"countries": CEMAC, "providers": ["cinetpay", "flutterwave", "stripe", "manual", "sandbox"]},
    {"countries": ["NG", "GH", "KE", "ZA"], "providers": ["paystack", "flutterwave", "stripe", "manual", "sandbox"]},
    {"countries": ["*"], "providers": ["stripe", "flutterwave", "manual", "sandbox"]},
]


def settings_row(db: Session) -> PaymentSettings:
    row = db.get(PaymentSettings, 1)
    if not row:
        row = PaymentSettings(id=1, disabled_providers=[], routing=DEFAULT_ROUTING, fx_rates=DEFAULT_FX,
                              credit_packs=DEFAULT_PACKS)
        db.add(row)
        db.flush()
    return row


def provider_status(db: Session) -> list[dict]:
    row = settings_row(db)
    return [{"key": p.key, "label": p.info.label, "methods": p.info.methods, "payouts": p.info.payouts,
             "notes": p.info.notes, "configured": p.configured(),
             "enabled": p.configured() and p.key not in (row.disabled_providers or []),
             "currencies": sorted(p.currencies) if p.currencies else "toutes"} for p in PROVIDERS.values()]


def _currency_for(provider_key: str, country: str, fx: dict) -> str:
    p = PROVIDERS[provider_key]
    local = COUNTRY_CURRENCY.get(country)
    if provider_key in ("stripe", "manual"):
        return "USD"
    if local and (p.currencies is None or local in p.currencies) and local in fx:
        return local
    if p.currencies is None or "USD" in p.currencies:
        return "USD"
    return sorted(p.currencies)[0]


def convert(amount_usd: float, currency: str, fx: dict) -> int:
    """Montant en unités mineures ; franc CFA arrondi au multiple de 5 supérieur (exigence CinetPay, pratique courante)."""
    if currency == "USD":
        return minor(amount_usd, "USD")
    rate = fx.get(currency)
    if not rate:
        raise HTTPException(422, f"Aucun taux de change configuré pour {currency}")
    value = amount_usd * float(rate)
    if currency in ("XOF", "XAF"):
        return int(math.ceil(value / 5) * 5)
    return minor(value, currency)


def options(db: Session, org: Organization, amount_usd: float) -> list[dict]:
    row = settings_row(db)
    country = (org.country or "").upper()
    rule = next((r for r in row.routing or [] if country in r.get("countries", []) or "*" in r.get("countries", [])), None)
    order = (rule or {}).get("providers") or list(PROVIDERS)
    out = []
    for key in order:
        p = PROVIDERS.get(key)
        if not p or not p.configured() or key in (row.disabled_providers or []):
            continue
        cur = _currency_for(key, country, row.fx_rates or {})
        if p.currencies is not None and cur not in p.currencies:
            continue
        try:
            amt = convert(amount_usd, cur, row.fx_rates or {})
        except HTTPException:
            continue
        out.append({"provider": key, "label": p.info.label, "methods": p.info.methods, "currency": cur, "amount": amt,
                    "display": format_amount(amt, cur)})
    return out


def format_amount(amount_minor: int, currency: str) -> str:
    from app.payments.base import major
    v = major(amount_minor, currency)
    txt = f"{v:,.0f}" if v == int(v) else f"{v:,.2f}"
    return f"{txt.replace(',', ' ')} {currency}"


def new_payment(db: Session, org_id: int, user: User | None, purpose: str, ref_id: str | None, description: str,
                amount_usd: float) -> Payment:
    if amount_usd <= 0:
        raise HTTPException(422, "Montant invalide")
    p = Payment(reference="pay_" + secrets.token_urlsafe(12).replace("-", "a").replace("_", "b"), org_id=org_id,
                purpose=purpose, ref_id=ref_id, description=description[:200], amount_usd=round(amount_usd, 2),
                created_by=user.id if user else None)
    db.add(p)
    db.flush()
    return p


def start_checkout(db: Session, payment: Payment, provider_key: str, user: User) -> Payment:
    if payment.status in ("succeeded",):
        raise HTTPException(409, "Ce paiement est déjà réglé")
    org = db.get(Organization, payment.org_id)
    opts = {o["provider"]: o for o in options(db, org, payment.amount_usd)}
    if provider_key not in opts:
        raise HTTPException(422, "Moyen de paiement indisponible pour votre pays ou non configuré")
    o = opts[provider_key]
    payment.provider, payment.currency, payment.amount = provider_key, o["currency"], o["amount"]
    try:
        co = _call(PROVIDERS[provider_key].create_checkout, payment, {"email": user.email, "name": user.full_name,
                                                                      "country": org.country})
    except ProviderError as exc:
        payment.status, payment.failure_reason = "failed", str(exc)[:300]
        db.commit()
        raise HTTPException(502, str(exc)) from exc
    payment.provider_ref, payment.checkout_url, payment.status = co.provider_ref, co.url, "pending"
    payment.failure_reason = None
    audit(db, user, "payment_checkout", "payment", payment.id, provider=provider_key, amount=payment.amount,
          currency=payment.currency)
    db.commit()
    return payment


# --- Livraison --------------------------------------------------------------------
def _fulfil(db: Session, p: Payment) -> None:
    # Réservation atomique : deux vérifications simultanées (notification et page de retour) ne livrent qu'une fois.
    won = db.execute(update(Payment).where(Payment.id == p.id, Payment.fulfilled.is_(False))
                     .values(fulfilled=True).execution_options(synchronize_session=False)).rowcount
    if not won:
        p.fulfilled = True
        return
    if p.purpose == "credits":
        pack = next((x for x in settings_row(db).credit_packs or [] if x["id"] == p.ref_id), None)
        credits = int((pack or {}).get("credits") or 0)
        org = db.get(Organization, p.org_id)
        org.analysis_credits = (org.analysis_credits or 0) + credits
    elif p.purpose == "license":
        lr = db.get(LicenseRequest, int(p.ref_id))
        twin = db.scalar(select(Payment).where(Payment.purpose == "license", Payment.ref_id == p.ref_id,
                                               Payment.id != p.id, Payment.fulfilled.is_(True)))
        if twin:
            # Deux sessions réglées pour la même licence : on ne redistribue pas, l'équipe rembourse.
            p.failure_reason = f"Doublon de {twin.reference} : à rembourser"
        elif lr and lr.status == "approved":
            from app.services.dataportal import ensure_terms
            from app.services.passport import distribute

            distribute(db, lr)
            ensure_terms(db, lr)
    p.fulfilled = True
    db.add(AuditLog(org_id=p.org_id, user_id=None, action="payment_fulfilled", entity="payment", entity_id=p.id,
                    detail={"purpose": p.purpose, "ref": p.ref_id, "provider": p.provider}))


def apply(db: Session, p: Payment, v: Verification) -> str:
    """Applique un statut vérifié auprès de la passerelle ; ne livre qu'une fois et seulement si le montant est juste."""
    if p.status == "succeeded":
        return "already_applied"
    if v.status == "succeeded":
        if v.amount is None or not v.currency:
            # Sans montant ni devise confirmés par la passerelle, on ne livre pas : on revérifiera.
            p.failure_reason = "Montant non confirmé par la passerelle"
            return "unconfirmed"
        if (v.currency and p.currency and v.currency.upper() != p.currency.upper()) or \
                (v.amount is not None and p.amount is not None and v.amount < p.amount):
            p.status, p.failure_reason = "failed", f"Montant ou devise différents ({v.amount} {v.currency})"
            return "mismatch"
        p.status, p.paid_at = "succeeded", datetime.now(timezone.utc)
        if v.provider_ref and not p.provider_ref:
            p.provider_ref = v.provider_ref
        _fulfil(db, p)
        return "applied"
    if v.status in ("failed", "expired"):
        p.status, p.failure_reason = v.status, (v.reason or None)
        return v.status
    return "pending"


def refresh(db: Session, p: Payment) -> Payment:
    """Réconciliation : redemande le statut à la passerelle (retour du client, notification perdue)."""
    if p.status in ("pending", "failed", "cancelled") and p.provider and p.provider_ref:
        try:
            v = _call(PROVIDERS[p.provider].verify, p)
        except ProviderError:
            return p
        apply(db, p, v)
        db.commit()
    return p


def handle_webhook(db: Session, provider_key: str, headers: dict, body: bytes) -> dict:
    prov = PROVIDERS.get(provider_key)
    if not prov or not prov.configured():
        raise HTTPException(404, "Passerelle inconnue")
    try:
        ev: WebhookEvent = prov.parse_webhook({k.lower(): v for k, v in headers.items()}, body)
    except SignatureError as exc:
        raise HTTPException(400, str(exc)) from exc
    pay = None
    if ev.reference:
        pay = db.scalar(select(Payment).where(Payment.reference == ev.reference, Payment.provider == provider_key))
    if not pay and ev.provider_ref:
        pay = db.scalar(select(Payment).where(Payment.provider_ref == ev.provider_ref, Payment.provider == provider_key))
    rec = PaymentEvent(provider=provider_key, event_id=ev.event_id[:160], event_type=ev.event_type[:80],
                       payment_id=pay.id if pay else None, outcome="received")
    try:
        with db.begin_nested():
            db.add(rec)
    except IntegrityError:
        return {"received": True, "duplicate": True}
    if not pay:
        rec.outcome = "unknown_payment"
        db.commit()
        return {"received": True}
    try:
        v = _call(prov.verify, pay)  # jamais de livraison sur la seule foi de la notification
    except ProviderError as exc:
        db.delete(rec)  # la passerelle renverra la notification : elle devra être traitée à nouveau
        db.commit()
        raise HTTPException(502, str(exc)) from exc
    rec.outcome = apply(db, pay, v)
    db.commit()
    return {"received": True, "status": pay.status}


def sandbox_complete(db: Session, p: Payment, succeed: bool) -> Payment:
    if not PROVIDERS["sandbox"].configured() or p.provider != "sandbox":
        raise HTTPException(404, "Bac à sable indisponible")
    apply(db, p, Verification("succeeded" if succeed else "failed", p.amount, p.currency, p.provider_ref,
                               None if succeed else "Refusé dans le bac à sable"))
    db.add(PaymentEvent(provider="sandbox", event_id=f"sbx:{p.reference}:{p.status}:{secrets.token_hex(4)}",
                        event_type="sandbox.completed", payment_id=p.id, outcome=p.status))
    db.commit()
    return p


def license_paid(db: Session, lr: LicenseRequest) -> bool:
    return bool(db.scalar(select(Payment).where(Payment.purpose == "license", Payment.ref_id == str(lr.id),
                                                Payment.status == "succeeded")))


def license_invoice(db: Session, lr: LicenseRequest) -> Payment:
    existing = db.scalar(select(Payment).where(Payment.purpose == "license", Payment.ref_id == str(lr.id))
                         .order_by(Payment.id.desc()))
    if existing:
        return existing
    from app.models import Dataset

    ds = db.get(Dataset, lr.dataset_id)
    return new_payment(db, lr.buyer_org_id, None, "license", str(lr.id), f"Licence de données : {ds.name if ds else lr.dataset_id}",
                       lr.price_usd)


# --- Versements --------------------------------------------------------------------
def beneficiary_for(db: Session, org_id: int | None, phone: str | None, name: str | None) -> dict:
    acct = db.scalar(select(PayoutAccount).where(PayoutAccount.org_id == org_id)) if org_id else None
    if phone:  # collecteur payé directement sur son mobile
        return {"name": name or "Collecteur", "phone": phone, "method": "mobile_money", "currency": "XOF"}
    if not acct:
        return {}
    return {"name": acct.holder_name, "phone": acct.phone, "bank_code": acct.bank_code, "account_number": acct.account_number,
            "stripe_account": acct.stripe_account, "method": acct.method, "provider": acct.provider, "currency": acct.currency}


def execute_payout(db: Session, admin: User, kind: str, source_ids: list[int], provider_key: str,
                   beneficiary_org_id: int | None, beneficiary: dict, amount_usd: float) -> PayoutTransfer:
    s = get_settings()
    prov = PROVIDERS.get(provider_key)
    row = settings_row(db)
    if not prov or not prov.configured() or provider_key in (row.disabled_providers or []) or not prov.info.payouts:
        raise HTTPException(422, "Passerelle de versement indisponible")
    if amount_usd <= 0:
        raise HTTPException(422, "Rien à verser")
    if amount_usd > s.payout_max_usd:
        raise HTTPException(422, f"Montant supérieur au plafond par versement ({s.payout_max_usd:.0f} USD)")
    currency = "USD" if provider_key == "stripe" else (beneficiary.get("currency") or "XOF")
    if prov.currencies is not None and currency not in prov.currencies:
        raise HTTPException(422, f"{prov.info.label} ne verse pas en {currency}")
    t = PayoutTransfer(reference="po_" + secrets.token_hex(8), kind=kind, source_ids=source_ids,
                       beneficiary_org_id=beneficiary_org_id, beneficiary=beneficiary, amount_usd=round(amount_usd, 2),
                       currency=currency, amount=convert(amount_usd, currency, row.fx_rates or {}),
                       provider=provider_key, approved_by=admin.id)
    db.add(t)
    db.flush()
    try:
        with db.begin_nested():
            db.add_all([PayoutClaim(kind=kind, source_id=sid, transfer_id=t.id) for sid in source_ids])
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Ces sommes sont déjà engagées dans un autre virement")
    db.commit()  # le virement et son verrou existent avant tout appel à la passerelle
    try:
        r = _call(prov.payout, t)
        t.provider_ref, t.status, t.error = r.provider_ref, r.status, r.error
    except ProviderUncertain as exc:
        # L'argent est peut-être parti : on garde le verrou et on demande une vérification humaine.
        t.status = "processing"
        t.error = (f"Issue incertaine ({str(exc)[:200]}). Vérifiez dans le tableau de bord {prov.info.label} "
                   "avant de confirmer ou de déclarer l'échec.")
    except ProviderError as exc:
        t.status, t.error = "failed", str(exc)[:500]
    if t.status == "failed":
        release_claims(db, t)
    if t.status == "succeeded":
        settle_sources(db, t)
    audit(db, admin, "payout_execute", "payout_transfer", t.id, provider=provider_key, amount_usd=t.amount_usd, status=t.status)
    db.commit()
    return t


def release_claims(db: Session, t: PayoutTransfer) -> None:
    db.execute(delete(PayoutClaim).where(PayoutClaim.transfer_id == t.id))


def settle_sources(db: Session, t: PayoutTransfer) -> None:
    from app.models_features import Payout
    from app.models_interfaces import PartnerSale

    now = datetime.now(timezone.utc)
    t.completed_at = now
    model = Payout if t.kind == "contributor" else PartnerSale
    for sid in t.source_ids:
        obj = db.get(model, sid)
        if obj and obj.status == "pending":
            obj.status = "paid"
            if hasattr(obj, "paid_at"):
                obj.paid_at = now
