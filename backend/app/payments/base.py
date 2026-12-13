"""Socle commun des passerelles de paiement : types, devises, client HTTP remplaçable, vérification de signatures."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field

import httpx

ZERO_DECIMAL = {"XOF", "XAF", "GNF", "JPY", "KRW", "RWF", "VND", "CLP", "BIF", "DJF", "KMF", "MGA", "PYG", "VUV", "XPF"}
SIGNATURE_TOLERANCE = 300  # secondes : au-delà, une notification signée est refusée (rejeu)

_transport: httpx.BaseTransport | None = None


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Permet aux tests de simuler les API des passerelles sans réseau."""
    global _transport
    _transport = transport


def http() -> httpx.Client:
    return httpx.Client(timeout=30, transport=_transport) if _transport else httpx.Client(timeout=30)


class ProviderError(Exception):
    """La passerelle a refusé ou n'a pas pu traiter la demande."""


class ProviderUncertain(ProviderError):
    """Pas de réponse exploitable (délai, réseau, erreur 5xx) : l'opération a pu être exécutée chez la passerelle."""


class SignatureError(Exception):
    """Notification non authentique, altérée ou trop ancienne."""


@dataclass
class Checkout:
    provider_ref: str
    url: str
    status: str = "pending"


@dataclass
class WebhookEvent:
    event_id: str
    event_type: str
    reference: str | None = None  # notre référence pay_…
    provider_ref: str | None = None


@dataclass
class Verification:
    status: str  # succeeded, pending, failed, expired
    amount: int | None = None  # unités mineures
    currency: str | None = None
    provider_ref: str | None = None
    reason: str | None = None


@dataclass
class PayoutResult:
    provider_ref: str | None
    status: str  # processing, succeeded, failed
    error: str | None = None


@dataclass
class ProviderInfo:
    key: str
    label: str
    methods: list[str]
    payouts: bool = False
    notes: list[str] = field(default_factory=list)


def minor(amount_major: float, currency: str) -> int:
    return int(round(amount_major)) if currency.upper() in ZERO_DECIMAL else int(round(amount_major * 100))


def major(amount_minor: int, currency: str) -> float:
    return float(amount_minor) if currency.upper() in ZERO_DECIMAL else amount_minor / 100


def hmac_hex(secret: str, message: bytes, algo=hashlib.sha256) -> str:
    return hmac.new(secret.encode(), message, algo).hexdigest()


def same(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())


def parse_signature_header(value: str) -> tuple[int, list[str]]:
    """Format « t=…,v1=…,v1=… » (Stripe, Wave, Paystack) : horodatage et signatures acceptées."""
    ts, sigs = None, []
    for part in value.split(","):
        k, _, v = part.strip().partition("=")
        if k == "t" and v.isdigit():
            ts = int(v)
        elif k == "v1" and v:
            sigs.append(v)
    if ts is None or not sigs:
        raise SignatureError("En-tête de signature incomplet")
    if abs(time.time() - ts) > SIGNATURE_TOLERANCE:
        raise SignatureError("Notification trop ancienne")
    return ts, sigs


def body_event_id(body: bytes) -> str:
    """Identifiant d'événement de repli : deux notifications identiques ne sont traitées qu'une fois."""
    return "sha256:" + hashlib.sha256(body).hexdigest()


def loads(body: bytes) -> dict:
    try:
        data = json.loads(body or b"{}")
    except ValueError as exc:
        raise SignatureError("Corps de notification illisible") from exc
    if not isinstance(data, dict):
        raise SignatureError("Corps de notification inattendu")
    return data
