"""F8 — l'indemnisation se déclenche sur un indicateur objectif, une seule fois par épisode."""
from datetime import date, datetime, timedelta, timezone

from app.core.db import SessionLocal
from app.models_features import RiskSnapshot
from app.science.parametric import biosecurity_score, current_streak
from tests.conftest import register


def test_streak_carries_forward_missing_days():
    today = date(2026, 12, 12)
    snaps = [(datetime(2026, 12, 8, tzinfo=timezone.utc), "green"), (datetime(2026, 12, 9, tzinfo=timezone.utc), "red"),
             (datetime(2026, 12, 11, tzinfo=timezone.utc), "red")]
    streak, start = current_streak(snaps, "red", today)
    assert streak == 4 and start == date(2026, 12, 9)
    assert current_streak(snaps, "red", today)[0] == current_streak(snaps, "orange", today)[0]


def test_biosecurity_score_range():
    good = biosecurity_score(1.0, [4.0], 1.0, 5.0, 1.0)
    bad = biosecurity_score(0.1, [70.0], 0.0, 80.0, 0.0)
    assert good["grade"] == "A" and bad["grade"] == "D" and 0 <= bad["score"] < good["score"] <= 1000


def test_parametric_trigger_once(client):
    h = register(client, "ins@example.com", org="Ferme Assurée")
    site = client.post("/api/surveillance/sites", headers=h, json={"name": "Bassin I", "species": "shrimp",
                                                                    "latitude": 10.1, "longitude": 106.3}).json()
    pol = client.post("/api/insurance/policies", headers=h, json={
        "site_id": site["id"], "insurer": "Assureur partenaire", "trigger_level": "red", "trigger_days": 3,
        "payout_usd": 2500, "premium_usd": 120}).json()
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        org_id = db.get(__import__("app.models", fromlist=["Site"]).Site, site["id"]).org_id
        for d in (3, 2, 1, 0):
            db.add(RiskSnapshot(org_id=org_id, site_id=site["id"], score=80, level="red", at=now - timedelta(days=d)))
        db.commit()
    pols = client.get("/api/insurance/policies", headers=h).json()
    assert pols[0]["current_streak_days"] >= 3 and pols[0]["progress"] == 1.0
    first = client.post("/api/insurance/evaluate", headers=h).json()
    assert first["triggered"][0]["payout_usd"] == 2500 and first["triggered"][0]["policy_id"] == pol["id"]
    assert client.post("/api/insurance/evaluate", headers=h).json()["triggered"] == []  # pas de double paiement
    assert len(client.get("/api/insurance/triggers", headers=h).json()) == 1
    score = client.get("/api/finance/score", headers=h).json()
    assert 0 <= score["score"] <= 1000 and set(score["components"]) >= {"Régularité de la surveillance"}
