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


# --- F6 : passeport de données et partage des revenus --------------------------------------
class PassportEvent(Base):
    """Maillon d'une chaîne de hachage : chaque étape de la vie d'un échantillon est scellée."""

    __tablename__ = "passport_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("samples.id"), index=True)
    event: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Payout(Base):
    """Part des revenus d'une licence reversée à un contributeur (organisation ou collecteur)."""

    __tablename__ = "payouts"
    id: Mapped[int] = mapped_column(primary_key=True)
    license_request_id: Mapped[int] = mapped_column(ForeignKey("license_requests.id"), index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    beneficiary_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    collector: Mapped[str | None] = mapped_column(String(40), nullable=True)  # numéro mobile money du collecteur
    n_samples: Mapped[int] = mapped_column(Integer)
    amount_usd: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(20), default="mobile_money")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, paid
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F7 : déclarations officielles pré-remplies ----------------------------------------------
class Declaration(Base):
    __tablename__ = "declarations"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), unique=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft, signed
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    signed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    signature: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F8 : assurance paramétrique et financement ---------------------------------------------
class RiskSnapshot(Base):
    """Historique du niveau de risque de chaque site (base des déclencheurs d'assurance)."""

    __tablename__ = "risk_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"), index=True)
    score: Mapped[float] = mapped_column(Float)
    level: Mapped[str] = mapped_column(String(10))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class InsurancePolicy(Base):
    __tablename__ = "insurance_policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id"))
    insurer: Mapped[str] = mapped_column(String(200))
    trigger_level: Mapped[str] = mapped_column(String(10), default="red")  # orange ou red
    trigger_days: Mapped[int] = mapped_column(Integer, default=3)
    payout_usd: Mapped[float] = mapped_column(Float)
    premium_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class InsuranceTrigger(Base):
    __tablename__ = "insurance_triggers"
    id: Mapped[int] = mapped_column(primary_key=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("insurance_policies.id"), index=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    streak_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    days: Mapped[int] = mapped_column(Integer)
    payout_usd: Mapped[float] = mapped_column(Float)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="sent_to_insurer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F9 : place de marché de pipelines et d'agents ------------------------------------------
class Publication(Base):
    """Pipeline ou agent publié par un laboratoire ou un fabricant de kits, validé avant diffusion."""

    __tablename__ = "publications"
    id: Mapped[int] = mapped_column(primary_key=True)
    publisher_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    item_type: Mapped[str] = mapped_column(String(20))  # pipeline, agent
    key: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(40))  # type d'analyse (pipeline) ou domaine (agent)
    version: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    platforms: Mapped[list] = mapped_column(JSON, default=list)
    tools: Mapped[list] = mapped_column(JSON, default=list)  # agents : outils autorisés
    instructions: Mapped[str] = mapped_column(Text, default="")  # agents : consignes
    price_per_run_usd: Mapped[float] = mapped_column(Float, default=0.0)
    publisher_share: Mapped[float] = mapped_column(Float, default=0.7)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending_review")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Installation(Base):
    __tablename__ = "installations"
    __table_args__ = (UniqueConstraint("org_id", "publication_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    publication_id: Mapped[int] = mapped_column(ForeignKey("publications.id"), index=True)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- F10 : déploiement souverain et fédéré --------------------------------------------------
class FederatedNode(Base):
    __tablename__ = "federated_nodes"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(300))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
