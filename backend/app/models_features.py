"""Tables des fonctionnalités avancées de Sentinya (une section par fonctionnalité)."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models import utcnow


# --- F1 : agent embarqué hors ligne ------------------------------------------------
class EdgeDevice(Base):
    """Un poste de terrain (portable à côté d'un séquenceur) qui travaille hors ligne."""

    __tablename__ = "edge_devices"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    key_hash: Mapped[str] = mapped_column(String(128))
    records_synced: Mapped[int] = mapped_column(Integer, default=0)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EdgeRecord(Base):
    """Trace de chaque enregistrement synchronisé : garantit l'idempotence des envois."""

    __tablename__ = "edge_records"
    __table_args__ = (UniqueConstraint("device_id", "local_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("edge_devices.id"), index=True)
    local_id: Mapped[str] = mapped_column(String(80))
    sample_id: Mapped[int | None] = mapped_column(ForeignKey("samples.id"), nullable=True)
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True)
    offline_report: Mapped[str] = mapped_column(Text, default="")
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
