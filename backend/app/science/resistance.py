"""F5 — Sélection pour la résistance aux maladies, nourrie par les données de surveillance.

Phénotype binaire par animal exposé : 1 = resté sain, 0 = malade ou mort.
- Valeur génétique individuelle : h² x (phénotype - moyenne des exposés).
- Mâles avec descendance : test sur descendance (méthode des demi-frères), bien plus précis :
  b = n·h²/4 / (1 + (n-1)·h²/4), valeur = 2·b·(moyenne des descendants - moyenne des exposés).
- Index de sélection multi-caractères : somme pondérée des valeurs standardisées.
"""
from __future__ import annotations

import statistics


def resistance_phenotypes(outcomes: dict[int, list[str]]) -> dict[int, float]:
    """Un animal est résistant (1) s'il a été exposé sans tomber malade ni mourir."""
    out = {}
    for aid, evts in outcomes.items():
        if not evts:
            continue
        out[aid] = 0.0 if any(e in ("sick", "died", "recovered") for e in evts) else 1.0
    return out


def resistance_ebv(phen: dict[int, float], sire_of: dict[int, int | None], h2: float = 0.15) -> dict[int, dict]:
    if not phen:
        return {}
    mean = sum(phen.values()) / len(phen)
    res: dict[int, dict] = {aid: {"ebv": round(h2 * (p - mean), 4), "method": "individual", "n_progeny": 0,
                                  "accuracy": round(h2 ** 0.5, 2)} for aid, p in phen.items()}
    progeny: dict[int, list[float]] = {}
    for aid, p in phen.items():
        s = sire_of.get(aid)
        if s is not None:
            progeny.setdefault(s, []).append(p)
    for sire, vals in progeny.items():
        n = len(vals)
        b = (n * h2 / 4) / (1 + (n - 1) * h2 / 4)
        ebv = 2 * b * (sum(vals) / n - mean)
        k = (4 - h2) / h2
        acc = round((n / (n + k)) ** 0.5, 2)  # précision classique d'un test sur descendance
        own = res.get(sire)
        if own is None or n >= 2:
            res[sire] = {"ebv": round(ebv, 4), "method": "progeny_test", "n_progeny": n, "accuracy": min(0.95, acc)}
    return res


def selection_index(ebvs: dict[str, dict[int, float]], weights: dict[str, float]) -> dict[int, float]:
    """Index = somme des poids x valeurs standardisées (écart-type de chaque caractère)."""
    index: dict[int, float] = {}
    for trait, w in weights.items():
        vals = ebvs.get(trait, {})
        if not vals:
            continue
        sd = statistics.pstdev(vals.values()) or 1.0
        for aid, v in vals.items():
            index[aid] = index.get(aid, 0.0) + w * v / sd
    return {k: round(v, 4) for k, v in index.items()}
