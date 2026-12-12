from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import decode_token
from app.models import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Utilisateur inactif")
    return user


def require_roles(*roles: str):
    allowed = set(roles)

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role == Role.PLATFORM_ADMIN or user.role in allowed:
            return user
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")

    return checker


def require_platform_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.PLATFORM_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Réservé à l'équipe Sentinya")
    return user


def org_scope(user: User) -> int:
    """Organisation de l'utilisateur ; refuse les comptes sans organisation sur les routes client."""
    if user.org_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ce compte n'est rattaché à aucune organisation")
    return user.org_id


def get_owned(db: Session, model, obj_id: int, user: User):
    """Charge un objet en vérifiant qu'il appartient à l'organisation de l'utilisateur."""
    obj = db.get(model, obj_id)
    if obj is None or (user.role != Role.PLATFORM_ADMIN and getattr(obj, "org_id", None) != user.org_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Introuvable")
    return obj


def residency_guard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """F10 — refuse d'écrire des données sur un nœud qui ne correspond pas à la région de l'organisation."""
    from app.core.config import get_settings
    from app.models import Organization

    s = get_settings()
    if not s.enforce_residency or user.org_id is None:
        return user
    org = db.get(Organization, user.org_id)
    if org and org.data_region not in ("any", s.node_region):
        raise HTTPException(451, f"Les données de cette organisation doivent être hébergées dans la région "
                                 f"« {org.data_region} » ; ce nœud sert « {s.node_region} ».")
    return user
