from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Comptes ---------------------------------------------------------------
class RegisterIn(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    organization_kind: str = "laboratory"
    country: str = Field(default="FR", min_length=2, max_length=2)
    full_name: str
    email: EmailStr
    password: str = Field(min_length=8)
    referral_code: str | None = Field(default=None, max_length=32)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    org_id: int | None
    locale: str
    phone: str | None = None


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str
    role: str = "scientist"
    password: str = Field(min_length=8)


class OrganizationOut(ORM):
    id: int
    name: str
    country: str
    kind: str
    pricing_zone: str
    data_region: str
    plan: str
    analysis_credits: int


# --- Sites et échantillons ---------------------------------------------------
class SiteIn(BaseModel):
    name: str
    site_type: str = "farm"
    species: str = "poultry"
    latitude: float | None = None
    longitude: float | None = None
    country: str = "FR"
    context: dict[str, Any] = {}


class SiteOut(ORM):
    id: int
    name: str
    site_type: str
    species: str
    latitude: float | None
    longitude: float | None
    country: str
    context: dict
    risk_level: str
    risk_score: float


class SampleIn(BaseModel):
    code: str
    sample_type: str
    site_id: int | None = None
    host_species: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    country: str | None = None
    collected_at: datetime | None = None
    platform: str = "nanopore"
    consent_data_sharing: bool = False
    access_permit_ref: str | None = None
    metadata_json: dict[str, Any] = {}


class SampleOut(ORM):
    id: int
    code: str
    sample_type: str
    site_id: int | None
    host_species: str | None
    latitude: float | None
    longitude: float | None
    country: str | None
    collected_at: datetime | None
    platform: str
    consent_data_sharing: bool
    access_permit_ref: str | None
    metadata_json: dict
    status: str
    created_at: datetime


# --- Analyses ---------------------------------------------------------------
class AnalysisIn(BaseModel):
    sample_id: int
    kind: str = "qc"
    params: dict[str, Any] = {}


class AnalysisOut(ORM):
    id: int
    sample_id: int
    kind: str
    pipeline: str
    pipeline_version: str
    status: str
    params: dict
    result: dict
    report: str | None
    created_at: datetime
    completed_at: datetime | None


class DetectionIn(BaseModel):
    target: str
    category: str = "pathogen"
    reads: int = 0
    relative_abundance: float = Field(default=0.0, ge=0, le=1)
    confidence: float = Field(default=0.0, ge=0, le=1)
    notifiable: bool = False


class DetectionsIngest(BaseModel):
    """Résultats renvoyés par un pipeline (Nextflow, EPI2ME, laboratoire partenaire)."""

    detections: list[DetectionIn]
    qc_passed: bool = True
    pipeline_version: str | None = None


class DetectionOut(ORM):
    id: int
    analysis_id: int
    site_id: int | None
    target: str
    category: str
    reads: int
    relative_abundance: float
    confidence: float
    notifiable: bool
    created_at: datetime


# --- Surveillance ---------------------------------------------------------------
class AlertOut(ORM):
    id: int
    site_id: int | None
    level: str
    title: str
    detail: str
    recommendations: list
    status: str
    requires_human: bool
    notifiable: bool
    created_at: datetime


class SamplingPlanIn(BaseModel):
    species: str
    site_type: str = "farm"
    head_count: int | None = None
    season_risk: str = "normal"  # low, normal, high (ex. migrations d'oiseaux)
    nearby_outbreak: bool = False


# --- Sélection génétique ---------------------------------------------------------
class AnimalIn(BaseModel):
    tag: str
    species: str
    sex: str = Field(pattern="^[MF]$")
    breed: str | None = None
    sire_id: int | None = None
    dam_id: int | None = None
    birth_date: datetime | None = None
    traits: dict[str, float] = {}
    genotype: list[int] | None = None


class AnimalOut(ORM):
    id: int
    tag: str
    species: str
    sex: str
    breed: str | None
    sire_id: int | None
    dam_id: int | None
    birth_date: datetime | None
    traits: dict
    genotype: list | None


class MatingRequest(BaseModel):
    trait: str
    heritability: float = Field(default=0.3, gt=0, le=1)
    max_kinship: float = Field(default=0.0625, ge=0, le=0.5)
    top: int = Field(default=10, ge=1, le=100)
    use_genomic: bool = True


# --- Place de marché de données ------------------------------------------------
class DatasetIn(BaseModel):
    name: str
    niche: str
    description: str = ""
    sample_ids: list[int]
    license_type: str = "non_exclusive"
    price_usd: float = 0.0
    contributor_revenue_share: float = Field(default=0.3, ge=0, le=1)


class DatasetOut(ORM):
    id: int
    name: str
    niche: str
    description: str
    sample_ids: list
    excluded: list
    stats: dict
    license_type: str
    price_usd: float
    contributor_revenue_share: float
    status: str
    created_at: datetime


class LicenseRequestIn(BaseModel):
    intended_use: str = Field(min_length=10)


class LicenseRequestOut(ORM):
    id: int
    dataset_id: int
    buyer_org_id: int
    intended_use: str
    status: str
    price_usd: float
    created_at: datetime


# --- Agents et administration -----------------------------------------------------
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    context: dict[str, Any] = {}


class ChatOut(BaseModel):
    run_id: int
    agent: str
    answer: str
    steps: list[dict]
    needs_human: bool
    mode: str
    data: dict[str, Any] = {}


class ReviewTaskOut(ORM):
    id: int
    org_id: int | None
    kind: str
    ref_id: int
    title: str
    payload: dict
    scope: str
    status: str
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None


class ReviewDecision(BaseModel):
    approve: bool
    note: str | None = None


class AuditOut(ORM):
    id: int
    org_id: int | None
    user_id: int | None
    action: str
    entity: str
    entity_id: int | None
    detail: dict
    created_at: datetime
