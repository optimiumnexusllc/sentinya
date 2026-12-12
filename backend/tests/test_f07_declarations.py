"""F7 — une alerte réglementée confirmée produit une déclaration pré-remplie, signée par un vétérinaire."""
from tests.conftest import auth_headers, register


def test_declaration_flow(client):
    h = register(client, "decl@example.com", org="Ferme D", country="SN")
    client.post("/api/auth/users", headers=h, json={"email": "vet@example.com", "full_name": "Dr Vét",
                                                    "role": "veterinarian", "password": "Password123!"})
    vet = auth_headers(client, "vet@example.com", "Password123!")
    site = client.post("/api/surveillance/sites", headers=h, json={"name": "Poulailler D", "species": "poultry",
                                                                    "latitude": 14.7, "longitude": -17.4, "country": "SN"}).json()
    s = client.post("/api/samples", headers=h, json={"code": "D-1", "sample_type": "air", "site_id": site["id"]}).json()
    a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}).json()
    client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": "Influenza aviaire", "reads": 150, "relative_abundance": 0.03, "confidence": 0.85, "notifiable": True}]})
    task = [t for t in client.get("/api/admin/reviews", headers=vet).json() if t["kind"] == "alert"][0]
    client.post(f"/api/admin/reviews/{task['id']}/decide", headers=vet, json={"approve": True})

    decl = client.get("/api/declarations", headers=h).json()[0]
    assert decl["status"] == "draft"
    assert decl["data"]["disease_suspected"] == ["Influenza aviaire"]
    assert decl["data"]["reporting_country"] == "SN" and decl["data"]["control_measures"]
    assert set(decl["missing_fields"]) == {"susceptible", "cases", "deaths", "confirmatory_lab", "lab_reference"}

    assert client.post(f"/api/declarations/{decl['id']}/sign", headers=vet).status_code == 400
    assert client.patch(f"/api/declarations/{decl['id']}", headers=vet, json={"susceptible": 10, "cases": 50}).status_code == 400
    client.patch(f"/api/declarations/{decl['id']}", headers=vet, json={
        "susceptible": 5000, "cases": 120, "deaths": 45, "confirmatory_lab": "Laboratoire national de référence",
        "lab_reference": "LNR-2026-0042"})
    assert client.post(f"/api/declarations/{decl['id']}/sign", headers=h).status_code == 403  # pas vétérinaire
    signed = client.post(f"/api/declarations/{decl['id']}/sign", headers=vet).json()
    assert signed["status"] == "signed" and len(signed["signature"]) == 64
    assert client.patch(f"/api/declarations/{decl['id']}", headers=vet, json={"cases": 1}).status_code == 409
    text = client.get(f"/api/declarations/{decl['id']}/export", headers=h).text
    assert "Influenza aviaire" in text and "LNR-2026-0042" in text and "signé" in text
