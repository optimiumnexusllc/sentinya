"""I4 — tableau de surveillance : vue d'ensemble, carte, gestion des alertes avec rôles et chronologie."""
from tests.conftest import auth_headers, register
from tests.test_science import make_fastq


def _alert(client, h, site_id, target):
    s = client.post("/api/samples", headers=h, json={"code": f"S-{target[:4]}", "sample_type": "air", "site_id": site_id}).json()
    client.post(f"/api/samples/{s['id']}/reads", headers=h, files={"file": ("r.fastq", make_fastq(1500, 400), "text/plain")})
    a = client.post("/api/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}).json()
    client.post(f"/api/analyses/{a['id']}/results", headers=h, json={"detections": [
        {"target": target, "reads": 300, "relative_abundance": 0.02, "confidence": 0.85, "notifiable": True}]})
    return [x for x in client.get("/api/surveillance/alerts", headers=h).json() if x["site_id"] == site_id][0]


def test_overview_and_alert_workflow_with_roles(client):
    owner = register(client, "surv@example.com", org="Groupement Surveillance", country="CI")
    for email, role in (("veto@example.com", "veterinarian"), ("ouvrier@example.com", "farmer"),
                        ("lecteur@example.com", "viewer")):
        client.post("/api/auth/users", headers=owner, json={"email": email, "full_name": email.split("@")[0],
                                                             "role": role, "password": "Password123!"})
    vet = auth_headers(client, "veto@example.com", "Password123!")
    farmer = auth_headers(client, "ouvrier@example.com", "Password123!")
    viewer = auth_headers(client, "lecteur@example.com", "Password123!")
    site = client.post("/api/surveillance/sites", headers=owner, json={
        "name": "Élevage Nord", "species": "poultry", "latitude": 9.45, "longitude": -5.63, "country": "CI"}).json()
    alert = _alert(client, owner, site["id"], "Influenza A virus (H5)")
    assert alert["notifiable"] and alert["status"] == "pending_review"

    ov = client.get("/api/surveillance/overview", headers=owner).json()
    s0 = [s for s in ov["sites"] if s["id"] == site["id"]][0]
    assert s0["detections"][0]["notifiable"] and s0["open_alerts"] == 1 and s0["history"]
    assert ov["kpis"]["notifiable_open"] == 1 and ov["kpis"]["alerts_to_review"] == 1

    act = lambda h, a, note="": client.post(f"/api/surveillance/alerts/{alert['id']}/actions", headers=h,
                                           json={"action": a, "note": note})
    assert act(viewer, "acknowledge").status_code == 403
    assert act(farmer, "acknowledge", "Je passe sur place").json()["status"] == "acknowledged"
    assert act(farmer, "confirm").status_code == 403
    assert act(owner, "confirm").status_code == 403          # réglementé : vétérinaire seulement
    assert act(owner, "dismiss").status_code == 422          # motif obligatoire
    r = act(vet, "confirm", "Signes cliniques compatibles")
    assert r.json()["status"] == "confirmed"
    assert [e["action"] for e in r.json()["timeline"]] == ["created", "acknowledge", "confirm"]
    assert act(vet, "confirm").status_code == 409
    assert act(farmer, "comment", "Prélèvements de confirmation envoyés").status_code == 200
    assert act(owner, "close", "Foyer maîtrisé").json()["status"] == "closed"

    decls = client.get("/api/declarations", headers=owner).json()
    assert any(d["alert_id"] == alert["id"] for d in decls)
    tasks = client.get("/api/admin/reviews", headers=owner).json()
    assert not any(t["kind"] == "alert" and t["ref_id"] == alert["id"] and t["status"] == "open" for t in tasks)
    tl = client.get(f"/api/surveillance/alerts/{alert['id']}/timeline", headers=owner).json()
    assert [e["label"] for e in tl][-2:] == ["Commentaire", "Clôturée"] and tl[1]["user"] == "ouvrier"

    other = register(client, "espion@example.com", org="Autre organisation")
    assert client.post(f"/api/surveillance/alerts/{alert['id']}/actions", headers=other,
                       json={"action": "comment", "note": "x"}).status_code == 404
