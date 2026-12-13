"""Paiements : encaissements, événements reçus des passerelles, comptes et virements de versement."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models import utcnow


class PaymentSettings(Base):
    """Réglages modifiables depuis la console (une seule ligne). Aucun secret ici : ils restent dans l'environnement."""

    __tablename__ = "payment_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    disabled_providers: Mapped[list] = mapped_column(JSON, default=list)
    routing: Mapped[list] = mapped_column(JSON, default=list)  # règles {country, currency, providers:[...]}
    fx_rates: Mapped[dict] = mapped_column(JSON, default=dict)  # 1 USD = x devise
    credit_packs: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Payment(Base):
    """Un encaissement : achat de crédits, licence de données, etc."""

    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # pay_… : notre référence
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # credits, license
    ref_id: Mapped[str | None] = mapped_column(String(60), nullable=True)  # pack ou licence concernée
    description: Mapped[str] = mapped_column(String(200))
    amount_usd: Mapped[float] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    amount: Mapped[int | None] = mapped_column(Integer, nullable=True)  # en unités mineures de la devise choisie
    provider: Mapped[str | None] = mapped_column(String(20), nullable=True)
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    checkout_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open, pending, succeeded, failed, expired, cancelled
    failure_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    fulfilled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PaymentEvent(Base):
    """Chaque notification reçue d'une passerelle : sert à l'idempotence et à l'audit."""

    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("provider", "event_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    event_id: Mapped[str] = mapped_column(String(160))
    event_type: Mapped[str] = mapped_column(String(80))
    payment_id: Mapped[int | None] = mapped_column(ForeignKey("payments.id"), nullable=True, index=True)
    outcome: Mapped[str] = mapped_column(String(40))  # applied, ignored, mismatch, unknown_payment
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PayoutAccount(Base):
    """Où verser l'argent dû à une organisation (commissions de partenaire, revenus de données)."""

    __tablename__ = "payout_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), unique=True)
    method: Mapped[str] = mapped_column(String(20))  # mobile_money, bank, stripe
    provider: Mapped[str] = mapped_column(String(20))  # wave, flutterwave, stripe, manual
    holder_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)  # E.164
    bank_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    account_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    stripe_account: Mapped[str | None] = mapped_column(String(60), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="XOF")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PayoutClaim(Base):
    """Verrou : une somme due (versement contributeur ou vente partenaire) n'appartient qu'à un seul virement actif."""

    __tablename__ = "payout_claims"
    __table_args__ = (UniqueConstraint("kind", "source_id", name="uq_payout_claim"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    source_id: Mapped[int] = mapped_column(Integer)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("payout_transfers.id"))


class PayoutTransfer(Base):
    """Un décaissement : validé par l'équipe, exécuté par une passerelle, suivi jusqu'au bout."""

    __tablename__ = "payout_transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # po_…
    kind: Mapped[str] = mapped_column(String(20))  # contributor, partner
    source_ids: Mapped[list] = mapped_column(JSON, default=list)  # versements ou ventes couverts
    beneficiary_org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    beneficiary: Mapped[dict] = mapped_column(JSON, default=dict)  # nom, téléphone, compte (sans secret)
    amount_usd: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[int] = mapped_column(Integer)  # unités mineures
    provider: Mapped[str] = mapped_column(String(20))
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="processing")  # processing, succeeded, failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
