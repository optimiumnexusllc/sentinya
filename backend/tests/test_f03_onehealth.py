"""F3 — le réseau One Health ne publie que des signaux anonymisés (k-anonymat)."""
from app.science.onehealth import Signal, aggregate
from tests.conftest import register


def sig(org, site, lat=7.5, lon=-5.5, target="Influenza A", notifiable=True, stype="farm"):
    return Signal(org, site, stype, lat, lon, target, 0.8, notifiable)


def test_k_anonymity_suppresses_small_groups():
    two_sites = aggregate([sig(1, 1), sig(2, 2)])
    assert two_sites["cells"] == [] and two_sites["suppressed_groups"] == 1
    one_org = aggregate([sig(1, 1), sig(1, 2), sig(1, 3)])
    assert one_org["cells"] == []
    ok = aggregate([sig(1, 1), sig(2, 2), sig(3, 3, stype="wildlife", notifiable=False)])
    cell = ok["cells"][0]
    assert cell["n_sites"] == 3 and cell["level"] == "alert"
    assert cell["domains"] == ["animal", "wildlife"]
    assert "site_id" not in str(cell)  # aucune information nominative


def _org_with_detection(client, email, lat, lon, share=True):
    h = register(client, email, org=email.split("@")[0])
    if share:
        client.patch("/api/onehealth/consent", headers=h, json={"share_signals": True})
    site = client.post("/api/surveillance/sites", headers=h, json={"name": "Site", "species": "poultry",
                                                                    "latitude": lat, "longitude": lon}).json()
    s = client.post("/api/samples", headers=h, json={"code": "OH", "sample_type": "water", "site_id": site["id"]}).json()
    a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}).json()
    client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": "Virus Z", "reads": 100, "relative_abundance": 0.02, "confidence": 0.85, "notifiable": True}]})
    return h


def test_network_end_to_end(client):
    h1 = _org_with_detection(client, "oh1@example.com", 6.2, 1.2)
    locked = client.get("/api/onehealth/regions", headers=register(client, "nosh@example.com", org="Nosh")).json()
    assert locked["locked"]
    _org_with_detection(client, "oh2@example.com", 6.4, 1.6)
    _org_with_detection(client, "oh3@example.com", 6.9, 1.1, share=False)  # ne partage pas : exclu
    r = client.get("/api/onehealth/regions", headers=h1).json()
    assert not [c for c in r["cells"] if c["target"] == "Virus Z"]  # seulement 2 sites partagés
    _org_with_detection(client, "oh4@example.com", 6.5, 1.9)
    r = client.get("/api/onehealth/regions", headers=h1).json()
    cell = next(c for c in r["cells"] if c["target"] == "Virus Z")
    assert cell["n_sites"] == 3 and cell["n_organizations"] == 3 and cell["notifiable"]
    near = client.get("/api/onehealth/nearby", headers=h1).json()
    assert near["sites"][0]["signals"][0]["same_cell"] is True
