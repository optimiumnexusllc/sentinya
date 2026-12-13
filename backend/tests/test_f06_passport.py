"""F6 — chaque échantillon a un passeport infalsifiable et ses contributeurs sont rémunérés."""
from app.core.db import SessionLocal
from app.models_features import PassportEvent
from tests.conftest import auth_headers, pay_license, register


def test_passport_and_payouts(client):
    h = register(client, "pass@example.com", org="Collecte Sols")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    ids = []
    for i, collector in enumerate(["+2250101010101", "+2250101010101", "+2250202020202", None]):
        s = client.post("/api/samples", headers=h, json={
            "code": f"P-{i}", "sample_type": "soil", "country": "CI", "latitude": 5.3, "longitude": -4.0,
            "consent_data_sharing": True, "access_permit_ref": "APA-CI-9",
            "metadata_json": {"collector_phone": collector} if collector else {}}).json()
        ids.append(s["id"])

    ds = client.post("/api/datahub/datasets", headers=h, json={
        "name": "Sols lagunaires", "niche": "soil_microbiome_eu", "sample_ids": ids, "price_usd": 1000,
        "contributor_revenue_share": 0.4}).json()
    client.post(f"/api/datahub/datasets/{ds['id']}/submit", headers=h)
    pub = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "dataset_publish" and t["ref_id"] == ds["id"]][0]
    client.post(f"/api/admin/reviews/{pub['id']}/decide", headers=root, json={"approve": True})

    buyer = register(client, "buyer-pass@example.com", org="Bio IA", country="US")
    lr = client.post(f"/api/datahub/catalog/{ds['id']}/license", headers=buyer,
                     json={"intended_use": "Pré-entraînement d'un modèle de microbiome"}).json()
    task = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "license_request" and t["ref_id"] == lr["id"]][0]
    client.post(f"/api/admin/reviews/{task['id']}/decide", headers=root, json={"approve": True})
    assert client.get("/api/datahub/payouts", headers=h).json()["total_usd"] == 0  # rien avant l'encaissement
    pay_license(client, buyer, lr["id"])

    pay = client.get("/api/datahub/payouts", headers=h).json()
    assert pay["total_usd"] == 400.0  # 40 % de 1 000 USD
    by_collector = {p["collector"]: p for p in pay["payouts"]}
    assert by_collector["+2250101010101"]["amount_usd"] == 200.0 and by_collector["+2250101010101"]["method"] == "mobile_money"
    assert by_collector[None]["method"] == "bank"

    pp = client.get(f"/api/datahub/passport/{ids[0]}", headers=h).json()
    assert pp["chain_valid"] is True
    assert [e["event"] for e in pp["events"]] == ["collected", "included_in_dataset", "licensed"]

    # Falsification : modifier un maillon casse la chaîne.
    with SessionLocal() as db:
        ev = db.get(PassportEvent, pp["events"][0]["id"])
        ev.detail = {**ev.detail, "country": "FR"}
        db.commit()
    assert client.get(f"/api/datahub/passport/{ids[0]}", headers=h).json()["chain_valid"] is False

    # Retrait du consentement : l'échantillon est exclu des jeux suivants.
    client.post(f"/api/samples/{ids[1]}/withdraw-consent", headers=h)
    ds2 = client.post("/api/datahub/datasets", headers=h, json={"name": "V2", "niche": "soil_microbiome_eu", "sample_ids": ids}).json()
    assert ids[1] not in ds2["sample_ids"]
    events = [e["event"] for e in client.get(f"/api/datahub/passport/{ids[1]}", headers=h).json()["events"]]
    assert "consent_withdrawn" in events

    paid = client.post(f"/api/admin/payouts/{pay['payouts'][0]['id']}/paid", headers=root).json()
    assert paid["status"] == "paid"
