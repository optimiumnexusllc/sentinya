"""Service de sélection : prépare les données d'un troupeau et appelle les outils génétiques."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Animal
from app.science.genetics import (
    PedigreeAnimal,
    estimated_breeding_values,
    genomic_relationship,
    inbreeding_coefficients,
    recommend_matings,
    relationship_matrix,
)


def herd(db: Session, org_id: int, species: str | None = None) -> list[Animal]:
    q = select(Animal).where(Animal.org_id == org_id)
    if species:
        q = q.where(Animal.species == species)
    return list(db.scalars(q))


def herd_inbreeding(animals: list[Animal]) -> dict[int, float]:
    return inbreeding_coefficients([PedigreeAnimal(a.id, a.sire_id, a.dam_id) for a in animals])


def kinship_map(animals: list[Animal], use_genomic: bool = True) -> tuple[dict[tuple[int, int], float], str]:
    """Parenté (coancestry) entre toutes les paires : génomique si possible, sinon généalogique."""
    kinship: dict[tuple[int, int], float] = {}
    method = "pedigree"
    genotyped = {a.id: a.genotype for a in animals if a.genotype}
    lengths = {len(g) for g in genotyped.values()}
    if use_genomic and len(genotyped) >= 2 and len(lengths) == 1:
        ids, G = genomic_relationship(genotyped)
        for i, a in enumerate(ids):
            for j, b in enumerate(ids):
                kinship[(a, b)] = float(G[i, j]) / 2  # parenté (coancestry) = G / 2
        method = "genomic"
    ped_ids, A = relationship_matrix([PedigreeAnimal(a.id, a.sire_id, a.dam_id) for a in animals])
    for i, a in enumerate(ped_ids):
        for j, b in enumerate(ped_ids):
            kinship.setdefault((a, b), float(A[i, j]) / 2)
    return kinship, method


def mating_plan(animals: list[Animal], trait: str, heritability: float, max_kinship: float,
                top: int, use_genomic: bool) -> dict:
    phen = {a.id: float(a.traits[trait]) for a in animals if trait in (a.traits or {})}
    ebv = estimated_breeding_values(phen, heritability)
    kinship, method = kinship_map(animals, use_genomic)

    sires = [a.id for a in animals if a.sex == "M"]
    dams = [a.id for a in animals if a.sex == "F"]
    plan = recommend_matings(sires, dams, ebv, kinship, max_kinship=max_kinship, top=top)
    tag = {a.id: a.tag for a in animals}
    for p in plan:
        p["sire_tag"] = tag[p["sire_id"]]
        p["dam_tag"] = tag[p["dam_id"]]
    return {
        "trait": trait,
        "method": method,
        "n_animals_with_trait": len(phen),
        "ebv": {tag[k]: v for k, v in ebv.items()},
        "matings": plan,
    }
