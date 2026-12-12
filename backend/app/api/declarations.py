"""F7 — Déclarations officielles pré-remplies et signées par le vétérinaire."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, get_owned, org_scope, require_roles
from app.models import Role, User
from app.models_features import Declaration
from app.services.declarations import missing_fields, sign, to_text

router = APIRouter(prefix="/declarations", tags=["Déclarations officielles"])


class DeclarationUpdate(BaseModel):
    susceptible: int | None = Field(default=None, ge=0)
    cases: int | None = Field(default=None, ge=0)
    deaths: int | None = Field(default=None, ge=0)
    confirmatory_lab: str | None = None
    lab_reference: str | None = None
    remarks: str | None = None


def _out(d: Declaration) -> dict:
    return {"id": d.id, "alert_id": d.alert_id, "site_id": d.site_id, "status": d.status, "data": d.data,
            "missing_fields": missing_fields(d), "signature": d.signature, "signed_at": d.signed_at,
            "created_at": d.created_at}


@router.get("")
def list_declarations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(d) for d in db.scalars(select(Declaration).where(Declaration.org_id == org_scope(user))
                                        .order_by(Declaration.id.desc()))]


@router.patch("/{decl_id}")
def update(decl_id: int, body: DeclarationUpdate,
           user: User = Depends(require_roles(Role.VETERINARIAN, Role.OWNER, Role.ADMIN)), db: Session = Depends(get_db)):
    d = get_owned(db, Declaration, decl_id, user)
    if d.status != "draft":
        raise HTTPException(409, "Une déclaration signée ne peut plus être modifiée")
    if body.cases is not None and body.susceptible is not None and body.cases > body.susceptible:
        raise HTTPException(400, "Le nombre de cas dépasse l'effectif sensible")
    d.data = {**d.data, **body.model_dump(exclude_none=True)}
    audit(db, user, "update_declaration", "declaration", d.id)
    db.commit()
    return _out(d)


@router.post("/{decl_id}/sign")
def sign_declaration(decl_id: int, user: User = Depends(require_roles(Role.VETERINARIAN)), db: Session = Depends(get_db)):
    d = get_owned(db, Declaration, decl_id, user)
    if d.status != "draft":
        raise HTTPException(409, "Déjà signée")
    missing = missing_fields(d)
    if missing:
        raise HTTPException(400, "Champs à compléter avant signature : " + ", ".join(missing))
    signature = sign(d, user.id)
    audit(db, user, "sign_declaration", "declaration", d.id, signature=signature)
    db.commit()
    return _out(d)


@router.get("/{decl_id}/export", response_class=PlainTextResponse)
def export(decl_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return to_text(get_owned(db, Declaration, decl_id, user))
