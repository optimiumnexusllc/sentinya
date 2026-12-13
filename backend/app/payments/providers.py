"""Adaptateurs des passerelles : Stripe, Wave, CinetPay, Paystack, Flutterwave, virement, bac à sable.

Règle commune : une notification n'est jamais crue sur parole. Sa signature est vérifiée, puis le statut est
redemandé à la passerelle (verify) et le montant comparé avant de livrer quoi que ce soit.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from urllib.parse import parse_qsl, quote

from app.core.config import get_settings
from app.payments.base import (Checkout, PayoutResult, ProviderError, ProviderInfo, ProviderUncertain, SignatureError, Verification,
                               WebhookEvent, body_event_id, hmac_hex, http, loads, major, minor,
                               parse_signature_header, same)


def _urls(reference: str) -> dict:
    s = get_settings()
    front = s.public_url.rstrip("/")
    api = (s.api_public_url or s.public_url).rstrip("/")
    return {"success": f"{front}/paiement/retour?ref={reference}", "cancel": f"{front}/paiement/retour?ref={reference}&annule=1",
            "webhook": f"{api}/api/payments/webhooks"}


def _check(resp, what: str) -> dict:
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400:
        msg = (data.get("error") or {}).get("message") if isinstance(data.get("error"), dict) else data.get("message")
        cls = ProviderUncertain if resp.status_code >= 500 else ProviderError
        raise cls(f"{what} : {'erreur' if resp.status_code >= 500 else 'refus'} de la passerelle ({resp.status_code})"
                  f"{' : ' + str(msg) if msg else ''}")
    return data


class Provider:
    info: ProviderInfo
    currencies: set[str] | None = None  # None : toutes

    @property
    def key(self) -> str:
        return self.info.key

    def configured(self) -> bool:
        raise NotImplementedError

    def create_checkout(self, payment, customer: dict) -> Checkout:
        raise NotImplementedError

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        raise NotImplementedError

    def verify(self, payment) -> Verification:
        raise NotImplementedError

    def payout(self, transfer) -> PayoutResult:
        raise ProviderError("Cette passerelle ne gère pas les versements")


# --- Stripe : cartes et moyens internationaux -------------------------------------------
class Stripe(Provider):
    info = ProviderInfo("stripe", "Carte bancaire et moyens internationaux (Stripe)", ["card", "wallet", "bank"], payouts=True,
                        notes=["Clé restreinte rk_ recommandée", "Versements vers des comptes Stripe connectés"])
    base = "https://api.stripe.com"

    def configured(self) -> bool:
        s = get_settings()
        return bool(s.stripe_secret_key and s.stripe_webhook_secret)

    def _headers(self, idem: str | None = None) -> dict:
        s = get_settings()
        h = {"Authorization": f"Bearer {s.stripe_secret_key}"}
        if s.stripe_api_version:
            h["Stripe-Version"] = s.stripe_api_version
        if idem:
            h["Idempotency-Key"] = idem
        return h

    def create_checkout(self, payment, customer: dict) -> Checkout:
        u = _urls(payment.reference)
        form = {
            "mode": "payment",
            "line_items[0][quantity]": "1",
            "line_items[0][price_data][currency]": payment.currency.lower(),
            "line_items[0][price_data][unit_amount]": str(payment.amount),
            "line_items[0][price_data][product_data][name]": payment.description[:120],
            "success_url": u["success"], "cancel_url": u["cancel"],
            "client_reference_id": payment.reference,
            "metadata[payment_reference]": payment.reference,
            "payment_intent_data[metadata][payment_reference]": payment.reference,
        }
        if customer.get("email"):
            form["customer_email"] = customer["email"]
        if (get_settings().stripe_api_version or "")[:10] >= "2026-03-25":
            form["integration_identifier"] = "sentinya_checkout_qvzkhmtr"  # suivi du parcours dans le tableau de bord
        with http() as c:
            data = _check(c.post(f"{self.base}/v1/checkout/sessions", data=form,
                                 headers=self._headers(f"{payment.reference}-checkout")), "Stripe")
        return Checkout(provider_ref=data["id"], url=data["url"])

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        secret = get_settings().stripe_webhook_secret
        ts, sigs = parse_signature_header(headers.get("stripe-signature", ""))
        expected = hmac_hex(secret, f"{ts}.".encode() + body)
        if not any(same(expected, s) for s in sigs):
            raise SignatureError("Signature Stripe invalide")
        ev = loads(body)
        obj = (ev.get("data") or {}).get("object") or {}
        ref = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("payment_reference")
        return WebhookEvent(event_id=str(ev.get("id")), event_type=str(ev.get("type")), reference=ref,
                            provider_ref=obj.get("id") if str(obj.get("object")) == "checkout.session" else None)

    def verify(self, payment) -> Verification:
        with http() as c:
            data = _check(c.get(f"{self.base}/v1/checkout/sessions/{quote(payment.provider_ref, safe='')}",
                                params={"expand[]": "payment_intent"}, headers=self._headers()), "Stripe")
        pi = data.get("payment_intent") if isinstance(data.get("payment_intent"), dict) else {}
        if data.get("payment_status") in ("paid", "no_payment_required"):
            status = "succeeded"
        elif data.get("status") == "expired":
            status = "expired"
        elif data.get("status") == "complete" and pi.get("status") in ("requires_payment_method", "canceled"):
            # Moyen de paiement différé (prélèvement, virement) refusé après la fermeture de la page.
            status = "failed"
        else:
            status = "pending"
        return Verification(status, data.get("amount_total"), (data.get("currency") or "").upper(), data.get("id"))

    def payout(self, transfer) -> PayoutResult:
        acct = transfer.beneficiary.get("stripe_account")
        if not acct:
            raise ProviderError("Compte Stripe connecté du bénéficiaire manquant")
        form = {"amount": str(transfer.amount), "currency": transfer.currency.lower(), "destination": acct,
                "transfer_group": transfer.reference, "metadata[payout_reference]": transfer.reference}
        with http() as c:
            # Accounts v2 : le compte doit pouvoir recevoir des transferts avant tout envoi.
            acc = _check(c.get(f"{self.base}/v2/core/accounts/{quote(acct, safe='')}",
                               params={"include[0]": "configuration.recipient"}, headers=self._headers()), "Stripe")
            cap = ((((acc.get("configuration") or {}).get("recipient") or {}).get("capabilities") or {})
                   .get("stripe_balance") or {}).get("stripe_transfers") or {}
            if cap.get("status") != "active":
                raise ProviderError(f"Le compte Stripe {acct} ne peut pas encore recevoir de transferts "
                                    f"(capacité stripe_transfers : {cap.get('status') or 'absente'}). "
                                    "Le bénéficiaire doit terminer son inscription Stripe.")
            data = _check(c.post(f"{self.base}/v1/transfers", data=form, headers=self._headers(transfer.reference)), "Stripe")
        return PayoutResult(data.get("id"), "succeeded")


# --- Wave : mobile money (Sénégal, Côte d'Ivoire…) -------------------------------------
class Wave(Provider):
    info = ProviderInfo("wave", "Wave (mobile money)", ["mobile_money"], payouts=True,
                        notes=["Franc CFA (XOF) uniquement", "Versements vers un numéro Wave"])
    currencies = {"XOF"}
    base = "https://api.wave.com"

    def configured(self) -> bool:
        s = get_settings()
        return bool(s.wave_api_key and s.wave_webhook_secret)

    def _post(self, path: str, payload: dict, idem: str) -> dict:
        s = get_settings()
        body = json.dumps(payload, separators=(",", ":"))
        h = {"Authorization": f"Bearer {s.wave_api_key}", "Content-Type": "application/json", "idempotency-key": idem}
        if s.wave_signing_secret:  # signature des requêtes, si elle est activée sur la clé
            ts = str(int(time.time()))
            h["Wave-Signature"] = f"t={ts},v1={hmac_hex(s.wave_signing_secret, (ts + body).encode())}"
        with http() as c:
            return _check(c.post(f"{self.base}{path}", content=body, headers=h), "Wave")

    def create_checkout(self, payment, customer: dict) -> Checkout:
        u = _urls(payment.reference)
        data = self._post("/v1/checkout/sessions", {
            "amount": str(int(major(payment.amount, payment.currency))), "currency": payment.currency,
            "success_url": u["success"], "error_url": u["cancel"], "client_reference": payment.reference},
            f"{payment.reference}-checkout")
        return Checkout(provider_ref=data["id"], url=data["wave_launch_url"])

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        ts, sigs = parse_signature_header(headers.get("wave-signature", ""))
        expected = hmac_hex(get_settings().wave_webhook_secret, str(ts).encode() + body)
        if not any(same(expected, s) for s in sigs):
            raise SignatureError("Signature Wave invalide")
        ev = loads(body)
        d = ev.get("data") or {}
        return WebhookEvent(event_id=str(ev.get("id")), event_type=str(ev.get("type")),
                            reference=d.get("client_reference"), provider_ref=d.get("id"))

    def verify(self, payment) -> Verification:
        s = get_settings()
        with http() as c:
            data = _check(c.get(f"{self.base}/v1/checkout/sessions/{quote(payment.provider_ref, safe='')}",
                                headers={"Authorization": f"Bearer {s.wave_api_key}"}), "Wave")
        if data.get("payment_status") == "succeeded":
            status = "succeeded"
        elif data.get("checkout_status") == "expired":
            status = "expired"
        elif data.get("payment_status") in ("cancelled", "failed"):
            status = "failed"
        else:
            status = "pending"
        cur = (data.get("currency") or "").upper()
        amt = minor(float(data["amount"]), cur) if data.get("amount") and cur else None
        return Verification(status, amt, cur, data.get("id"), data.get("last_payment_error", {}).get("message")
                            if isinstance(data.get("last_payment_error"), dict) else None)

    def payout(self, transfer) -> PayoutResult:
        phone = transfer.beneficiary.get("phone")
        if not phone or not re.fullmatch(r"\+\d{8,15}", phone):
            raise ProviderError("Numéro mobile du bénéficiaire manquant ou invalide (format +225…)")
        data = self._post("/v1/payout", {
            "currency": transfer.currency, "receive_amount": str(int(major(transfer.amount, transfer.currency))),
            "mobile": phone, "name": transfer.beneficiary.get("name", "")[:255],
            "client_reference": transfer.reference, "payment_reason": "Sentinya"}, transfer.reference)
        status = {"succeeded": "succeeded", "failed": "failed"}.get(data.get("status"), "processing")
        err = (data.get("payout_error") or {}).get("error_message") if isinstance(data.get("payout_error"), dict) else None
        return PayoutResult(data.get("id"), status, err)


# --- CinetPay : mobile money et cartes en zone franc CFA --------------------------------
class CinetPay(Provider):
    info = ProviderInfo("cinetpay", "Mobile money et cartes (CinetPay)", ["mobile_money", "card", "wallet"],
                        notes=["XOF, XAF, CDF, GNF, USD", "Montants multiples de 5 hors USD"])
    currencies = {"XOF", "XAF", "CDF", "GNF", "USD"}
    base = "https://api-checkout.cinetpay.com"
    FIELDS = ["cpm_site_id", "cpm_trans_id", "cpm_trans_date", "cpm_amount", "cpm_currency", "signature",
              "payment_method", "cel_phone_num", "cpm_phone_prefixe", "cpm_language", "cpm_version",
              "cpm_payment_config", "cpm_page_action", "cpm_custom", "cpm_designation", "cpm_error_message"]

    def configured(self) -> bool:
        s = get_settings()
        return bool(s.cinetpay_api_key and s.cinetpay_site_id and s.cinetpay_secret_key)

    def create_checkout(self, payment, customer: dict) -> Checkout:
        s = get_settings()
        u = _urls(payment.reference)
        amount = major(payment.amount, payment.currency)
        payload = {
            "apikey": s.cinetpay_api_key, "site_id": s.cinetpay_site_id, "transaction_id": payment.reference,
            "amount": int(amount) if payment.currency != "USD" else amount, "currency": payment.currency,
            "description": re.sub(r"[#/$_&]", " ", payment.description)[:100],
            "notify_url": f"{u['webhook']}/cinetpay", "return_url": u["success"], "channels": "ALL", "lang": "FR",
            "metadata": payment.reference,
        }
        with http() as c:
            data = _check(c.post(f"{self.base}/v2/payment", json=payload), "CinetPay")
        if str(data.get("code")) != "201":
            raise ProviderError(f"CinetPay : {data.get('message') or data.get('description') or 'refus'}")
        return Checkout(provider_ref=payment.reference, url=data["data"]["payment_url"])

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        form = dict(parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True))
        if not form and body.strip().startswith(b"{"):
            form = {k: "" if v is None else str(v) for k, v in loads(body).items()}
        data = "".join(form.get(f, "") for f in self.FIELDS)
        expected = hmac_hex(get_settings().cinetpay_secret_key, data.encode())
        if not same(expected, headers.get("x-token")):
            raise SignatureError("Jeton x-token CinetPay invalide")
        if form.get("cpm_site_id") != get_settings().cinetpay_site_id:
            raise SignatureError("Site CinetPay inattendu")
        return WebhookEvent(event_id=body_event_id(body), event_type="payment.notification",
                            reference=form.get("cpm_trans_id"), provider_ref=form.get("cpm_trans_id"))

    def verify(self, payment) -> Verification:
        s = get_settings()
        with http() as c:
            data = _check(c.post(f"{self.base}/v2/payment/check", json={
                "apikey": s.cinetpay_api_key, "site_id": s.cinetpay_site_id, "transaction_id": payment.reference}),
                "CinetPay")
        d = data.get("data") or {}
        status = {"ACCEPTED": "succeeded", "REFUSED": "failed"}.get(str(d.get("status")), "pending")
        cur = (d.get("currency") or "").upper()
        amt = minor(float(d["amount"]), cur) if d.get("amount") and cur else None
        return Verification(status, amt, cur, payment.reference, data.get("message"))


# --- Paystack : Nigeria, Ghana, Kenya, Afrique du Sud… ---------------------------------
class Paystack(Provider):
    info = ProviderInfo("paystack", "Cartes et mobile money (Paystack)", ["card", "mobile_money", "bank"],
                        notes=["Nouvel en-tête Paystack-Signature pris en charge, ancien en-tête accepté"])
    base = "https://api.paystack.co"

    @property
    def currencies(self) -> set[str]:  # type: ignore[override]
        return {c.strip().upper() for c in get_settings().paystack_currencies.split(",") if c.strip()}

    def configured(self) -> bool:
        return bool(get_settings().paystack_secret_key)

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {get_settings().paystack_secret_key}"}

    def create_checkout(self, payment, customer: dict) -> Checkout:
        if not customer.get("email"):
            raise ProviderError("Paystack demande l'e-mail du payeur")
        payload = {"email": customer["email"], "amount": payment.amount, "currency": payment.currency,
                   "reference": payment.reference, "callback_url": _urls(payment.reference)["success"],
                   "metadata": {"payment_reference": payment.reference}}
        with http() as c:
            data = _check(c.post(f"{self.base}/transaction/initialize", json=payload, headers=self._h()), "Paystack")
        return Checkout(provider_ref=payment.reference, url=data["data"]["authorization_url"])

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        s = get_settings()
        if headers.get("paystack-signature") and s.paystack_webhook_secret:
            ts, entries = parse_signature_header(headers["paystack-signature"])
            expected = hmac_hex(s.paystack_webhook_secret, f"{ts}.".encode() + body, hashlib.sha512)
            if not any(same(expected, e.split(":", 1)[-1]) for e in entries):
                raise SignatureError("Signature Paystack invalide")
        elif headers.get("x-paystack-signature"):
            if not same(hmac_hex(s.paystack_secret_key, body, hashlib.sha512), headers["x-paystack-signature"]):
                raise SignatureError("Signature Paystack invalide")
        else:
            raise SignatureError("Signature Paystack absente")
        ev = loads(body)
        d = ev.get("data") or {}
        return WebhookEvent(event_id=f"{ev.get('event')}:{d.get('id') or d.get('reference')}",
                            event_type=str(ev.get("event")), reference=d.get("reference"), provider_ref=d.get("reference"))

    def verify(self, payment) -> Verification:
        with http() as c:
            data = _check(c.get(f"{self.base}/transaction/verify/{quote(payment.reference, safe='')}",
                                headers=self._h()), "Paystack")
        d = data.get("data") or {}
        status = {"success": "succeeded", "failed": "failed", "abandoned": "failed", "reversed": "failed"}.get(
            d.get("status"), "pending")
        return Verification(status, d.get("amount"), (d.get("currency") or "").upper(), d.get("reference"),
                            d.get("gateway_response"))


# --- Flutterwave : panafricain ------------------------------------------------------
class Flutterwave(Provider):
    info = ProviderInfo("flutterwave", "Cartes, mobile money et virements (Flutterwave)", ["card", "mobile_money", "bank"],
                        payouts=True, notes=["Versements vers comptes bancaires et portefeuilles mobiles"])
    base = "https://api.flutterwave.com"

    @property
    def currencies(self) -> set[str]:  # type: ignore[override]
        return {c.strip().upper() for c in get_settings().flutterwave_currencies.split(",") if c.strip()}

    def configured(self) -> bool:
        s = get_settings()
        return bool(s.flutterwave_secret_key and s.flutterwave_webhook_hash)

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {get_settings().flutterwave_secret_key}"}

    def create_checkout(self, payment, customer: dict) -> Checkout:
        payload = {"tx_ref": payment.reference, "amount": major(payment.amount, payment.currency),
                   "currency": payment.currency, "redirect_url": _urls(payment.reference)["success"],
                   "customer": {"email": customer.get("email") or "client@sentinya.invalid",
                                "name": customer.get("name") or ""},
                   "customizations": {"title": "Sentinya", "description": payment.description[:100]},
                   "meta": {"payment_reference": payment.reference}}
        with http() as c:
            data = _check(c.post(f"{self.base}/v3/payments", json=payload, headers=self._h()), "Flutterwave")
        return Checkout(provider_ref=payment.reference, url=data["data"]["link"])

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        if not same(get_settings().flutterwave_webhook_hash, headers.get("verif-hash")):
            raise SignatureError("En-tête verif-hash Flutterwave invalide")
        ev = loads(body)
        d = ev.get("data") or {}
        return WebhookEvent(event_id=f"{ev.get('event') or ev.get('event.type')}:{d.get('id')}",
                            event_type=str(ev.get("event") or ev.get("event.type")),
                            reference=d.get("tx_ref") or d.get("reference"), provider_ref=d.get("tx_ref"))

    def verify(self, payment) -> Verification:
        with http() as c:
            data = _check(c.get(f"{self.base}/v3/transactions/verify_by_reference", params={"tx_ref": payment.reference},
                                headers=self._h()), "Flutterwave")
        d = data.get("data") or {}
        status = {"successful": "succeeded", "failed": "failed", "cancelled": "failed"}.get(d.get("status"), "pending")
        cur = (d.get("currency") or "").upper()
        amt = minor(float(d["amount"]), cur) if d.get("amount") is not None and cur else None
        if d.get("tx_ref") and d["tx_ref"] != payment.reference:
            return Verification("failed", amt, cur, reason="Référence différente")
        return Verification(status, amt, cur, str(d.get("id") or payment.reference), d.get("processor_response"))

    def payout(self, transfer) -> PayoutResult:
        b = transfer.beneficiary
        if not (b.get("bank_code") and b.get("account_number")):
            raise ProviderError("Code banque ou opérateur et numéro de compte du bénéficiaire requis")
        payload = {"account_bank": b["bank_code"], "account_number": b["account_number"],
                   "amount": major(transfer.amount, transfer.currency), "currency": transfer.currency,
                   "narration": "Sentinya", "reference": transfer.reference, "beneficiary_name": b.get("name", "")}
        with http() as c:
            data = _check(c.post(f"{self.base}/v3/transfers", json=payload, headers=self._h()), "Flutterwave")
        d = data.get("data") or {}
        status = {"SUCCESSFUL": "succeeded", "FAILED": "failed"}.get(str(d.get("status")).upper(), "processing")
        return PayoutResult(str(d.get("id")) if d.get("id") else None, status, d.get("complete_message"))


# --- Virement bancaire : confirmé à la main par l'équipe --------------------------------
class BankTransfer(Provider):
    info = ProviderInfo("manual", "Virement bancaire", ["bank"], payouts=True,
                        notes=["Confirmé dans la console à réception des fonds"])

    def configured(self) -> bool:
        return bool(get_settings().bank_transfer_instructions)

    def create_checkout(self, payment, customer: dict) -> Checkout:
        return Checkout(provider_ref=payment.reference, url=f"{_urls(payment.reference)['success']}&virement=1")

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        raise SignatureError("Pas de notification automatique pour les virements")

    def verify(self, payment) -> Verification:
        return Verification("pending", reason="En attente de réception du virement")

    def payout(self, transfer) -> PayoutResult:
        return PayoutResult(None, "processing", "À exécuter depuis la banque puis à confirmer dans la console")


# --- Bac à sable : démonstration et tests, aucun argent réel ---------------------------
class Sandbox(Provider):
    info = ProviderInfo("sandbox", "Bac à sable (démonstration, aucun débit)", ["card", "mobile_money"], payouts=True,
                        notes=["À désactiver en production"])

    def configured(self) -> bool:
        return get_settings().payments_sandbox

    def create_checkout(self, payment, customer: dict) -> Checkout:
        front = get_settings().public_url.rstrip("/")
        return Checkout(provider_ref=f"sbx_{payment.reference}", url=f"{front}/paiement/bac-a-sable/{payment.reference}")

    def parse_webhook(self, headers: dict, body: bytes) -> WebhookEvent:
        raise SignatureError("Le bac à sable ne reçoit pas de notification externe")

    def verify(self, payment) -> Verification:
        return Verification("pending")

    def payout(self, transfer) -> PayoutResult:
        return PayoutResult(f"sbx_{transfer.reference}", "succeeded")


PROVIDERS: dict[str, Provider] = {p.key: p for p in (Stripe(), Wave(), CinetPay(), Paystack(), Flutterwave(),
                                                       BankTransfer(), Sandbox())}
