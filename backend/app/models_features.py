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


# --- F2 : score de fiabilité et étalonnage des pipelines ------------------------------
class Benchmark(Base):
    """Résultats d'un pipeline sur des échantillons de référence (témoins positifs et négatifs)."""

    __tablename__ = "benchmarks"
    id: Mapped[int] = mapped_column(primary_key=True)
    pipeline_key: Mapped[str] = mapped_column(String(120), index=True)
    pipeline_version: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    true_pos: Mapped[int] = mapped_column(Integer, default=0)
    false_neg: Mapped[int] = mapped_column(Integer, default=0)
    true_neg: Mapped[int] = mapped_column(Integer, default=0)
    false_pos: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F4 : messagerie multilingue (WhatsApp, SMS, voix) ------------------------------------
class MessageLog(Base):
    __tablename__ = "message_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    direction: Mapped[str] = mapped_column(String(3))  # in / out
    channel: Mapped[str] = mapped_column(String(20))
    phone: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(5))
    intent: Mapped[str | None] = mapped_column(String(40), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F5 : sélection pour la résistance aux maladies ------------------------------------------
class HealthEvent(Base):
    """Événement sanitaire d'un animal : malade, guéri, mort, ou exposé resté sain."""

    __tablename__ = "health_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id"), index=True)
    disease: Mapped[str] = mapped_column(String(200))
    outcome: Mapped[str] = mapped_column(String(20))  # sick, died, recovered, exposed_healthy
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
