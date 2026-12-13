"""Configuration centrale de Sentinya (variables d'environnement préfixées SENTINYA_)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINYA_", env_file=".env", extra="ignore")

    app_name: str = "Sentinya"
    environment: str = "development"
    database_url: str = "sqlite:///./sentinya.db"
    secret_key: str = "dev-only-secret-change-me-in-production-0123456789"
    access_token_minutes: int = 60 * 12
    cors_origins: str = "http://localhost:3000"

    # Couche IA : sans clé, les agents tournent en mode "hors ligne" (règles déterministes).
    llm_provider: str = "anthropic"
    anthropic_api_key: str | None = None
    llm_model: str = "claude-sonnet-5-5"
    llm_timeout_seconds: float = 60.0

    # F4 : secret partagé avec le fournisseur de messagerie (WhatsApp, SMS, voix).
    messaging_webhook_secret: str | None = None

    # F10 : déploiement souverain et fédéré.
    node_id: str = "sentinya-main"
    node_region: str = "any"  # région servie par ce nœud (eu, ci, sn, ke...) ; "any" = pas de restriction
    enforce_residency: bool = False  # refuse d'héberger les données d'une organisation d'une autre région
    federation_secret: str | None = None  # secret partagé entre nœuds pour signer les requêtes fédérées

    # Paiements : chaque passerelle s'active dès que ses clés sont présentes ; les secrets ne vont jamais en base.
    public_url: str = "http://localhost:3000"  # adresse publique de l'interface (pages de retour de paiement)
    api_public_url: str | None = None  # adresse publique de l'API pour les webhooks (défaut : public_url)
    payments_sandbox: bool = False  # passerelle de démonstration sans argent réel (jamais en production)
    require_license_payment: bool = True  # une licence de données n'ouvre l'accès qu'une fois payée
    payout_max_usd: float = 1000.0  # plafond d'un versement unitaire
    stripe_secret_key: str | None = None  # clé restreinte rk_… recommandée
    stripe_webhook_secret: str | None = None  # whsec_…
    stripe_api_version: str | None = "2026-11-18.endive"  # version figée (recommandation Stripe) ; vide : celle du compte
    wave_api_key: str | None = None
    wave_webhook_secret: str | None = None
    wave_signing_secret: str | None = None  # facultatif : signature des requêtes sortantes si activée chez Wave
    cinetpay_api_key: str | None = None
    cinetpay_site_id: str | None = None
    cinetpay_secret_key: str | None = None
    paystack_secret_key: str | None = None
    paystack_webhook_secret: str | None = None  # whsec_… (nouvel en-tête Paystack-Signature)
    paystack_currencies: str = "NGN,GHS,ZAR,KES,USD"
    flutterwave_secret_key: str | None = None
    flutterwave_webhook_hash: str | None = None
    flutterwave_currencies: str = "NGN,GHS,KES,UGX,TZS,ZAR,XOF,XAF,USD,EUR,GBP"
    bank_transfer_instructions: str | None = None  # virement : coordonnées affichées au payeur

    # Stockage des fichiers bruts (FASTQ, etc.)
    storage_dir: str = "./storage"
    max_upload_mb: int = 512

    # Bootstrap : compte administrateur plateforme créé au premier démarrage.
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
