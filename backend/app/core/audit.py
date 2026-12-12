from sqlalchemy.orm import Session

from app.models import AuditLog, User


def audit(db: Session, user: User | None, action: str, entity: str, entity_id: int | None = None, **detail) -> None:
    """Ajoute une ligne au journal d'audit (commit laissé à l'appelant)."""
    db.add(
        AuditLog(
            org_id=user.org_id if user else None,
            user_id=user.id if user else None,
            action=action,
            entity=entity,
            entity_id=entity_id,
            detail=detail,
        )
    )
