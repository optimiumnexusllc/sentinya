"""Paiements, durcissement : livraison unique sous concurrence, montant exigé, versement à l'issue incertaine, verrous."""
import httpx

from app.core.db import SessionLocal
from app.models import Organization
from app.models_features import Payout
from app.models_payments import Payment, PayoutClaim
from app.payments import base
from app.payments import service as svc
from tests.conftest import auth_headers, register
from tests.test_p1_payments import _buy, _credits, gateways  # noqa: F401  (fixture partagée)


def test_concurrent_verifications_deliver_once(client, gateways):
    h = register(client, "race@example.com", org="Coop Concurrence", country="US")
    before = _credits(client, h)
    ref = _buy(client, h, "stripe")["reference"]
    # Deux vérifications partent du même état (notification et page de retour au même instant).
    s1, s2 = SessionLocal(), SessionLocal()
    try:
        a = s1.query(Payment).filter_by(reference=ref).one()
        b = s2.query(Payment).filter_by(reference=ref).one()
        assert not a.fulfilled and not b.fulfilled
        svc.refresh(s1, a)
        svc.refresh(s2, b)  # b croit encore le paiement non livré
    finally:
        s1.close()
        s2.close()
    assert _credits(client, h) == before + 20


def test_success_without_confirmed_amount_is_not_delivered(client, gateways):
    h = register(client, "noamount@example.com", org="Coop Sans Montant", country="US")
    before = _credits(client, h)
    ref = _buy(client, h, "stripe")["reference"]
    gateways.paid_amount["stripe"] = None  # la passerelle répond « payé » sans montant
    p = client.get(f"/api/payments/{ref}?refresh=true", headers=h).json()
    assert p["status"] == "pending" and "non confirmé" in p["failure_reason"]
    assert _credits(client, h) == before
    gateways.paid_amount.pop("stripe")
    assert client.get(f"/api/payments/{ref}?refresh=true", headers=h).json()["status"] == "succeeded"
    assert _credits(client, h) == before + 20


def test_uncertain_payout_keeps_lock_until_a_human_decides(client, gateways):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    h = register(client, "uncertain@example.com", org="Coop Incertaine", country="CI")
    org_id = client.get("/api/auth/me", headers=h).json()["org_id"]
    with SessionLocal() as db:
        po = Payout(license_request_id=1, dataset_id=1, beneficiary_org_id=org_id, collector="+2250700000010",
                    n_samples=1, amount_usd=50.0, method="mobile_money")
        db.add(po)
        db.commit()
        po_id = po.id

    def timeout_on_payout(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v1/payout":
            raise httpx.ReadTimeout("délai dépassé", request=req)
        return gateways(req)

    base.set_transport(httpx.MockTransport(timeout_on_payout))
    body = {"kind": "contributor", "payout_id": po_id, "provider": "wave", "confirm": True}
    r = client.post("/api/admin/payouts", headers=root, json=body)
    assert r.status_code == 201 and r.json()["status"] == "processing" and "incertaine" in r.json()["error"]
    # Nouvel essai refusé tant qu'un humain n'a pas tranché : l'argent est peut-être parti.
    base.set_transport(httpx.MockTransport(gateways))
    assert client.post("/api/admin/payouts", headers=root, json=body).status_code == 409
    with SessionLocal() as db:
        assert db.get(Payout, po_id).status == "pending"
        assert db.query(PayoutClaim).filter_by(kind="contributor", source_id=po_id).count() == 1
    t = next(x for x in client.get("/api/admin/payments", headers=root).json()["transfers"] if x["status"] == "processing")
    # Vérification faite chez Wave : rien n'est parti. L'échec libère la somme, qui peut être versée.
    assert client.post(f"/api/admin/payouts/{t['id']}/confirm", headers=root, json={"succeeded": False}).json()["status"] == "failed"
    r = client.post("/api/admin/payouts", headers=root, json=body).json()
    assert r["status"] == "succeeded"
    with SessionLocal() as db:
        assert db.get(Payout, po_id).status == "paid"


def test_claim_blocks_a_second_transfer_even_if_status_check_is_bypassed(client, gateways):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    h = register(client, "lock@example.com", org="Coop Verrou", country="CI")
    org_id = client.get("/api/auth/me", headers=h).json()["org_id"]
    with SessionLocal() as db:
        po = Payout(license_request_id=1, dataset_id=1, beneficiary_org_id=org_id, collector="+2250700000011",
                    n_samples=1, amount_usd=30.0, method="mobile_money")
        db.add(po)
        db.commit()
        po_id = po.id
        admin = db.query(svc.User).filter_by(email="root@sentinya.io").one()
        b = svc.beneficiary_for(db, org_id, po.collector, None)
        # Deux clics simultanés : le second arrive avant que le premier soit visible dans les contrôles.
        first = svc.execute_payout(db, admin, "contributor", [po_id], "sandbox", org_id, b, 30.0)
        assert first.status == "succeeded"
    with SessionLocal() as db:
        db.get(Payout, po_id).status = "pending"  # simule un second clic parti avant la mise à jour
        db.commit()
        admin = db.query(svc.User).filter_by(email="root@sentinya.io").one()
        try:
            svc.execute_payout(db, admin, "contributor", [po_id], "sandbox", org_id, b, 30.0)
            raised = False
        except svc.HTTPException as exc:
            raised = exc.status_code == 409
    assert raised


def test_settings_reject_malformed_packs_and_routing(client):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    bad = [
        {"credit_packs": [{"id": "x1", "credits": True, "price_usd": 10}]},
        {"credit_packs": [{"id": "x1", "credits": 10, "price_usd": "dix"}]},
        {"routing": [{"countries": ["ci"], "providers": ["stripe"]}]},
        {"routing": [{"countries": ["CI"], "providers": [["stripe"]]}]},
    ]
    for body in bad:
        assert client.put("/api/admin/payments/settings", headers=root, json=body).status_code == 422, body
    with SessionLocal() as db:
        assert db.query(Organization).count() >= 1


def _stripe_wrap(gateways, capability="active", pi_status=None):
    """Complète la passerelle simulée : comptes Connect v2 et intention de paiement d'une session."""
    sent = {"transfers": 0, "checkout_form": None}

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.stripe.com" and req.url.path.startswith("/v2/core/accounts/"):
            assert req.url.params.get("include[0]") == "configuration.recipient"
            return httpx.Response(200, json={"id": req.url.path.rsplit("/", 1)[-1], "object": "v2.core.account",
                                             "configuration": {"recipient": {"capabilities": {"stripe_balance": {
                                                 "stripe_transfers": {"status": capability}}}}}})
        if req.url.host == "api.stripe.com" and req.url.path == "/v1/transfers":
            sent["transfers"] += 1
        if req.url.host == "api.stripe.com" and req.url.path == "/v1/checkout/sessions" and req.method == "POST":
            sent["checkout_form"] = req.content.decode()
        if pi_status and req.url.host == "api.stripe.com" and req.url.path == "/v1/checkout/sessions/cs_test_1":
            assert req.url.params.get("expand[]") == "payment_intent"
            return httpx.Response(200, json={"id": "cs_test_1", "status": "complete", "payment_status": "unpaid",
                                             "amount_total": gateways.stripe_amount, "currency": "usd",
                                             "payment_intent": {"id": "pi_1", "status": pi_status}})
        return gateways(req)

    base.set_transport(httpx.MockTransport(handler))
    return sent


def test_stripe_checkout_is_tagged_and_async_failure_is_detected(client, gateways):
    sent = _stripe_wrap(gateways, pi_status="requires_payment_method")
    h = register(client, "sepa@example.com", org="Coop SEPA", country="US")
    before = _credits(client, h)
    ref = _buy(client, h, "stripe")["reference"]
    assert "integration_identifier=sentinya_checkout_qvzkhmtr" in sent["checkout_form"]
    assert "payment_method_types" not in sent["checkout_form"]
    p = client.get(f"/api/payments/{ref}?refresh=true", headers=h).json()
    assert p["status"] == "failed" and _credits(client, h) == before


def test_stripe_payout_requires_active_transfer_capability(client, gateways):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    h = register(client, "connect@example.com", org="Partenaire Connect", country="US")
    org_id = client.get("/api/auth/me", headers=h).json()["org_id"]
    assert client.put("/api/payout-account", headers=h, json={"method": "stripe", "provider": "stripe", "holder_name": "Partenaire",
                                                              "stripe_account": "acct_1Nv0FGQ9RKHgCVdK", "currency": "USD"}).status_code == 200
    with SessionLocal() as db:
        po = Payout(license_request_id=1, dataset_id=1, beneficiary_org_id=org_id, collector=None,
                    n_samples=1, amount_usd=40.0, method="stripe")
        db.add(po)
        db.commit()
        po_id = po.id
    body = {"kind": "contributor", "payout_id": po_id, "provider": "stripe", "confirm": True}
    sent = _stripe_wrap(gateways, capability="restricted")
    r = client.post("/api/admin/payouts", headers=root, json=body).json()
    assert r["status"] == "failed" and "stripe_transfers" in r["error"] and sent["transfers"] == 0
    sent = _stripe_wrap(gateways, capability="active")
    r = client.post("/api/admin/payouts", headers=root, json=body).json()
    assert r["status"] == "succeeded" and sent["transfers"] == 1
    with SessionLocal() as db:
        assert db.get(Payout, po_id).status == "paid"
