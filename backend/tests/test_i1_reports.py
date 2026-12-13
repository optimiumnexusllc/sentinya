"""I1 — web laboratoire : rapport complet et partage en lecture seule, révocable et expirant."""
from datetime import datetime, timedelta, timezone

from app.core.db import SessionLocal
from app.models_interfaces import ShareLink
from tests.conftest import register
from tests.test_science import make_fastq


def _analysis(client, h, code, lat=5.3456789, lon=-4.0123456):
    s = client.post("/api/samples", headers=h, json={"code": code, "sample_type": "water",
                                                     "latitude": lat, "longitude": lon, "country": "CI"}).json()
    client.post(f"/api/samples/{s['id']}/reads", headers=h, files={"file": ("r.fastq", make_fastq(1500, 400), "text/plain")})
    a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}).json()
    client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": "Salmonella enterica", "reads": 420, "relative_abundance": 0.04, "confidence": 0.92}]})
    return a["id"]


def test_report_contains_everything_a_lab_needs(client):
    h = register(client, "rapport@example.com", org="Labo Rapport")
    aid = _analysis(client, h, "RAP-1")
    r = client.get(f"/api/analyses/{aid}/report", headers=h).json()
    assert r["analysis"]["kind_label"] == "Panel de pathogènes"
    assert r["qc"]["passed"] is True and r["qc"]["n_reads"] == 1500
    assert r["detections"][0]["target"] == "Salmonella enterica"
    assert r["reliability"]["grade"] in "ABCD"
    assert r["conclusion"]["level"] == "watch" and r["recommendations"]
    assert len(r["integrity"]["input_sha256"]) == 64
    assert r["sample"]["latitude"] == 5.34568


def test_share_link_is_public_coarse_revocable_and_expires(client):
    h = register(client, "partage@example.com", org="Labo Partage")
    other = register(client, "intrus@example.com", org="Labo Intrus")
    aid = _analysis(client, h, "PAR-1")

    assert client.post(f"/api/analyses/{aid}/shares", headers=other, json={}).status_code == 404
    sh = client.post(f"/api/analyses/{aid}/shares", headers=h, json={"label": "Vétérinaire", "expires_days": 7}).json()
    assert sh["token"].startswith("shr_") and sh["state"] == "active"

    pub = client.get(f"/api/public/reports/{sh['token']}")
    assert pub.status_code == 200
    body = pub.json()
    assert body["sample"]["latitude"] == 5.3 and body["analysis"]["id"] is None and body["alerts"] == []
    assert body["shared"]["label"] == "Vétérinaire"
    assert client.get(f"/api/analyses/{aid}/shares", headers=h).json()[0]["views"] == 1

    assert client.get("/api/public/reports/shr_inexistant").status_code == 404
    client.delete(f"/api/shares/{sh['id']}", headers=h)
    assert client.get(f"/api/public/reports/{sh['token']}").status_code == 404

    sh2 = client.post(f"/api/analyses/{aid}/shares", headers=h, json={}).json()
    with SessionLocal() as db:
        db.get(ShareLink, sh2["id"]).expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert client.get(f"/api/public/reports/{sh2['token']}").status_code == 404
    states = {s["id"]: s["state"] for s in client.get(f"/api/analyses/{aid}/shares", headers=h).json()}
    assert states == {sh["id"]: "revoked", sh2["id"]: "expired"}
