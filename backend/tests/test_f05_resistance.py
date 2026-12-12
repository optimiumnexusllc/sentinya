"""F5 — la surveillance nourrit la sélection : les reproducteurs dont la descendance résiste sont favorisés."""
from app.science.resistance import resistance_ebv, resistance_phenotypes, selection_index
from tests.conftest import register


def test_progeny_test_beats_individual():
    phen = resistance_phenotypes({10: ["exposed_healthy"], 11: ["exposed_healthy"], 12: ["exposed_healthy"],
                                  13: ["exposed_healthy"], 20: ["sick"], 21: ["died"], 22: ["sick"], 23: ["exposed_healthy"]})
    sire_of = {10: 1, 11: 1, 12: 1, 13: 1, 20: 2, 21: 2, 22: 2, 23: 2}
    res = resistance_ebv(phen, sire_of, 0.15)
    assert res[1]["method"] == "progeny_test" and res[1]["n_progeny"] == 4
    assert res[1]["ebv"] > 0 > res[2]["ebv"]
    assert 0 < res[1]["accuracy"] < 1


def test_selection_index_standardizes():
    idx = selection_index({"a": {1: 10.0, 2: 0.0}, "b": {1: 0.0, 2: 0.1}}, {"a": 1.0, "b": 1.0})
    assert abs(idx[1] - idx[2]) < 1e-6  # une unité d'écart-type vaut autant sur chaque caractère


def test_resistance_flow(client):
    h = register(client, "res@example.com", org="Élevage R")
    mk = lambda tag, sex, **kw: client.post("/api/breeding/animals", headers=h, json={  # noqa: E731
        "tag": tag, "species": "poultry", "sex": sex, **kw}).json()
    good, bad = mk("COQ-R", "M", traits={"ponte": 0}), mk("COQ-S", "M", traits={"ponte": 0})
    hens = [mk(f"POULE-{i}", "F", traits={"ponte": 200 + i}) for i in range(4)]
    for i in range(4):
        r = mk(f"FILLE-R{i}", "F", sire_id=good["id"], dam_id=hens[i]["id"], traits={"ponte": 210})
        s = mk(f"FILLE-S{i}", "F", sire_id=bad["id"], dam_id=hens[i]["id"], traits={"ponte": 215})
        client.post("/api/breeding/health-events", headers=h, json={"animal_id": r["id"], "disease": "Maladie X", "outcome": "exposed_healthy"})
        client.post("/api/breeding/health-events", headers=h, json={"animal_id": s["id"], "disease": "Maladie X", "outcome": "sick"})
    res = client.get("/api/breeding/resistance", headers=h, params={"disease": "Maladie X"}).json()
    sires = [r for r in res["ranking"] if r["method"] == "progeny_test"]
    assert sires[0]["tag"] == "COQ-R" and sires[-1]["tag"] == "COQ-S"
    plan = client.post("/api/breeding/index-matings", headers=h, json={
        "weights": {"resistance:Maladie X": 2.0, "ponte": 1.0}, "max_kinship": 0.0625}).json()
    assert plan["matings"][0]["sire_tag"] == "COQ-R"
    assert all(not (m["sire_tag"] == "COQ-R" and m["dam_tag"].startswith("FILLE-R")) for m in plan["matings"])
