"""Outils de sélection génétique pour petits élevages (métier 3).

- Matrice de parenté A à partir de la généalogie (méthode tabulaire de Henderson).
- Matrice de parenté génomique G (VanRaden, 2008) à partir de SNP codés 0/1/2.
- Valeurs génétiques simplifiées (indice phénotypique pondéré par l'héritabilité).
- Recommandations d'accouplement : maximiser la valeur attendue de la descendance
  tout en limitant la consanguinité.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class PedigreeAnimal:
    id: int
    sire_id: int | None
    dam_id: int | None


def _topological_order(animals: list[PedigreeAnimal]) -> list[PedigreeAnimal]:
    """Range les animaux pour que les parents précèdent toujours leurs descendants."""
    by_id = {a.id: a for a in animals}
    ordered: list[PedigreeAnimal] = []
    state: dict[int, int] = {}  # 0 = en cours, 1 = fait

    def visit(a: PedigreeAnimal) -> None:
        if state.get(a.id) == 1:
            return
        if state.get(a.id) == 0:
            raise ValueError(f"Cycle détecté dans la généalogie (animal {a.id})")
        state[a.id] = 0
        for p in (a.sire_id, a.dam_id):
            if p is not None and p in by_id:
                visit(by_id[p])
        state[a.id] = 1
        ordered.append(a)

    for a in animals:
        visit(a)
    return ordered


def relationship_matrix(animals: list[PedigreeAnimal]) -> tuple[list[int], np.ndarray]:
    """Matrice de parenté additive A. Coefficient de consanguinité F_i = A_ii - 1."""
    ordered = _topological_order(animals)
    ids = [a.id for a in ordered]
    idx = {aid: i for i, aid in enumerate(ids)}
    n = len(ids)
    A = np.zeros((n, n))
    for i, a in enumerate(ordered):
        s = idx.get(a.sire_id) if a.sire_id is not None else None
        d = idx.get(a.dam_id) if a.dam_id is not None else None
        for j in range(i):
            v = 0.0
            if s is not None:
                v += 0.5 * A[j, s]
            if d is not None:
                v += 0.5 * A[j, d]
            A[i, j] = A[j, i] = v
        A[i, i] = 1.0 + (0.5 * A[s, d] if s is not None and d is not None else 0.0)
    return ids, A


def inbreeding_coefficients(animals: list[PedigreeAnimal]) -> dict[int, float]:
    ids, A = relationship_matrix(animals)
    return {aid: round(float(A[i, i] - 1.0), 4) for i, aid in enumerate(ids)}


def genomic_relationship(genotypes: dict[int, list[int]]) -> tuple[list[int], np.ndarray]:
    """Matrice G de VanRaden (méthode 1). Les SNP doivent être codés 0/1/2, même longueur."""
    ids = list(genotypes)
    if not ids:
        return [], np.zeros((0, 0))
    M = np.array([genotypes[i] for i in ids], dtype=float)
    if M.ndim != 2:
        raise ValueError("Génotypes de longueurs différentes")
    p = M.mean(axis=0) / 2.0
    Z = M - 2 * p
    denom = 2 * np.sum(p * (1 - p))
    if denom == 0:
        raise ValueError("Aucun marqueur polymorphe")
    return ids, (Z @ Z.T) / denom


def estimated_breeding_values(phenotypes: dict[int, float], heritability: float) -> dict[int, float]:
    """Indice simple : h² x (performance - moyenne du troupeau)."""
    if not phenotypes:
        return {}
    mean = sum(phenotypes.values()) / len(phenotypes)
    return {aid: round(heritability * (v - mean), 4) for aid, v in phenotypes.items()}


def recommend_matings(
    sires: list[int],
    dams: list[int],
    ebv: dict[int, float],
    kinship: dict[tuple[int, int], float],
    max_kinship: float = 0.0625,
    penalty: float = 2.0,
    top: int = 10,
) -> list[dict]:
    """Classe les couples possibles. La consanguinité attendue du produit est égale à la
    parenté (coancestry) entre les deux parents."""
    scale = max((abs(v) for v in ebv.values()), default=1.0) or 1.0
    out = []
    for s in sires:
        for d in dams:
            # La parenté génomique peut être négative (moins apparentés que la moyenne) :
            # on la ramène à 0 pour ne pas favoriser artificiellement un couple.
            k = max(0.0, kinship.get((s, d), kinship.get((d, s), 0.0)))
            if k > max_kinship:
                continue
            expected = (ebv.get(s, 0.0) + ebv.get(d, 0.0)) / 2
            score = expected / scale - penalty * k
            out.append(
                {
                    "sire_id": s,
                    "dam_id": d,
                    "expected_offspring_value": round(expected, 4),
                    "expected_inbreeding": round(k, 4),
                    "score": round(score, 4),
                }
            )
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top]
