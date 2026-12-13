from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope, require_roles
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Organization, Role, User
from app.schemas import OrganizationOut, RegisterIn, TokenOut, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["Comptes"])

# Zones tarifaires par pays (A plein tarif, B intermédiaire, C réduit). À affiner commercialement.
ZONE_B = {"MA", "TN", "DZ", "EG", "ZA", "BR", "MX", "AR", "CO", "PE", "EC", "CL", "TH", "MY", "TR", "IN", "VN", "ID", "PH"}
ZONE_C = {"CI", "SN", "ML", "BF", "NE", "TG", "BJ", "GN", "CM", "CD", "CG", "GA", "TD", "MG", "RW", "BI", "KE", "UG",
          "TZ", "ET", "NG", "GH", "ZM", "ZW", "MZ", "MW", "BD", "PK", "NP", "HT"}


def pricing_zone(country: str) -> str:
    c = country.upper()
    return "C" if c in ZONE_C else "B" if c in ZONE_B else "A"


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Cette adresse est déjà utilisée")
    org = Organization(name=body.organization_name, kind=body.organization_kind, country=body.country.upper(),
                       pricing_zone=pricing_zone(body.country),
                       data_region="eu" if pricing_zone(body.country) == "A" else "local")
    db.add(org)
    db.flush()
    user = User(org_id=org.id, email=body.email.lower(), full_name=body.full_name, role=Role.OWNER,
                password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    if body.referral_code:
        from app.models_interfaces import Referral
        from app.services.partners import active_partner_by_code

        partner = active_partner_by_code(db, body.referral_code)
        if not partner:
            raise HTTPException(422, "Code partenaire inconnu ou inactif")
        db.add(Referral(partner_org_id=partner.org_id, client_org_id=org.id))
    audit(db, user, "register", "organization", org.id, referral=body.referral_code)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, org.id, user.role))


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if not user or not verify_password(form.password, user.password_hash) or not user.is_active:
        raise HTTPException(401, "Identifiants incorrects")
    audit(db, user, "login", "user", user.id)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.org_id, user.role))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.get("/organization", response_model=OrganizationOut)
def my_org(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.get(Organization, org_scope(user))


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(require_roles(*Role.ORG_ADMINS)), db: Session = Depends(get_db)):
    return list(db.scalars(select(User).where(User.org_id == org_scope(user))))


@router.post("/users", response_model=UserOut, status_code=201)
def invite_user(body: UserCreate, user: User = Depends(require_roles(*Role.ORG_ADMINS)),
                db: Session = Depends(get_db)):
    if body.role not in Role.ALL or body.role == Role.PLATFORM_ADMIN:
        raise HTTPException(400, "Rôle invalide")
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Cette adresse est déjà utilisée")
    new = User(org_id=org_scope(user), email=body.email.lower(), full_name=body.full_name, role=body.role,
               password_hash=hash_password(body.password))
    db.add(new)
    db.flush()
    audit(db, user, "create_user", "user", new.id, role=body.role)
    db.commit()
    return new
