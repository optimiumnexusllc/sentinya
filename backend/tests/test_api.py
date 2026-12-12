from tests.conftest import auth_headers, register
from tests.test_science import make_fastq


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_full_surveillance_flow(client):
    h = register(client, "farm@example.com", org="Ferme Test", country="CI")
    org = client.get("/api/auth/organization", headers=h).json()
    assert org["pricing_zone"] == "C"

    site = client.post("/api/surveillance/sites", headers=h, json={
        "name": "Poulailler 1", "species": "poultry", "latitude": 7.7, "longitude": -5.0, "country": "CI"}).json()
    sample = client.post("/api/samples", headers=h, json={
        "code": "S-001", "sample_type": "water", "site_id": site["id"], "country": "CI",
        "latitude": 7.7, "longitude": -5.0, "consent_data_sharing": True, "access_permit_ref": "APA-1"}).json()

    up = client.post(f"/api/samples/{sample['id']}/reads", headers=h,
                     files={"file": ("reads.fastq", make_fastq(1500, 400), "text/plain")})
    assert up.status_code == 201, up.text
    assert up.json()["result"]["passed"] is True

    a = client.post("/api/analyses", headers=h, json={"sample_id": sample["id"], "kind": "pathogen_panel"}).json()
    assert a["status"] == "queued" and a["pipeline"] == "pathogen-panel"
    res = client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": "Agent réglementé X", "relative_abundance": 0.02, "confidence": 0.8, "notifiable": True}]})
    assert res.status_code == 200, res.text

    risk = client.get(f"/api/surveillance/sites/{site['id']}/risk", headers=h).json()
    assert risk["level"] in {"orange", "red"} and risk["requires_human"]
    alerts = client.get("/api/surveillance/alerts", headers=h).json()
    assert alerts and alerts[0]["status"] == "pending_review"

    reviews = client.get("/api/admin/reviews", headers=h).json()
    assert len(reviews) == 1 and reviews[0]["kind"] == "alert"
    d = client.post(f"/api/admin/reviews/{reviews[0]['id']}/decide", headers=h, json={"approve": True, "note": "Vu"})
    assert d.json()["status"] == "approved"
    assert client.get("/api/surveillance/alerts", headers=h).json()[0]["status"] == "confirmed"

    chat = client.post("/api/agents/chat", headers=h, json={"message": "Quel est le risque de mes élevages ?"}).json()
    assert chat["agent"] == "surveillance" and chat["mode"] == "offline"
    assert "Poulailler 1" in chat["answer"]


def test_tenant_isolation(client):
    h1 = register(client, "a@example.com", org="Org A")
    h2 = register(client, "b@example.com", org="Org B")
    s = client.post("/api/samples", headers=h1, json={"code": "A-1", "sample_type": "soil"}).json()
    assert client.get(f"/api/samples/{s['id']}", headers=h2).status_code == 404
    assert client.get("/api/samples", headers=h2).json() == []


def test_breeding_flow(client):
    h = register(client, "goats@example.com", org="Éleveurs")
    b = client.post("/api/breeding/animals", headers=h, json={"tag": "B1", "species": "goat", "sex": "M",
                                                              "traits": {"poids": 15}}).json()
    c = client.post("/api/breeding/animals", headers=h, json={"tag": "C1", "species": "goat", "sex": "F",
                                                              "traits": {"poids": 13}}).json()
    bad = client.post("/api/breeding/animals", headers=h, json={"tag": "X", "species": "goat", "sex": "F",
                                                                "sire_id": c["id"]})
    assert bad.status_code == 400
    kid = client.post("/api/breeding/animals", headers=h, json={"tag": "K1", "species": "goat", "sex": "M",
                                                                "sire_id": b["id"], "dam_id": c["id"], "traits": {"poids": 16}}).json()
    plan = client.post("/api/breeding/matings", headers=h, json={"trait": "poids", "max_kinship": 0.5}).json()
    pairs = {(m["sire_tag"], m["dam_tag"]) for m in plan["matings"]}
    assert ("B1", "C1") in pairs and ("K1", "C1") in pairs
    k1c1 = next(m for m in plan["matings"] if m["sire_tag"] == "K1")
    assert k1c1["expected_inbreeding"] == 0.25  # mère x fils
    strict = client.post("/api/breeding/matings", headers=h, json={"trait": "poids"}).json()
    assert all(m["sire_tag"] != "K1" for m in strict["matings"])
    inb = client.get("/api/breeding/inbreeding", headers=h).json()
    assert {a["tag"] for a in inb["animals"]} == {"B1", "C1", "K1"}
    assert kid["sire_id"] == b["id"]


def test_datahub_flow_needs_platform_review(client):
    h = register(client, "data@example.com", org="Sols EU")
    ids = []
    for i, consent in enumerate([True, True, False]):
        s = client.post("/api/samples", headers=h, json={
            "code": f"SOIL-{i}", "sample_type": "soil", "country": "FR", "latitude": 45.0, "longitude": 2.0,
            "consent_data_sharing": consent, "access_permit_ref": "APA-FR-1"}).json()
        ids.append(s["id"])
    ds = client.post("/api/datahub/datasets", headers=h, json={
        "name": "Sols du Massif central", "niche": "soil_microbiome_eu", "sample_ids": ids}).json()
    assert len(ds["sample_ids"]) == 2 and len(ds["excluded"]) == 1
    assert ds["price_usd"] >= 500
    sub = client.post(f"/api/datahub/datasets/{ds['id']}/submit", headers=h).json()
    assert sub["status"] == "pending_review"
    # Le client ne peut pas valider lui-même une publication (portée plateforme).
    assert client.get("/api/admin/reviews", headers=h).json() == []

    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    tasks = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "dataset_publish"]
    assert tasks
    client.post(f"/api/admin/reviews/{tasks[0]['id']}/decide", headers=root, json={"approve": True})
    cat = client.get("/api/datahub/catalog", headers=h).json()
    assert any(d["id"] == ds["id"] for d in cat)

    buyer = register(client, "ai@example.com", org="IA Bio Inc", country="US")
    lr = client.post(f"/api/datahub/catalog/{ds['id']}/license", headers=buyer,
                     json={"intended_use": "Entraînement d'un modèle de fonctions microbiennes"})
    assert lr.status_code == 201 and lr.json()["status"] == "pending_review"
    stats = client.get("/api/admin/stats", headers=root).json()
    assert stats["datasets_published"] >= 1
    assert client.get("/api/admin/stats", headers=h).status_code == 403


def test_agents_routing(client):
    h = register(client, "agents@example.com", org="Agents")
    plan = client.post("/api/agents/chat", headers=h, json={"message": "Comment prélever dans mes bassins de crevettes ?"}).json()
    assert plan["agent"] == "intake" and "shrimp" in plan["answer"]
    help_ = client.post("/api/agents/chat", headers=h, json={"message": "Bonjour"}).json()
    assert help_["agent"] == "support"
    agents = client.get("/api/agents", headers=h).json()
    assert len(agents["agents"]) >= 9 and agents["llm_enabled"] is False
