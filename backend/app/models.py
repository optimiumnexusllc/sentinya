"""Modèle de données de Sentinya.

Toutes les entités métier portent un ``org_id`` : chaque organisation cliente est isolée.
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role:
    PLATFORM_ADMIN = "platform_admin"  # équipe Sentinya (console d'administration)
    OWNER = "owner"
    ADMIN = "admin"
    SCIENTIST = "scientist"
    VETERINARIAN = "veterinarian"
    FARMER = "farmer"
    VIEWER = "viewer"

    ALL = {PLATFORM_ADMIN, OWNER, ADMIN, SCIENTIST, VETERINARIAN, FARMER, VIEWER}
    ORG_ADMINS = {OWNER, ADMIN}
    REVIEWERS = {OWNER, ADMIN, VETERINARIAN, SCIENTIST}


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(2), default="FR")
    kind: Mapped[str] = mapped_column(String(40), default="laboratory")  # laboratory, farm, cooperative, public_health, company
    pricing_zone: Mapped[str] = mapped_column(String(1), default="A")  # A plein tarif, B intermédiaire, C réduit
    data_region: Mapped[str] = mapped_column(String(20), default="eu")  # lieu d'hébergement des données
    plan: Mapped[str] = mapped_column(String(30), default="starter")
    analysis_credits: Mapped[int] = mapped_column(Integer, default=20)
    # F3 : l'organisation accepte de partager des signaux anonymisés avec le réseau One Health.
    share_signals: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users: Mapped[list["User"]] = relationship(back_populates="organization")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(30), default=Role.SCIENTIST)
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)  # F4 : format E.164
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organization: Mapped[Organization | None] = relationship(back_populates="users")


class Site(Base):
    """Un élevage, un bassin, une parcelle ou un point de prélèvement environnemental."""

    __tablename__ = "sites"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    site_type: Mapped[str] = mapped_column(String(40), default="farm")  # farm, pond, field, environment, lab
    species: Mapped[str] = mapped_column(String(60), default="poultry")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    country: Mapped[str] = mapped_column(String(2), default="FR")
    context: Mapped[dict] = mapped_column(JSON, default=dict)  # densité, mortalité signalée, foyers proches...
    risk_level: Mapped[str] = mapped_column(String(10), default="green")
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Sample(Base):
    __tablename__ = "samples"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(80), index=True)
    sample_type: Mapped[str] = mapped_column(String(40))  # water, air, soil, tissue, blood, swab, feather, leaf
    host_species: Mapped[str | None] = mapped_column(String(120), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    platform: Mapped[str] = mapped_column(String(40), default="nanopore")  # nanopore, illumina, sanger
    # Conformité : sans consentement explicite, l'échantillon n'entre jamais dans la place de marché.
    consent_data_sharing: Mapped[bool] = mapped_column(Boolean, default=False)
    access_permit_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)  # Nagoya / APA
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    raw_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="registered")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("samples.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # qc, pathogen_panel, barcoding, metagenomics_16s, genotyping
    pipeline: Mapped[str] = mapped_column(String(120))
    pipeline_version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    status: Mapped[str] = mapped_column(String(30), default="queued")  # queued, running, needs_review, completed, failed
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    report: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Detection(Base):
    """Un organisme ou marqueur détecté par une analyse (sortie de pipeline)."""

    __tablename__ = "detections"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), index=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True, index=True)
    target: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="pathogen")  # pathogen, amr_gene, species
    reads: Mapped[int] = mapped_column(Integer, default=0)
    relative_abundance: Mapped[float] = mapped_column(Float, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    notifiable: Mapped[bool] = mapped_column(Boolean, default=False)  # maladie à déclaration obligatoire
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id"), nullable=True)
    level: Mapped[str] = mapped_column(String(10))  # green, orange, red
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(Text, default="")
    recommendations: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="pending_review")  # pending_review, confirmed, dismissed
    requires_human: Mapped[bool] = mapped_column(Boolean, default=True)
    notifiable: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Animal(Base):
    __tablename__ = "animals"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    tag: Mapped[str] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(String(60))
    breed: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sex: Mapped[str] = mapped_column(String(1))  # M / F
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)
    dam_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"), nullable=True)
    birth_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    traits: Mapped[dict] = mapped_column(JSON, default=dict)  # ex. {"weight_6m": 31.2}
    genotype: Mapped[list | None] = mapped_column(JSON, nullable=True)  # SNP codés 0/1/2
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Dataset(Base):
    """Jeu de données de la place de marché (métier 1)."""

    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)  # organisation qui le constitue
    name: Mapped[str] = mapped_column(String(200))
    niche: Mapped[str] = mapped_column(String(80))  # soil_microbiome_eu, marine_species, medicinal_plants...
    description: Mapped[str] = mapped_column(Text, default="")
    sample_ids: Mapped[list] = mapped_column(JSON, default=list)
    excluded: Mapped[list] = mapped_column(JSON, default=list)  # échantillons écartés + raison
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    license_type: Mapped[str] = mapped_column(String(40), default="non_exclusive")
    price_usd: Mapped[float] = mapped_column(Float, default=0.0)
    contributor_revenue_share: Mapped[float] = mapped_column(Float, default=0.3)
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, pending_review, published, withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LicenseRequest(Base):
    __tablename__ = "license_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    buyer_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"))
    intended_use: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="pending_review")  # pending_review, approved, rejected
    price_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReviewTask(Base):
    """File de validation humaine (console d'administration)."""

    __tablename__ = "review_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))  # alert, analysis, dataset_publish, license_request
    ref_id: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    scope: Mapped[str] = mapped_column(String(20), default="org")  # org (client) ou platform (équipe Sentinya)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open, approved, rejected
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    agent: Mapped[str] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)
    mode: Mapped[str] = mapped_column(String(20), default="offline")  # offline, llm
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
