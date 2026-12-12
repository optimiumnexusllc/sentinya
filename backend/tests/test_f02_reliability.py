"""F2 — chaque résultat porte un score de fiabilité expliqué et un certificat vérifiable."""
from app.science.reliability import BenchmarkStats, compute_reliability, sign_manifest, verify_manifest
from tests.conftest import auth_headers, register
from tests.test_science import make_fastq


def test_reliability_improves_with_calibration():
    qc = {"passed": True, "mean_quality": 20, "n_reads": 5000}
    det = [{"target": "X", "reads": 300, "confidence": 0.9}]
    raw = compute_reliability(qc, det, None, False)
    calibrated = compute_reliability(qc, det, BenchmarkStats(95, 5, 97, 3), True)
    assert calibrated.score > raw.score
    assert calibrated.grade in {"A", "B"} and raw.grade in {"C", "D"}
    assert any("Étalonner" in a for a in raw.advice)
    assert sum(f["max"] for f in raw.factors) == 100


def test_weak_evidence_is_flagged():
    r = compute_reliability({"passed": True, "mean_quality": 20}, [{"target": "Faible", "reads": 2, "confidence": 0.3}],
                            BenchmarkStats(50, 0, 50, 0), True)
    assert any("Faible" in a for a in r.advice)


def test_signature_detects_tampering():
    m = {"analysis_id": 1, "results": [{"target": "X", "confidence": 0.8}]}
    sig = sign_manifest(m, "secret")
    assert verify_manifest(m, sig, "secret")
    m["results"][0]["confidence"] = 0.99
    assert not verify_manifest(m, sig, "secret")


def test_certificate_end_to_end(client):
    h = register(client, "cert@example.com", org="Labo Cert")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    s = client.post("/api/samples", headers=h, json={"code": "C-1", "sample_type": "water"}).json()
    qc = client.post(f"/api/samples/{s['id']}/reads", headers=h,
                     files={"file": ("r.fastq", make_fastq(1500, 400), "text/plain")}).json()
    assert len(qc["result"]["input_sha256"]) == 64
    a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}).json()
    before = client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": "Cible Y", "reads": 400, "relative_abundance": 0.05, "confidence": 0.9}]}).json()
    score_before = before["result"]["reliability"]["score"]

    client.post("/api/admin/benchmarks", headers=root, json={
        "pipeline_key": "pathogen-panel", "pipeline_version": a["pipeline_version"],
        "true_pos": 96, "false_neg": 4, "true_neg": 98, "false_pos": 2})
    rel = client.get(f"/api/analyses/{a['id']}/reliability", headers=h).json()
    assert rel["score"] > score_before

    cert = client.get(f"/api/analyses/{a['id']}/certificate", headers=h).json()
    assert cert["manifest"]["input_sha256"] == qc["result"]["input_sha256"]
    assert cert["manifest"]["results"][0]["target"] == "Cible Y"
    ok = client.post("/api/certificates/verify", headers=h, json=cert).json()
    assert ok["valid"]
    cert["manifest"]["results"][0]["target"] = "Autre"
    assert not client.post("/api/certificates/verify", headers=h, json=cert).json()["valid"]
    assert client.post("/api/admin/benchmarks", headers=h, json={
        "pipeline_key": "x", "pipeline_version": "1", "true_pos": 1, "false_neg": 0, "true_neg": 1, "false_pos": 0}).status_code == 403


def test_signature_survives_javascript_round_trip():
    """Un navigateur relit 10.0 comme 10 : le certificat doit rester valide après ce passage."""
    m = {"reliability": {"factors": [{"points": 10.0, "max": 10}], "score": 86.9}, "results": [{"confidence": 1.0}]}
    sig = sign_manifest(m, "s")
    js_like = {"reliability": {"factors": [{"points": 10, "max": 10}], "score": 86.9}, "results": [{"confidence": 1}]}
    assert verify_manifest(js_like, sig, "s")
