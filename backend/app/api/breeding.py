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
