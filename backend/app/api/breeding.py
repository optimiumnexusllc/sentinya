from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import Animal, Role, User
from app.schemas import AnimalIn, AnimalOut, MatingRequest
from app.services.breeding import herd, herd_inbreeding, mating_plan

router = APIRouter(prefix="/breeding", tags=["Sélection génétique"])
WRITERS = (Role.OWNER, Role.ADMIN, Role.FARMER, Role.VETERINARIAN, Role.SCIENTIST)


@router.post("/animals", response_model=AnimalOut, status_code=201)
def create_animal(body: AnimalIn, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    for parent_id, sex in ((body.sire_id, "M"), (body.dam_id, "F")):
        if parent_id is not None:
            parent = get_owned(db, Animal, parent_id, user)
            if parent.sex != sex:
                raise HTTPException(400, f"Le parent {parent.tag} n'a pas le bon sexe")
    a = Animal(org_id=org_id, **body.model_dump())
    db.add(a)
    db.flush()
    audit(db, user, "create_animal", "animal", a.id, tag=a.tag)
    db.commit()
    return a


@router.get("/animals", response_model=list[AnimalOut])
def list_animals(species: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return herd(db, org_scope(user), species)


@router.patch("/animals/{animal_id}/traits", response_model=AnimalOut)
def record_traits(animal_id: int, traits: dict[str, float], user: User = Depends(require_roles(*WRITERS)),
                  db: Session = Depends(get_db)):
    a = get_owned(db, Animal, animal_id, user)
    a.traits = {**(a.traits or {}), **traits}
    audit(db, user, "record_traits", "animal", a.id, **traits)
    db.commit()
    return a


@router.get("/inbreeding")
def inbreeding(species: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    animals = herd(db, org_scope(user), species)
    coeffs = herd_inbreeding(animals)
    tag = {a.id: a.tag for a in animals}
    values = list(coeffs.values())
    return {
        "mean_inbreeding": round(sum(values) / len(values), 4) if values else 0.0,
        "animals": [{"id": k, "tag": tag[k], "inbreeding": v} for k, v in sorted(coeffs.items(), key=lambda kv: -kv[1])],
    }


@router.post("/matings")
def matings(body: MatingRequest, species: str | None = None, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    animals = herd(db, org_scope(user), species)
    if not any(a.sex == "M" for a in animals) or not any(a.sex == "F" for a in animals):
        raise HTTPException(400, "Il faut au moins un mâle et une femelle")
    return mating_plan(animals, body.trait, body.heritability, body.max_kinship, body.top, body.use_genomic)


# --- F5 : résistance aux maladies et index multi-caractères ---------------------------------
from pydantic import BaseModel, Field  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.models import Detection, Site  # noqa: E402
from app.models_features import HealthEvent  # noqa: E402
from app.science.genetics import estimated_breeding_values, recommend_matings  # noqa: E402
from app.science.resistance import resistance_ebv, resistance_phenotypes, selection_index  # noqa: E402
from app.services.breeding import kinship_map  # noqa: E402


class HealthEventIn(BaseModel):
    animal_id: int
    disease: str
    outcome: str = Field(pattern="^(sick|died|recovered|exposed_healthy)$")
    site_id: int | None = None


class IndexMatingIn(BaseModel):
    weights: dict[str, float]  # ex. {"poids_6m": 1.0, "resistance:Maladie X": 2.0}
    heritability: dict[str, float] = {}
    max_kinship: float = Field(default=0.0625, ge=0, le=0.5)
    top: int = Field(default=10, ge=1, le=100)


def _resistance(db: Session, org_id: int, disease: str, animals, h2: float) -> dict[int, dict]:
    outcomes: dict[int, list[str]] = {}
    for e in db.scalars(select(HealthEvent).where(HealthEvent.org_id == org_id, HealthEvent.disease == disease)):
        outcomes.setdefault(e.animal_id, []).append(e.outcome)
    return resistance_ebv(resistance_phenotypes(outcomes), {a.id: a.sire_id for a in animals}, h2)


@router.post("/health-events", status_code=201)
def add_health_event(body: HealthEventIn, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    get_owned(db, Animal, body.animal_id, user)
    e = HealthEvent(org_id=org_scope(user), **body.model_dump())
    db.add(e)
    db.flush()
    audit(db, user, "health_event", "animal", body.animal_id, disease=body.disease, outcome=body.outcome)
    db.commit()
    return {"id": e.id}


@router.get("/resistance")
def resistance(disease: str, heritability: float = 0.15, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    org_id = org_scope(user)
    animals = herd(db, org_id)
    res = _resistance(db, org_id, disease, animals, heritability)
    pressure = db.scalar(select(func.count()).select_from(Detection).join(Site, Site.id == Detection.site_id)
                         .where(Site.org_id == org_id, Detection.target == disease)) or 0
    tag = {a.id: a.tag for a in animals}
    ranking = sorted(({"animal_id": k, "tag": tag.get(k), **v} for k, v in res.items()), key=lambda r: -r["ebv"])
    return {"disease": disease, "surveillance_detections": pressure, "n_animals_with_records": len(res),
            "ranking": ranking}


@router.post("/index-matings")
def index_matings(body: IndexMatingIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org_id = org_scope(user)
    animals = herd(db, org_id)
    ebvs: dict[str, dict[int, float]] = {}
    for trait in body.weights:
        h2 = body.heritability.get(trait, 0.15 if trait.startswith("resistance:") else 0.3)
        if trait.startswith("resistance:"):
            ebvs[trait] = {k: v["ebv"] for k, v in _resistance(db, org_id, trait.split(":", 1)[1], animals, h2).items()}
        else:
            ebvs[trait] = estimated_breeding_values(
                {a.id: float(a.traits[trait]) for a in animals if trait in (a.traits or {})}, h2)
    index = selection_index(ebvs, body.weights)
    kin, _ = kinship_map(animals, True)
    sires = [a.id for a in animals if a.sex == "M"]
    dams = [a.id for a in animals if a.sex == "F"]
    plan = recommend_matings(sires, dams, index, kin, max_kinship=body.max_kinship, top=body.top)
    tag = {a.id: a.tag for a in animals}
    for p in plan:
        p["sire_tag"], p["dam_tag"] = tag[p["sire_id"]], tag[p["dam_id"]]
    return {"weights": body.weights, "index": {tag[k]: v for k, v in index.items()}, "matings": plan}
