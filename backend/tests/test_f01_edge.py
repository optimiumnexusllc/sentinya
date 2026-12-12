"""F1 — l'agent de terrain analyse sans réseau, puis synchronise sans doublon."""
import importlib.util
from pathlib import Path

from tests.conftest import register
from tests.test_science import make_fastq

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sentinya_edge", ROOT / "edge" / "sentinya_edge.py")
edge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edge)


def test_offline_analysis_then_idempotent_sync(client, tmp_path):
    h = register(client, "edge@example.com", org="Terrain", country="CI")
    site = client.post("/api/surveillance/sites", headers=h, json={"name": "Ferme E", "species": "poultry"}).json()
    dev = client.post("/api/edge/devices", headers=h, json={"name": "Portable MinION 1"}).json()
    assert dev["device_key"].startswith("edge_")

    fastq = tmp_path / "run.fastq"
    fastq.write_bytes(make_fastq(1200, 500))
    cls = tmp_path / "class.tsv"
    cls.write_text("Influenza A virus (H5)\t90\nEscherichia coli\t4000\n")
    q = edge.LocalQueue(tmp_path / "queue.db")

    # 1. Analyse entièrement locale : aucun appel réseau.
    rec = edge.analyze(fastq, "poultry", {"code": "T-1", "sample_type": "air", "site_id": site["id"], "country": "CI"},
                       cls, queue=q)
    assert rec["qc"]["passed"] and rec["detections"][0]["notifiable"]
    assert rec["local_risk"]["level"] in {"orange", "red"}
    assert "Résultat provisoire" in rec["offline_report"]
    assert len(q.pending()) == 1

    def post(url, payload, headers):
        r = client.post(url.replace("http://test", ""), json=payload,
                        headers={"Authorization": headers["Authorization"], "X-Device-Key": headers["X-Device-Key"]})
        assert r.status_code == 200, r.text
        return r.json()

    token = h["Authorization"].split()[1]
    # 2. Mauvaise clé : refusé.
    bad = client.post("/api/edge/sync", headers={**h, "X-Device-Key": "edge_faux"}, json={"device_id": dev["id"], "records": []})
    assert bad.status_code == 401
    # 3. Synchronisation, puis renvoi du même lot : aucun doublon.
    res = edge.sync(q, "http://test", token, dev["id"], dev["device_key"], post=post)
    assert res["created"] == [rec["local_id"]]
    assert q.pending() == []
    again = post("http://test/api/edge/sync", {"device_id": dev["id"], "records": [
        {k: v for k, v in rec.items() if k != "local_risk"}]},
        {"Authorization": f"Bearer {token}", "X-Device-Key": dev["device_key"]})
    assert again["skipped"] == [rec["local_id"]] and again["created"] == []

    # 4. Le résultat de terrain alimente la surveillance centrale.
    alerts = client.get("/api/surveillance/alerts", headers=h).json()
    assert alerts and alerts[0]["notifiable"]
    devices = client.get("/api/edge/devices", headers=h).json()
    assert devices[0]["records_synced"] == 1
