"""I2 — application mobile terrain : envois hors ligne rejouables, kits, photos, caractères et observations."""
from app.core.db import SessionLocal
from app.models_interfaces import Kit
from tests.conftest import register

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _site(client, h, name="Ferme terrain"):
    return client.post("/api/surveillance/sites", headers=h, json={"name": name, "species": "poultry",
                                                                  "latitude": 7.69, "longitude": -5.03, "country": "CI"}).json()


def test_bootstrap_and_idempotent_sample_with_kit_and_photo(client):
    h = register(client, "terrain@example.com", org="Coop Terrain", country="CI")
    other = register(client, "terrain2@example.com", org="Coop Voisine", country="CI")
    site = _site(client, h)
    with SessionLocal() as db:
        db.add(Kit(barcode="KIT-W-0001", kit_type="water_filter"))
        db.commit()

    boot = client.get("/api/field/bootstrap", headers=h).json()
    assert boot["sites"][0]["name"] == "Ferme terrain" and "water" in boot["sample_types"]

    kit = client.get("/api/field/kits/KIT-W-0001", headers=h).json()
    assert kit["usable"] and kit["suggested_sample_type"] == "water"
    assert client.get("/api/field/kits/INCONNU-1", headers=h).json()["known"] is False

    body = {"client_id": "mob-abc12345", "kind": "sample", "captured_at": "2026-12-10T08:30:00Z",
            "sample": {"kit_barcode": "KIT-W-0001", "sample_type": "water", "site_id": site["id"],
                       "latitude": 7.6912, "longitude": -5.0311, "accuracy_m": 6, "notes": "Abreuvoir bâtiment 2"}}
    first = client.post("/api/field/submissions", headers=h, json=body).json()
    again = client.post("/api/field/submissions", headers=h, json=body).json()
    assert first["duplicate"] is False and first["code"] == "KIT-W-0001"
    assert again == {"duplicate": True, "kind": "sample", "entity_id": first["sample_id"]}
    sample = client.get(f"/api/samples/{first['sample_id']}", headers=h).json()
    assert sample["metadata_json"]["source"] == "mobile" and sample["latitude"] == 7.6912

    assert client.get("/api/field/kits/KIT-W-0001", headers=h).json()["usable"] is False
    reuse = dict(body, client_id="mob-zzz99999")
    assert client.post("/api/field/submissions", headers=h, json=reuse).status_code == 409

    files = {"file": ("p.png", PNG, "image/png")}
    ph = client.post(f"/api/field/samples/{first['sample_id']}/photo", headers=h, files=files).json()
    assert len(ph["sha256"]) == 64 and ph["duplicate"] is False
    assert client.post(f"/api/field/samples/{first['sample_id']}/photo", headers=h, files=files).json()["duplicate"]
    assert client.post(f"/api/field/samples/{first['sample_id']}/photo", headers=h,
                       files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    assert client.post(f"/api/field/samples/{first['sample_id']}/photo", headers=other, files=files).status_code == 404
    assert len(client.get(f"/api/field/samples/{first['sample_id']}/photos", headers=h).json()) == 1

    free = client.post("/api/field/submissions", headers=h, json={
        "client_id": "mob-free0001", "kind": "sample", "captured_at": "2026-12-10T09:00:00Z",
        "sample": {"sample_type": "air"}}).json()
    assert free["code"].startswith("TER-")


def test_traits_health_events_and_observation_raise_risk(client):
    h = register(client, "eleveur@example.com", org="Élevage Terrain", country="CI")
    site = _site(client, h, "Bergerie")
    goat = client.post("/api/breeding/animals", headers=h, json={"tag": "CH-01", "species": "goat", "sex": "F"}).json()

    r = client.post("/api/field/submissions", headers=h, json={
        "client_id": "mob-trait001", "kind": "traits",
        "traits": {"animal_id": goat["id"], "traits": {"weight_kg": 31.5}, "disease": "Peste des petits ruminants",
                   "outcome": "sick"}}).json()
    assert r["tag"] == "CH-01"
    animal = [a for a in client.get("/api/breeding/animals", headers=h).json() if a["id"] == goat["id"]][0]
    assert animal["traits"]["weight_kg"] == 31.5 and len(animal["traits"]["_history"]) == 1

    bad = client.post("/api/field/submissions", headers=h, json={
        "client_id": "mob-trait002", "kind": "traits", "traits": {"animal_id": goat["id"], "traits": {"poids": 3}}})
    assert bad.status_code == 422
    assert client.post("/api/field/submissions", headers=h, json={
        "client_id": "mob-trait003", "kind": "traits",
        "traits": {"animal_id": goat["id"], "disease": "X"}}).status_code == 422

    before = client.get(f"/api/surveillance/sites/{site['id']}/risk", headers=h).json()["score"]
    obs = client.post("/api/field/submissions", headers=h, json={
        "client_id": "mob-obs00001", "kind": "observation",
        "observation": {"site_id": site["id"], "mortality_reported": True, "dead_animals": 12,
                        "symptoms": ["toux", "diarrhée"]}}).json()
    assert obs["risk_score"] > before
    assert client.post("/api/field/submissions", headers=h, json={"client_id": "mob-bad", "kind": "sample"}).status_code == 422
