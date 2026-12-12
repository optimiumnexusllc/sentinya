"""F10 — les données restent dans leur région ; seules des statistiques agrégées et signées circulent."""
import time

from app.api import federation as fed
from app.core.config import get_settings
from app.science.federation import k_anonymize, merge, sign, verify
from tests.conftest import auth_headers, register


def test_signature_and_replay():
    body = {"query": "detection_counts", "days": 30, "target": None}
    sig, ts = sign(body, "k")
    assert verify(body, sig, ts, "k")
    assert not verify(body, sig, ts, "autre")
    assert not verify(body, sig, ts - 3600, "k")  # rejeu d'une vieille requête
    assert not verify({**body, "days": 31}, sig, ts, "k")


def test_k_anonymity_and_merge():
    rows, suppressed = k_anonymize({("CI", "X"): {1, 2, 3}, ("CI", "Y"): {1}})
    assert rows == [{"key": ["CI", "X"], "count": 3}] and suppressed == 1
    m = merge([{"node_id": "a", "rows": rows}, {"node_id": "b", "rows": [{"key": ["CI", "X"], "count": 4}]}])
    assert m["rows"][0]["count"] == 7 and m["nodes"] == ["a", "b"]


def test_residency_enforced(client):
    s = get_settings()
    h = register(client, "sov@example.com", org="Institut national", country="SN")  # zone C : données « local »
    s.enforce_residency, s.node_region = True, "eu"
    try:
        r = client.post("/api/samples", headers=h, json={"code": "SOV-1", "sample_type": "water"})
        assert r.status_code == 451 and "local" in r.json()["detail"]
    finally:
        s.enforce_residency, s.node_region = False, "any"
    assert client.post("/api/samples", headers=h, json={"code": "SOV-1", "sample_type": "water"}).status_code == 201


def test_federated_fanout(client, monkeypatch):
    s = get_settings()
    s.federation_secret = "fed-secret"
    try:
        root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
        body = {"query": "sample_counts", "days": 365, "target": None}
        sig, ts = sign(body, "fed-secret")
        ok = client.post("/api/federation/query", json=body,
                         headers={"X-Federation-Signature": sig, "X-Federation-Timestamp": str(ts)})
        assert ok.status_code == 200 and all(r["count"] >= 3 for r in ok.json()["rows"])
        bad = client.post("/api/federation/query", json=body,
                          headers={"X-Federation-Signature": "0" * 64, "X-Federation-Timestamp": str(int(time.time()))})
        assert bad.status_code == 401

        client.post("/api/federation/nodes", headers=root, json={"name": "Nœud Kenya", "region": "ke", "url": "https://ke.example"})
        client.post("/api/federation/nodes", headers=root, json={"name": "Nœud hors ligne", "region": "ng", "url": "https://ng.example"})

        def fake_post(url, json_body, headers):
            assert verify(json_body, headers["X-Federation-Signature"], int(headers["X-Federation-Timestamp"]), "fed-secret")
            if "ng." in url:
                raise ConnectionError("injoignable")
            return {"node_id": "ke-1", "rows": [{"key": ["KE", "water"], "count": 12}], "suppressed": 2}

        monkeypatch.setattr(fed, "_post", fake_post)
        out = client.post("/api/federation/fanout", headers=root, json=body).json()
        assert ["KE", "water"] in [r["key"] for r in out["rows"]]
        assert "ke-1" in out["nodes"] and out["errors"][0]["node"] == "Nœud hors ligne"
        user = register(client, "fed-user@example.com", org="Client X")
        assert client.post("/api/federation/fanout", headers=user, json=body).status_code == 403
    finally:
        s.federation_secret = None
