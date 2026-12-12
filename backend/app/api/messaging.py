"""F4 — Webhook de messagerie : l'éleveur écrit ou parle, Sentinya répond dans sa langue."""
import hmac
import re

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import llm
from app.core.audit import audit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, org_scope
from app.models import Site, User
from app.models_features import MessageLog
from app.science.messaging import detect_intent, detect_language, fit, render, reply_language
from app.science.risk import sampling_plan
from app.services.surveillance import recompute_site_risk

router = APIRouter(prefix="/messaging", tags=["Messagerie multilingue"])
E164 = re.compile(r"^\+[1-9]\d{6,14}$")


class InboundIn(BaseModel):
    channel: str = Field(pattern="^(whatsapp|sms|voice)$")
    from_: str = Field(alias="from")
    text: str = Field(min_length=1, max_length=2000)  # pour la voix : transcription du fournisseur
    language: str | None = None

    model_config = {"populate_by_name": True}


class PhoneIn(BaseModel):
    phone: str


@router.put("/phone")
def set_phone(body: PhoneIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not E164.match(body.phone):
        raise HTTPException(400, "Numéro au format international attendu, ex. +2250700000000")
    other = db.scalar(select(User).where(User.phone == body.phone, User.id != user.id))
    if other:
        raise HTTPException(409, "Numéro déjà utilisé")
    user.phone = body.phone
    audit(db, user, "set_phone", "user", user.id)
    db.commit()
    return {"phone": user.phone}


def _log(db, user, direction, channel, phone, lang, text, intent=None):
    db.add(MessageLog(org_id=user.org_id if user else None, user_id=user.id if user else None, direction=direction,
                      channel=channel, phone=phone, language=lang, intent=intent, text=text))


def handle_message(db: Session, channel: str, phone: str, text_in: str, language: str | None) -> dict:
    lang = language or detect_language(text_in)
    intent = detect_intent(text_in)
    user = db.scalar(select(User).where(User.phone == phone, User.is_active.is_(True)))
    _log(db, user, "in", channel, phone, lang, text_in, intent)

    if not user or not user.org_id:
        text = render(lang, "unknown")
    else:
        sites = list(db.scalars(select(Site).where(Site.org_id == user.org_id).order_by(Site.risk_score.desc())))
        if intent == "help":
            text = render(lang, "help")
        elif not sites:
            text = render(lang, "nosite")
        elif intent == "risk":
            parts = [render(lang, "risk", name=s.name, level=s.risk_level, score=s.risk_score) for s in sites[:3]]
            parts.append(render(lang, "ok" if sites[0].risk_level == "green" else "act"))
            text = " ".join(parts)
        elif intent == "mortality":
            s = sites[0]
            s.context = {**(s.context or {}), "mortality_reported": True}
            r = recompute_site_risk(db, s)
            audit(db, user, "report_mortality", "site", s.id, channel=channel)
            text = render(lang, "mortality", name=s.name, level=r.level, score=r.score)
        else:  # plan
            s = sites[0]
            p = sampling_plan(s.species, s.site_type)
            text = render(lang, "plan", name=s.name, matrices=", ".join(p["matrices"][:2]),
                          points=p["sampling_points"], freq=p["samples_per_week"])

    if reply_language(lang) != lang:  # wolof, dioula : traduction par le modèle si disponible
        translated = llm.complete(f"Traduis fidèlement ce message en {lang} (code ISO 639), sans rien ajouter.", text, 300)
        if translated:
            text = translated
    text = fit(text, channel)
    _log(db, user, "out", channel, phone, lang, text, intent)
    db.commit()
    return {"to": phone, "channel": channel, "language": lang, "intent": intent, "reply": text}


@router.post("/inbound")
def inbound(body: InboundIn, x_sentinya_webhook_secret: str | None = Header(None), db: Session = Depends(get_db)):
    secret = get_settings().messaging_webhook_secret
    if not secret or not x_sentinya_webhook_secret or not hmac.compare_digest(secret, x_sentinya_webhook_secret):
        raise HTTPException(401, "Signature du fournisseur invalide")
    return handle_message(db, body.channel, body.from_, body.text, body.language)


class SimulateIn(BaseModel):
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms|voice)$")
    text: str = Field(min_length=1, max_length=2000)
    language: str | None = None


@router.post("/simulate")
def simulate(body: SimulateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Simulateur intégré à l'interface : envoie le message comme s'il venait du téléphone de l'utilisateur."""
    if not user.phone:
        raise HTTPException(400, "Enregistrez d'abord votre numéro de téléphone")
    return handle_message(db, body.channel, user.phone, body.text, body.language)


@router.get("/logs")
def logs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(MessageLog).where(MessageLog.org_id == org_scope(user)).order_by(MessageLog.id.desc()).limit(100))
    return [{"id": m.id, "direction": m.direction, "channel": m.channel, "phone": m.phone, "language": m.language,
             "intent": m.intent, "text": m.text, "created_at": m.created_at} for m in rows]
