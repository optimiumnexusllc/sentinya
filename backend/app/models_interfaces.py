"""Tables des interfaces : rapports partagés, terrain mobile, surveillance, portail de données, partenaires."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models import utcnow


# --- I1 : web laboratoire, partage des rapports -------------------------------------
class ShareLink(Base):
    """Lien de lecture seule vers le rapport d'une analyse ; seul le haché du jeton est conservé."""

    __tablename__ = "share_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    views: Mapped[int] = mapped_column(Integer, default=0)
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- I2 : application mobile terrain -----------------------------------------------
class FieldSubmission(Base):
    """Envoi depuis le mobile : la clé client rend la synchronisation idempotente."""

    __tablename__ = "field_submissions"
    __table_args__ = (UniqueConstraint("org_id", "client_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    client_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(30))  # sample, traits, observation
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SampleMedia(Base):
    """Photo d'un prélèvement prise sur le terrain."""

    __tablename__ = "sample_media"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    sample_id: Mapped[int] = mapped_column(ForeignKey("samples.id"), index=True)
    path: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(60))
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Kit(Base):
    """Kit de prélèvement identifié par code-barres (vendu par un partenaire ou par Sentinya)."""

    __tablename__ = "kits"
    id: Mapped[int] = mapped_column(primary_key=True)
    barcode: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    kit_type: Mapped[str] = mapped_column(String(40), default="water_filter")  # water_filter, air_sampler, swab, tissue
    partner_org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    sold_to_org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True, index=True)
    sample_id: Mapped[int | None] = mapped_column(ForeignKey("samples.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="available")  # available, sold, used
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- I4 : tableau de surveillance --------------------------------------------------
class AlertEvent(Base):
    """Chronologie d'une alerte : prise en charge, confirmation, clôture, commentaires."""

    __tablename__ = "alert_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(30))  # created, acknowledge, confirm, dismiss, close, comment
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# --- I5 : portail de données --------------------------------------------------------
class ApiKey(Base):
    """Clé d'accès programmatique d'une organisation (portail de données, partenaires)."""

    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    prefix: Mapped[str] = mapped_column(String(16), index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)  # data:read, partner:write
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DataAccess(Base):
    """Chaque téléchargement ou accès API à un jeu de données sous licence."""

    __tablename__ = "data_accesses"
    id: Mapped[int] = mapped_column(primary_key=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("license_requests.id"), index=True)
    buyer_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    channel: Mapped[str] = mapped_column(String(10))  # web, api
    api_key_id: Mapped[int | None] = mapped_column(ForeignKey("api_keys.id"), nullable=True)
    records: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LicenseTerms(Base):
    """Conditions du contrat une fois la licence accordée : durée et plafond de téléchargements."""

    __tablename__ = "license_terms"
    id: Mapped[int] = mapped_column(primary_key=True)
    license_id: Mapped[int] = mapped_column(ForeignKey("license_requests.id"), unique=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    max_downloads: Mapped[int] = mapped_column(Integer, default=50)


# --- I6 : portail partenaires --------------------------------------------------------
class PartnerProfile(Base):
    """Partenaire (fabricant de kits, distributeur, réseau de contributeurs) et sa marque blanche."""

    __tablename__ = "partner_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), unique=True)
    partner_type: Mapped[str] = mapped_column(String(30), default="distributor")  # kit_maker, distributor, contributor_network
    referral_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    commission_rate: Mapped[float] = mapped_column(Float, default=0.15)
    brand_name: Mapped[str] = mapped_column(String(80))
    brand_tagline: Mapped[str] = mapped_column(String(160), default="")
    primary_color: Mapped[str] = mapped_column(String(7), default="#2cf2c0")
    accent_color: Mapped[str] = mapped_column(String(7), default="#8b5cf6")
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    support_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending_review")  # pending_review, active, suspended
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Referral(Base):
    """Client apporté par un partenaire (un client n'a qu'un seul partenaire)."""

    __tablename__ = "referrals"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    client_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PartnerSale(Base):
    """Vente qui ouvre droit à commission : kit vendu, analyse lancée par un client apporté."""

    __tablename__ = "partner_sales"
    __table_args__ = (UniqueConstraint("partner_org_id", "kind", "ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    client_org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))  # kit, analysis, subscription
    ref: Mapped[str] = mapped_column(String(80))
    amount_usd: Mapped[float] = mapped_column(Float)
    commission_usd: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending, paid
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
