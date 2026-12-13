"""Paiements : routage, cinq passerelles réelles (API simulées), signatures, idempotence, montants, versements."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import httpx
import pytest

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models_features import Payout
from app.models_interfaces import PartnerSale
from app.payments import base
from tests.conftest import auth_headers, register

KEYS = {
    "stripe_secret_key": "rk_test_123", "stripe_webhook_secret": "whsec_stripe",
    "wave_api_key": "wave_ci_prod_test", "wave_webhook_secret": "wave_ci_WHS_test",
    "cinetpay_api_key": "cp_api", "cinetpay_site_id": "105889", "cinetpay_secret_key": "cp_secret",
    "paystack_secret_key": "sk_test_paystack", "paystack_webhook_secret": "whsec_paystack",
    "flutterwave_secret_key": "FLWSECK_TEST-x", "flutterwave_webhook_hash": "flw-hash-123",
    "bank_transfer_instructions": "IBAN CI00 0000 0000 · OPTIMIUM NEXUS LLC",
}


class FakeGateways:
    """Réponses des API des passerelles ; enregistre chaque requête reçue."""

    def __init__(self):
        self.calls, self.paid_amount = [], {}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        u, m = req.url, req.method
        if u.host == "api.stripe.com" and m == "POST" and u.path == "/v1/checkout/sessions":
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            self.stripe_amount = int(form["line_items%5B0%5D%5Bprice_data%5D%5Bunit_amount%5D"])
            return httpx.Response(200, json={"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"})
        if u.host == "api.stripe.com" and m == "GET" and u.path == "/v1/checkout/sessions/cs_test_1":
            return httpx.Response(200, json={"id": "cs_test_1", "payment_status": "paid", "status": "complete",
                                             "amount_total": self.paid_amount.get("stripe", self.stripe_amount), "currency": "usd"})
        if u.host == "api.stripe.com" and u.path == "/v1/transfers":
            return httpx.Response(200, json={"id": "tr_1", "object": "transfer"})
        if u.host == "api.wave.com" and u.path == "/v1/checkout/sessions":
            body = json.loads(req.content)
            assert req.headers.get("idempotency-key")
            self.wave_ref, self.wave_amount = body["client_reference"], body["amount"]
            return httpx.Response(200, json={"id": "cos-1", "wave_launch_url": "https://pay.wave.com/c/cos-1"})
        if u.host == "api.wave.com" and u.path == "/v1/checkout/sessions/cos-1":
            return httpx.Response(200, json={"id": "cos-1", "payment_status": "succeeded", "checkout_status": "complete",
                                             "amount": self.wave_amount, "currency": "XOF"})
        if u.host == "api.wave.com" and u.path == "/v1/payout":
            body = json.loads(req.content)
            assert req.headers.get("idempotency-key") and body["mobile"].startswith("+")
            return httpx.Response(200, json={"id": "pt-1", "status": "succeeded", **body})
        if u.host == "api-checkout.cinetpay.com" and u.path == "/v2/payment":
            body = json.loads(req.content)
            assert body["amount"] % 5 == 0 and "_" not in body["description"]
            self.cp = body
            return httpx.Response(200, json={"code": "201", "message": "CREATED",
                                             "data": {"payment_token": "tok", "payment_url": "https://checkout.cinetpay.com/payment/tok"}})
        if u.host == "api-checkout.cinetpay.com" and u.path == "/v2/payment/check":
            return httpx.Response(200, json={"code": "00", "data": {"status": "ACCEPTED", "amount": str(self.cp["amount"]),
                                                                    "currency": "XOF"}})
        if u.host == "api.paystack.co" and u.path == "/transaction/initialize":
            self.ps = json.loads(req.content)
            return httpx.Response(200, json={"status": True, "data": {"authorization_url": "https://checkout.paystack.com/x",
                                                                      "reference": self.ps["reference"]}})
        if u.host == "api.paystack.co" and u.path.startswith("/transaction/verify/"):
            return httpx.Response(200, json={"data": {"status": "success", "amount": self.ps["amount"],
                                                      "currency": self.ps["currency"], "reference": self.ps["reference"]}})
        if u.host == "api.flutterwave.com" and u.path == "/v3/payments":
            self.fw = json.loads(req.content)
            return httpx.Response(200, json={"status": "success", "data": {"link": "https://checkout.flutterwave.com/x"}})
        if u.host == "api.flutterwave.com" and u.path == "/v3/transactions/verify_by_reference":
            return httpx.Response(200, json={"data": {"id": 77, "status": "successful", "amount": self.fw["amount"],
                                                      "currency": self.fw["currency"], "tx_ref": self.fw["tx_ref"]}})
        if u.host == "api.flutterwave.com" and u.path == "/v3/transfers":
            return httpx.Response(200, json={"data": {"id": 9001, "status": "NEW"}})
        return httpx.Response(404, json={"message": "inattendu"})


@pytest.fixture()
def gateways(monkeypatch):
    s = get_settings()
    for k, v in KEYS.items():
        monkeypatch.setattr(s, k, v)
    fake = FakeGateways()
    base.set_transport(httpx.MockTransport(fake))
    yield fake
    base.set_transport(None)


def _org(client, email, country, name):
    return register(client, email, org=name, country=country)


def _credits(client, h):
    return client.get("/api/billing", headers=h).json()["credits"]


def _buy(client, h, provider, pack="decouverte"):
    r = client.post("/api/billing/credits", headers=h, json={"pack_id": pack, "provider": provider})
    assert r.status_code == 201, r.text
    return r.json()


def _stripe_sig(body: bytes, secret="whsec_stripe", ts=None):
    ts = ts or int(time.time())
    return f"t={ts},v1={hmac.new(secret.encode(), f'{ts}.'.encode() + body, hashlib.sha256).hexdigest()}"


def test_routing_by_country(client, gateways):
    ci = client.get("/api/billing", headers=_org(client, "route-ci@example.com", "CI", "Coop CI")).json()
    opts = [o["provider"] for o in ci["packs"][0]["options"]]
    assert opts[:3] == ["wave", "cinetpay", "flutterwave"] and "paystack" not in opts
    wave = ci["packs"][0]["options"][0]
    assert wave["currency"] == "XOF" and wave["amount"] == 29400 and wave["display"] == "29 400 XOF"
    ng = client.get("/api/billing", headers=_org(client, "route-ng@example.com", "NG", "Farm NG")).json()
    assert ng["packs"][0]["options"][0]["provider"] == "paystack" and ng["packs"][0]["options"][0]["currency"] == "NGN"
    fr = client.get("/api/billing", headers=_org(client, "route-fr@example.com", "FR", "Labo FR")).json()
    assert fr["packs"][0]["options"][0] == {**fr["packs"][0]["options"][0], "provider": "stripe", "currency": "USD", "amount": 4900}

    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    client.put("/api/admin/payments/settings", headers=root, json={"disabled_providers": ["wave"]})
    ci2 = client.get("/api/billing", headers=_org(client, "route-ci2@example.com", "CI", "Coop CI 2")).json()
    assert ci2["packs"][0]["options"][0]["provider"] == "cinetpay"
    client.put("/api/admin/payments/settings", headers=root, json={"disabled_providers": []})
    intrus = _org(client, "x-pay@example.com", "CI", "Intrus")
    assert client.put("/api/admin/payments/settings", headers=intrus, json={"disabled_providers": []}).status_code == 403


def test_stripe_checkout_webhook_idempotency_and_tampering(client, gateways):
    h = _org(client, "stripe-pay@example.com", "FR", "Labo Stripe")
    before = _credits(client, h)
    pay = _buy(client, h, "stripe")
    assert pay["checkout_url"].startswith("https://checkout.stripe.com/") and pay["status"] == "pending"
    post = gateways.calls[-1]
    assert post.headers["Authorization"] == "Bearer rk_test_123" and post.headers["Idempotency-Key"].startswith(pay["reference"])
    assert b"payment_method_types" not in post.content  # moyens dynamiques, conformément aux recommandations Stripe

    event = json.dumps({"id": "evt_1", "type": "checkout.session.completed", "data": {"object": {
        "object": "checkout.session", "id": "cs_test_1", "client_reference_id": pay["reference"], "payment_status": "paid"}}}).encode()
    assert client.post("/api/payments/webhooks/stripe", content=event, headers={"Stripe-Signature": _stripe_sig(event, "faux")}).status_code == 400
    assert client.post("/api/payments/webhooks/stripe", content=event,
                       headers={"Stripe-Signature": _stripe_sig(event, ts=int(time.time()) - 3600)}).status_code == 400
    r = client.post("/api/payments/webhooks/stripe", content=event, headers={"Stripe-Signature": _stripe_sig(event)})
    assert r.json()["status"] == "succeeded"
    assert _credits(client, h) == before + 20
    again = client.post("/api/payments/webhooks/stripe", content=event, headers={"Stripe-Signature": _stripe_sig(event)}).json()
    assert again["duplicate"] and _credits(client, h) == before + 20

    # La passerelle confirme un montant inférieur : rien n'est livré.
    pay2 = _buy(client, h, "stripe")
    gateways.paid_amount["stripe"] = 100
    ev2 = json.dumps({"id": "evt_2", "type": "checkout.session.completed", "data": {"object": {
        "object": "checkout.session", "id": "cs_test_1", "client_reference_id": pay2["reference"]}}}).encode()
    client.post("/api/payments/webhooks/stripe", content=ev2, headers={"Stripe-Signature": _stripe_sig(ev2)})
    got = client.get(f"/api/payments/{pay2['reference']}", headers=h).json()
    assert got["status"] == "failed" and "différents" in got["failure_reason"] and _credits(client, h) == before + 20


def test_wave_and_cinetpay_mobile_money(client, gateways):
    h = _org(client, "wave-pay@example.com", "CI", "Coop Wave")
    before = _credits(client, h)
    pay = _buy(client, h, "wave")
    assert pay["currency"] == "XOF" and gateways.wave_amount == "29400"
    body = json.dumps({"id": "AE_1", "type": "checkout.session.completed", "data": {
        "id": "cos-1", "client_reference": pay["reference"], "payment_status": "succeeded"}}).encode()
    ts = int(time.time())
    good = f"t={ts},v1=deadbeef,v1={hmac.new(b'wave_ci_WHS_test', str(ts).encode() + body, hashlib.sha256).hexdigest()}"
    assert client.post("/api/payments/webhooks/wave", content=body, headers={"Wave-Signature": f"t={ts},v1=00"}).status_code == 400
    assert client.post("/api/payments/webhooks/wave", content=body, headers={"Wave-Signature": good}).json()["status"] == "succeeded"
    assert _credits(client, h) == before + 20

    pay = _buy(client, h, "cinetpay")
    fields = {"cpm_site_id": "105889", "cpm_trans_id": pay["reference"], "cpm_trans_date": "2026-12-13 08:00:00",
              "cpm_amount": "29400", "cpm_currency": "XOF", "signature": "x", "payment_method": "OM",
              "cel_phone_num": "0700000001", "cpm_phone_prefixe": "225", "cpm_language": "fr", "cpm_version": "V4",
              "cpm_payment_config": "SINGLE", "cpm_page_action": "PAYMENT", "cpm_custom": "", "cpm_designation": "x",
              "cpm_error_message": "SUCCES"}
    form = urlencode(fields).encode()
    token = hmac.new(b"cp_secret", "".join(fields.values()).encode(), hashlib.sha256).hexdigest()
    assert client.get("/api/payments/webhooks/cinetpay").status_code == 200  # ping de disponibilité
    assert client.post("/api/payments/webhooks/cinetpay", content=form,
                       headers={"x-token": "faux", "Content-Type": "application/x-www-form-urlencoded"}).status_code == 400
    r = client.post("/api/payments/webhooks/cinetpay", content=form,
                    headers={"x-token": token, "Content-Type": "application/x-www-form-urlencoded"})
    assert r.json()["status"] == "succeeded" and _credits(client, h) == before + 40


def test_paystack_both_signatures_and_flutterwave(client, gateways):
    h = _org(client, "ps-pay@example.com", "NG", "Farm Paystack")
    before = _credits(client, h)
    pay = _buy(client, h, "paystack")
    assert gateways.ps["currency"] == "NGN" and gateways.ps["email"] == "ps-pay@example.com"
    body = json.dumps({"event": "charge.success", "data": {"id": 1, "reference": pay["reference"]}}).encode()
    ts = int(time.time())
    sig = hmac.new(b"whsec_paystack", f"{ts}.".encode() + body, hashlib.sha512).hexdigest()
    r = client.post("/api/payments/webhooks/paystack", content=body, headers={"Paystack-Signature": f"t={ts},v1=whk_1:{sig}"})
    assert r.json()["status"] == "succeeded"
    pay2 = _buy(client, h, "paystack")
    body2 = json.dumps({"event": "charge.success", "data": {"id": 2, "reference": pay2["reference"]}}).encode()
    legacy = hmac.new(b"sk_test_paystack", body2, hashlib.sha512).hexdigest()
    assert client.post("/api/payments/webhooks/paystack", content=body2, headers={"x-paystack-signature": "0" * 128}).status_code == 400
    assert client.post("/api/payments/webhooks/paystack", content=body2, headers={"x-paystack-signature": legacy}).json()["status"] == "succeeded"
    assert _credits(client, h) == before + 40

    pay3 = _buy(client, h, "flutterwave")
    body3 = json.dumps({"event": "charge.completed", "data": {"id": 77, "tx_ref": pay3["reference"], "status": "successful"}}).encode()
    assert client.post("/api/payments/webhooks/flutterwave", content=body3, headers={"verif-hash": "autre"}).status_code == 400
    assert client.post("/api/payments/webhooks/flutterwave", content=body3, headers={"verif-hash": "flw-hash-123"}).json()["status"] == "succeeded"
    assert _credits(client, h) == before + 60


def test_bank_transfer_manual_confirmation(client, gateways):
    h = _org(client, "bank-pay@example.com", "FR", "Labo Virement")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    pay = _buy(client, h, "manual")
    assert "virement=1" in pay["checkout_url"] and client.get("/api/billing", headers=h).json()["bank_instructions"].startswith("IBAN")
    assert client.post(f"/api/admin/payments/{pay['reference']}/mark-paid", headers=h, json={"note": "reçu"}).status_code == 403
    ok = client.post(f"/api/admin/payments/{pay['reference']}/mark-paid", headers=root, json={"note": "Virement reçu le 13/12"}).json()
    assert ok["status"] == "succeeded"


def test_payouts_contributor_and_partner(client, gateways, monkeypatch):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    h = _org(client, "payee@example.com", "CI", "Coop Contributrice")
    org_id = client.get("/api/auth/me", headers=h).json()["org_id"]
    with SessionLocal() as db:
        po = Payout(license_request_id=1, dataset_id=1, beneficiary_org_id=org_id, collector="+2250700000009",
                    n_samples=2, amount_usd=120.0, method="mobile_money")
        db.add(po)
        sale_ids = []
        for i in range(2):
            s = PartnerSale(partner_org_id=org_id, client_org_id=None, kind="analysis", ref=f"t:{i}", amount_usd=35, commission_usd=5.25)
            db.add(s)
            db.flush()
            sale_ids.append(s.id)
        db.commit()
        po_id = po.id
    assert client.post("/api/admin/payouts", headers=root, json={"kind": "contributor", "payout_id": po_id, "provider": "wave"}).status_code == 422
    assert client.post("/api/admin/payouts", headers=h, json={"kind": "contributor", "payout_id": po_id, "provider": "wave",
                                                              "confirm": True}).status_code == 403
    r = client.post("/api/admin/payouts", headers=root, json={"kind": "contributor", "payout_id": po_id, "provider": "wave", "confirm": True}).json()
    assert r["status"] == "succeeded" and r["amount_display"] == "72 000 XOF"
    with SessionLocal() as db:
        assert db.get(Payout, po_id).status == "paid"
    assert client.post("/api/admin/payouts", headers=root, json={"kind": "contributor", "payout_id": po_id, "provider": "wave",
                                                                 "confirm": True}).status_code == 409

    monkeypatch.setattr(get_settings(), "payout_max_usd", 5.0)
    from app.models_interfaces import PartnerProfile
    with SessionLocal() as db:
        db.add(PartnerProfile(org_id=org_id, partner_type="distributor", referral_code="PAYEE-0001", brand_name="Payee", status="active"))
        db.commit()
    assert client.post("/api/admin/payouts", headers=root, json={"kind": "partner", "partner_org_id": org_id, "provider": "flutterwave",
                                                                 "confirm": True}).status_code == 422  # pas de compte
    assert client.put("/api/payout-account", headers=h, json={"method": "mobile_money", "provider": "flutterwave", "holder_name": "Coop",
                                                              "phone": "07000"}).status_code == 422
    acct = client.put("/api/payout-account", headers=h, json={"method": "mobile_money", "provider": "flutterwave", "holder_name": "Coop",
                                                              "bank_code": "FMM", "account_number": "2250700000009"}).json()
    assert acct["account"]["account_number"].endswith("0009") and acct["account"]["account_number"].startswith("•")
    capped = client.post("/api/admin/payouts", headers=root, json={"kind": "partner", "partner_org_id": org_id, "provider": "flutterwave",
                                                                   "confirm": True})
    assert capped.status_code == 422 and "plafond" in capped.json()["detail"]
    monkeypatch.setattr(get_settings(), "payout_max_usd", 1000.0)
    r = client.post("/api/admin/payouts", headers=root, json={"kind": "partner", "partner_org_id": org_id, "provider": "flutterwave",
                                                              "confirm": True}).json()
    assert r["status"] == "processing"
    assert client.post("/api/admin/payouts", headers=root, json={"kind": "partner", "partner_org_id": org_id, "provider": "flutterwave",
                                                                 "confirm": True}).status_code == 409  # déjà en cours : pas de double versement
    ov = client.get("/api/admin/payments", headers=root).json()
    t = next(x for x in ov["transfers"] if x["kind"] == "partner")
    assert client.post(f"/api/admin/payouts/{t['id']}/confirm", headers=root, json={"succeeded": True, "provider_ref": "9001"}).json()["status"] == "succeeded"
    with SessionLocal() as db:
        assert all(db.get(PartnerSale, i).status == "paid" for i in sale_ids)
