"""I5 — portail de données : fiche avec aperçu, contrats, téléchargement plafonné, clés et accès par API."""
import csv
import io
from datetime import datetime, timedelta, timezone

from app.core.db import SessionLocal
from app.models_interfaces import LicenseTerms
from tests.conftest import auth_headers, pay_license, register


def _published_dataset(client, h, root):
    ids = []
    for i in range(3):
        s = client.post("/api/samples", headers=h, json={
            "code": f"SECRET-CODE-{i}", "sample_type": "soil", "country": "CI", "latitude": 5.34567, "longitude": -4.01234,
            "consent_data_sharing": True, "access_permit_ref": "APA-CI-7", "collected_at": "2026-10-05T09:00:00Z"}).json()
        a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "metagenomics_16s"}).json()
        client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
            {"target": "Bacillus subtilis", "category": "species", "relative_abundance": 0.12 + i / 100, "confidence": 0.9}]})
        ids.append(s["id"])
    ds = client.post("/api/datahub/datasets", headers=h, json={"name": "Sols de Côte d'Ivoire", "niche": "soil_microbiome_af",
                                                              "sample_ids": ids, "price_usd": 900}).json()
    client.post(f"/api/datahub/datasets/{ds['id']}/submit", headers=h)
    t = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "dataset_publish" and t["ref_id"] == ds["id"]][0]
    client.post(f"/api/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True})
    return ds, ids


def test_buyer_portal_end_to_end(client):
    seller = register(client, "vendeur@example.com", org="Réseau Sols CI", country="CI")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    ds, ids = _published_dataset(client, seller, root)
    buyer = register(client, "acheteur@example.com", org="Agro IA Inc", country="US")

    fiche = client.get(f"/api/datahub/catalog/{ds['id']}", headers=buyer).json()
    assert fiche["stats"]["n_records"] == 3 and fiche["stats"]["top_taxa"][0]["taxon"] == "Bacillus subtilis"
    assert fiche["stats"]["period"] == {"from": "2026-10", "to": "2026-10"}
    prev = fiche["preview"][0]
    assert prev["record_id"].startswith("rec_") and prev["latitude"] == 5.3 and "SECRET" not in str(fiche)
    assert fiche["my_license"] is None

    assert client.get(f"/api/datahub/licenses/999999/download", headers=buyer).status_code == 404
    lr = client.post(f"/api/datahub/catalog/{ds['id']}/license", headers=buyer, json={"intended_use": "Modèle de fertilité des sols"}).json()
    assert client.get(f"/api/datahub/licenses/{lr['id']}/download", headers=buyer).status_code == 403
    t = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "license_request" and t["ref_id"] == lr["id"]][0]
    client.post(f"/api/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True})

    c = client.get("/api/datahub/contracts", headers=buyer).json()[0]
    assert c["awaiting_payment"] and not c["active"] and c["payment"]["amount_usd"] == 900
    assert client.get(f"/api/datahub/licenses/{lr['id']}/download", headers=buyer).status_code == 402
    pay_license(client, buyer, lr["id"])
    c = client.get("/api/datahub/contracts", headers=buyer).json()[0]
    assert c["status"] == "approved" and c["active"] and c["max_downloads"] == 50 and c["downloads"] == 0

    r = client.get(f"/api/datahub/licenses/{lr['id']}/download?format=csv", headers=buyer)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("﻿"))))
    assert len(rows) == 3 and rows[0]["taxon"] == "Bacillus subtilis" and "SECRET" not in r.text
    assert client.get(f"/api/datahub/licenses/{lr['id']}/download", headers=seller).status_code == 404

    key = client.post("/api/keys", headers=buyer, json={"name": "Pipeline d'entraînement"}).json()
    assert key["key"].startswith("sk_live_") and "key" not in client.get("/api/keys", headers=buyer).json()[0]
    assert client.post("/api/keys", headers=buyer, json={"name": "x2", "scopes": ["admin"]}).status_code == 422
    kh = {"X-API-Key": key["key"]}
    lic = client.get("/api/v1/data/licenses", headers=kh).json()
    assert lic["licenses"][0]["license_id"] == lr["id"]
    p1 = client.get(f"/api/v1/data/licenses/{lr['id']}/records?limit=2", headers=kh).json()
    p2 = client.get(f"/api/v1/data/licenses/{lr['id']}/records?offset=2&limit=2", headers=kh).json()
    assert p1["total"] == 3 and p1["next_offset"] == 2 and len(p2["records"]) == 1 and p2["next_offset"] is None
    assert client.get("/api/datahub/contracts", headers=buyer).json()[0]["downloads"] == 2  # web + une lecture API

    client.post(f"/api/samples/{ids[0]}/withdraw-consent", headers=seller)
    assert client.get(f"/api/v1/data/licenses/{lr['id']}/records", headers=kh).json()["total"] == 2

    with SessionLocal() as db:
        term = db.query(LicenseTerms).filter_by(license_id=lr["id"]).one()
        term.max_downloads = 3
        db.commit()
    assert client.get(f"/api/datahub/licenses/{lr['id']}/download", headers=buyer).status_code == 429
    with SessionLocal() as db:
        term = db.query(LicenseTerms).filter_by(license_id=lr["id"]).one()
        term.max_downloads, term.ends_at = 100, datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    assert client.get(f"/api/datahub/licenses/{lr['id']}/download", headers=buyer).status_code == 403

    client.delete(f"/api/keys/{key['id']}", headers=buyer)
    assert client.get("/api/v1/data/licenses", headers=kh).status_code == 401
    assert client.get("/api/v1/data/licenses", headers={"X-API-Key": "sk_live_faux"}).status_code == 401


def test_license_paid_twice_is_not_redistributed(client, monkeypatch):
    """Deux sessions de paiement réglées pour une même licence : une seule distribution, le doublon est signalé."""
    from app.core.config import get_settings
    from app.models_features import Payout

    monkeypatch.setattr(get_settings(), "bank_transfer_instructions", "IBAN DEMO")
    seller = register(client, "vendeur2@example.com", org="Réseau Sols 2", country="CI")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    ds, _ = _published_dataset(client, seller, root)
    buyer = register(client, "acheteur2@example.com", org="Agro IA 2", country="US")
    lr = client.post(f"/api/datahub/catalog/{ds['id']}/license", headers=buyer, json={"intended_use": "Modèle de fertilité"}).json()
    t = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "license_request" and t["ref_id"] == lr["id"]][0]
    client.post(f"/api/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True})
    ref = client.get("/api/datahub/contracts", headers=buyer).json()[0]["payment"]["reference"]

    first = client.post(f"/api/payments/{ref}/checkout", headers=buyer, json={"provider": "manual"}).json()
    assert first["status"] == "pending"
    second_ref = pay_license(client, buyer, lr["id"])  # change d'avis : paie au bac à sable
    assert second_ref != first["reference"]
    with SessionLocal() as db:
        n_payouts = db.query(Payout).count()
    assert n_payouts > 0

    # Le virement arrive quand même : il est encaissé mais ne redistribue pas.
    late = client.post(f"/api/admin/payments/{first['reference']}/mark-paid", headers=root, json={"note": "VIR-123"}).json()
    assert late["status"] == "succeeded" and "rembourser" in (late["failure_reason"] or "")
    with SessionLocal() as db:
        assert db.query(Payout).count() == n_payouts
    # Plus de nouvelle session pour une licence déjà payée.
    r = client.post(f"/api/payments/{first['reference']}/checkout", headers=buyer, json={"provider": "sandbox"})
    assert r.status_code == 409
