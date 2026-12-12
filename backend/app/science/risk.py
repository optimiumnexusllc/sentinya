"""Score de risque sanitaire d'un site d'élevage (métier 2).

Le score (0-100) combine :
- les détections récentes (abondance, confiance, caractère réglementé) ;
- la tendance entre les deux dernières analyses ;
- le contexte du site (mortalité signalée, foyers proches, saison à risque).

Le résultat est une aide à la décision : une alerte sur une maladie à déclaration
obligatoire est toujours soumise à validation humaine (vétérinaire + laboratoire agréé).
"""
from __future__ import annotations

from dataclasses import dataclass, field

ORANGE_THRESHOLD = 35.0
RED_THRESHOLD = 65.0


@dataclass
class DetectionSignal:
    target: str
    relative_abundance: float
    confidence: float
    notifiable: bool
    analysis_rank: int  # 0 = analyse la plus récente, 1 = la précédente...


@dataclass
class RiskResult:
    score: float
    level: str
    drivers: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    requires_human: bool = False
    notifiable_targets: list[str] = field(default_factory=list)


def _level(score: float) -> str:
    if score >= RED_THRESHOLD:
        return "red"
    if score >= ORANGE_THRESHOLD:
        return "orange"
    return "green"


def compute_site_risk(signals: list[DetectionSignal], context: dict | None = None) -> RiskResult:
    context = context or {}
    drivers: list[str] = []
    score = 0.0

    latest = [s for s in signals if s.analysis_rank == 0]
    previous = {s.target: s for s in signals if s.analysis_rank == 1}
    notifiable = sorted({s.target for s in latest if s.notifiable and s.confidence >= 0.5})

    for s in latest:
        # Contribution bornée : abondance (log-like) x confiance, majorée si réglementé.
        weight = 45.0 if s.notifiable else 20.0
        contrib = weight * s.confidence * min(1.0, 0.25 + 5 * s.relative_abundance)
        score += contrib
        if contrib >= 5:
            drivers.append(f"{s.target} détecté (abondance {s.relative_abundance:.2%}, confiance {s.confidence:.0%})")
        prev = previous.get(s.target)
        if prev and s.relative_abundance > 2 * max(prev.relative_abundance, 1e-6):
            score += 10
            drivers.append(f"{s.target} en hausse nette par rapport à l'analyse précédente")

    if context.get("mortality_reported"):
        score += 15
        drivers.append("Mortalité anormale signalée par l'éleveur")
    if context.get("nearby_outbreak"):
        score += 15
        drivers.append("Foyer signalé à proximité")
    if context.get("season_risk") == "high":
        score += 5
        drivers.append("Période à risque (migrations, chaleur...)")

    score = round(min(100.0, score), 1)
    level = _level(score)
    if notifiable and level == "green":
        level = "orange"  # un agent réglementé ne reste jamais en vert

    recs: list[str] = []
    if level != "green":
        recs += [
            "Renforcer immédiatement la biosécurité (pédiluves, limitation des visites, nettoyage du matériel).",
            "Prévenir le vétérinaire sanitaire du site.",
            "Programmer un nouveau prélèvement de contrôle sous 48 à 72 heures.",
        ]
    if notifiable:
        recs.insert(
            0,
            "Agent réglementé suspecté : ne pas déplacer d'animaux, contacter le vétérinaire et suivre "
            "la procédure officielle de déclaration ; confirmation obligatoire par un laboratoire agréé.",
        )
    if level == "green":
        recs.append("Poursuivre le plan de surveillance habituel.")

    return RiskResult(
        score=score,
        level=level,
        drivers=drivers,
        recommendations=recs,
        requires_human=bool(notifiable) or level == "red",
        notifiable_targets=notifiable,
    )


def sampling_plan(species: str, site_type: str = "farm", head_count: int | None = None,
                  season_risk: str = "normal", nearby_outbreak: bool = False) -> dict:
    """Plan de prélèvement environnemental proposé par l'agent de planification."""
    base = {
        "poultry": {"matrices": ["eau d'abreuvement", "poussières / air (filtre)", "chiffonnettes de surface"], "per_week": 1},
        "shrimp": {"matrices": ["eau de bassin (filtration)", "sédiments"], "per_week": 2},
        "fish": {"matrices": ["eau de bassin ou de cage (filtration)", "biofilm"], "per_week": 1},
        "pig": {"matrices": ["fluides oraux (cordes)", "air (filtre)", "chiffonnettes"], "per_week": 1},
        "cattle": {"matrices": ["eau d'abreuvement", "chiffonnettes de surface"], "per_week": 0.5},
    }.get(species, {"matrices": ["eau", "chiffonnettes de surface"], "per_week": 1})

    freq = base["per_week"]
    if season_risk == "high":
        freq *= 2
    if nearby_outbreak:
        freq = max(freq * 2, 2)
    points = 3 if not head_count else max(2, min(8, head_count // 5000 + 2))
    return {
        "species": species,
        "site_type": site_type,
        "matrices": base["matrices"],
        "sampling_points": points,
        "samples_per_week": freq,
        "notes": [
            "Utiliser un kit par point, étiqueté par code-barres depuis l'application mobile.",
            "Conserver les filtres dans la solution de stabilisation fournie, à l'abri de la chaleur.",
            "Renseigner la mortalité et les signes cliniques à chaque prélèvement.",
        ],
    }
