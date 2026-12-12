"""F9 — des tiers publient des pipelines et des agents, validés avant diffusion, rémunérés à l'usage."""
from tests.conftest import auth_headers, register

PIPE = {"item_type": "pipeline", "key": "kitmaker-amr", "name": "Résistances antibiotiques (kit X)", "kind": "amr",
        "version": "1.2.0", "description": "Détection des gènes de résistance sur amplicons du kit X, Nanopore.",
        "source_url": "https://github.com/kitmaker/amr-pipeline", "platforms": ["nanopore"],
        "price_per_run_usd": 4.0, "validation": {"true_pos": 48, "false_neg": 2, "true_neg": 49, "false_pos": 1}}


def test_marketplace_flow(client):
    pub = register(client, "kitmaker@example.com", org="Fabricant de kits")
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    lab = register(client, "lab-mkt@example.com", org="Labo client")

    bad = dict(PIPE, key="bad-one", source_url="http://exemple.com/pipe")
    assert client.post("/api/marketplace/publications", headers=pub, json=bad).status_code == 400
    agent_bad = {"item_type": "agent", "key": "agent-x", "name": "Agent X", "kind": "aquaculture", "version": "1.0.0",
                 "description": "Conseiller spécialisé en aquaculture de crevettes.", "tools": ["shell_exec"]}
    assert client.post("/api/marketplace/publications", headers=pub, json=agent_bad).status_code == 400
    agent_ok = dict(agent_bad, tools=["sampling_plan", "list_alerts"], instructions="Répondre pour les bassins de crevettes.")
    assert client.post("/api/marketplace/publications", headers=pub, json=agent_ok).status_code == 201

    p = client.post("/api/marketplace/publications", headers=pub, json=PIPE).json()
    assert p["status"] == "pending_review" and p["sensitivity"] == 0.96
    assert all(c["key"] != "kitmaker-amr" for c in client.get("/api/marketplace", headers=lab).json()["community"])
    assert client.post(f"/api/marketplace/{p['id']}/install", headers=lab).status_code == 404  # pas encore validé

    task = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "publication" and t["ref_id"] == p["id"]][0]
    client.post(f"/api/admin/reviews/{task['id']}/decide", headers=root, json={"approve": True})
    cat = client.get("/api/marketplace", headers=lab).json()
    assert len(cat["builtin"]) >= 5 and any(c["key"] == "kitmaker-amr" for c in cat["community"])

    s = client.post("/api/samples", headers=lab, json={"code": "M-1", "sample_type": "swab"}).json()
    assert client.post(f"/api/marketplace/{p['id']}/run", headers=lab, json={"sample_id": s["id"]}).status_code == 400
    client.post(f"/api/marketplace/{p['id']}/install", headers=lab)
    run = client.post(f"/api/marketplace/{p['id']}/run", headers=lab, json={"sample_id": s["id"]}).json()
    assert run["pipeline"] == "kitmaker-amr"
    a = client.get(f"/api/analyses/{run['analysis_id']}", headers=lab).json()
    assert a["status"] == "queued" and a["params"]["marketplace_publication_id"] == p["id"]
    mine = client.get("/api/marketplace/mine", headers=pub).json()
    stats = next(m for m in mine if m["key"] == "kitmaker-amr")
    assert stats["runs"] == 1 and stats["revenue_usd"] == 2.8  # 4 USD x 70 %
