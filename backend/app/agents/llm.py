"""Client minimal pour un grand modèle de langage (API Messages d'Anthropic).

Sans clé API, ``complete`` renvoie ``None`` et les agents restent en mode hors ligne :
ils répondent avec leurs règles déterministes. Aucune donnée brute (séquences) n'est
envoyée au modèle, seulement des résumés produits par les outils.
"""
from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger("sentinya.llm")

API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM_PROMPT = (
    "Tu es l'assistant scientifique de Sentinya, une plateforme de bioinformatique pour les laboratoires, "
    "les élevages et les coopératives. Réponds dans la langue de l'utilisateur, simplement et précisément. "
    "Appuie-toi UNIQUEMENT sur les faits fournis dans le bloc FAITS ; n'invente aucun chiffre, aucun "
    "pathogène, aucun résultat. Si une information manque, dis-le. Tu ne poses jamais de diagnostic "
    "officiel : pour une maladie réglementée, rappelle que la confirmation revient à un vétérinaire et à "
    "un laboratoire agréé. Les recommandations de reproduction sont indicatives ; la décision appartient "
    "à l'éleveur."
)


def complete(user_message: str, facts: str, max_tokens: int = 900) -> str | None:
    settings = get_settings()
    if not settings.llm_enabled:
        return None
    try:
        resp = httpx.post(
            API_URL,
            headers={
                "x-api-key": settings.anthropic_api_key or "",
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "max_tokens": max_tokens,
                "system": SYSTEM_PROMPT,
                "messages": [
                    {"role": "user", "content": f"FAITS:\n{facts}\n\nQUESTION:\n{user_message}"},
                ],
            },
            timeout=settings.llm_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text") or None
    except Exception as exc:  # le service doit rester disponible même si le modèle ne répond pas
        log.warning("Appel au modèle impossible, passage en mode hors ligne : %s", exc)
        return None
