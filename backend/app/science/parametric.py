"""F8 — Déclencheurs d'assurance paramétrique et score de biosécurité pour le financement.

Paramétrique : l'indemnisation est déclenchée par un indicateur objectif (le niveau de risque mesuré),
sans expertise sur place. Sentinya calcule le déclencheur et transmet la preuve ; l'assureur partenaire paie.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

RANK = {"green": 0, "orange": 1, "red": 2}


def daily_max_levels(snapshots: list[tuple[datetime, str]]) -> dict[date, str]:
    days: dict[date, str] = {}
    for at, level in snapshots:
        d = at.date()
        days[d] = max(days.get(d, level), level, key=lambda x: RANK[x])
    return days


def current_streak(snapshots: list[tuple[datetime, str]], trigger_level: str, today: date) -> tuple[int, date | None]:
    """Nombre de jours consécutifs, jusqu'à aujourd'hui inclus, au niveau de déclenchement ou au-dessus.
    Un jour sans mesure prolonge le dernier niveau connu (le risque ne disparaît pas faute de prélèvement)."""
    days = daily_max_levels(snapshots)
    if not days:
        return 0, None
    first = min(days)
    level = "green"
    series: list[tuple[date, str]] = []
    d = first
    while d <= today:
        level = days.get(d, level)
        series.append((d, level))
        d += timedelta(days=1)
    streak, start = 0, None
    for d, lvl in reversed(series):
        if RANK[lvl] >= RANK[trigger_level]:
            streak += 1
            start = d
        else:
            break
    return streak, start


def biosecurity_score(sampling_weeks_covered: float, alert_response_hours: list[float],
                      site_geo_ratio: float, mean_risk: float, consent_ratio: float) -> dict:
    """Score de 0 à 1000, utilisable par une banque ou une institution de microfinance (avec l'accord de l'éleveur)."""
    components = {
        "Régularité de la surveillance": round(350 * min(1.0, sampling_weeks_covered), 1),
        "Réactivité face aux alertes": round(250 * (1.0 if not alert_response_hours else
                                                     max(0.0, 1 - (sum(alert_response_hours) / len(alert_response_hours)) / 72)), 1),
        "Maîtrise du risque sanitaire": round(250 * max(0.0, 1 - mean_risk / 100), 1),
        "Qualité des données": round(100 * site_geo_ratio + 50 * consent_ratio, 1),
    }
    score = round(sum(components.values()))
    grade = "A" if score >= 800 else "B" if score >= 650 else "C" if score >= 500 else "D"
    return {"score": score, "grade": grade, "components": components}
