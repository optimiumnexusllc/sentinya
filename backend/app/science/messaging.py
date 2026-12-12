"""F4 — Compréhension et réponses multilingues pour WhatsApp, SMS et voix.

Langues détectées : français, anglais, swahili, haoussa, wolof, dioula.
Réponses rédigées : français, anglais, swahili, haoussa. Pour le wolof et le dioula, la réponse est
donnée en français et, si un modèle de langage est configuré, traduite par celui-ci.
Toutes les traductions doivent être relues par des locuteurs natifs avant la mise en production.
"""
from __future__ import annotations

import re
import unicodedata

LEXICON = {
    "fr": ["bonjour", "risque", "aide", "prélèvement", "prelevement", "mortalité", "mortalite", "morts", "ferme", "merci", "élevage"],
    "en": ["hello", "hi", "risk", "help", "sampling", "dead", "deaths", "farm", "thanks", "status"],
    "sw": ["habari", "hatari", "msaada", "sampuli", "vifo", "wamekufa", "shamba", "asante", "kuku", "mifugo", "jambo"],
    "ha": ["sannu", "hadari", "taimako", "mutuwa", "sun mutu", "gona", "kaji", "dabbobi", "na gode", "ina kwana"],
    "wo": ["salaam", "nanga def", "jerejef", "ndimbal", "ganaar", "dee na", "naka"],
    "dyu": ["i ni ce", "i ni sogoma", "a ni ce", "dɛmɛ", "deme", "sanga", "fura", "banan"],
}

INTENTS = {
    "risk": ["risque", "risk", "hatari", "hadari", "status", "état", "etat", "situation", "naka", "banan"],
    "mortality": ["mortalité", "mortalite", "morts", "mort", "dead", "deaths", "died", "vifo", "wamekufa", "kufa",
                  "mutuwa", "sun mutu", "dee na", "sanga"],
    "plan": ["prélèvement", "prelevement", "prélever", "sampling", "sample", "sampuli", "samfur"],
    "help": ["aide", "help", "msaada", "taimako", "ndimbal", "dɛmɛ", "deme", "menu", "?"],
}

LEVEL = {
    "fr": {"green": "faible", "orange": "modéré", "red": "élevé"},
    "en": {"green": "low", "orange": "moderate", "red": "high"},
    "sw": {"green": "ndogo", "orange": "ya wastani", "red": "kubwa"},
    "ha": {"green": "ƙarami", "orange": "matsakaici", "red": "babba"},
}

T = {
    "fr": {
        "risk": "Sentinya : {name} — risque {level} ({score}/100).",
        "ok": "Poursuivez la surveillance habituelle.",
        "act": "Renforcez la biosécurité et contactez votre vétérinaire.",
        "mortality": "Merci, mortalité enregistrée pour {name}. Nouveau risque : {level} ({score}/100). Un vétérinaire sera prévenu si nécessaire.",
        "plan": "Plan pour {name} : prélevez {matrices}, {points} points, {freq} fois par semaine.",
        "help": "Sentinya : envoyez RISQUE pour l'état de vos sites, MORTALITÉ pour signaler des morts, PRÉLÈVEMENT pour le plan.",
        "unknown": "Ce numéro n'est pas encore enregistré sur Sentinya. Demandez à votre coopérative de l'ajouter.",
        "nosite": "Aucun site n'est enregistré pour votre compte.",
    },
    "en": {
        "risk": "Sentinya: {name} — {level} risk ({score}/100).",
        "ok": "Keep up your usual monitoring.",
        "act": "Strengthen biosecurity and contact your veterinarian.",
        "mortality": "Thank you, mortality recorded for {name}. New risk: {level} ({score}/100). A veterinarian will be alerted if needed.",
        "plan": "Plan for {name}: sample {matrices}, {points} points, {freq} times a week.",
        "help": "Sentinya: send RISK for your sites' status, DEATHS to report dead animals, SAMPLING for the plan.",
        "unknown": "This number is not registered on Sentinya yet. Ask your cooperative to add it.",
        "nosite": "No site is registered for your account.",
    },
    "sw": {
        "risk": "Sentinya: {name} — hatari {level} ({score}/100).",
        "ok": "Endelea na ufuatiliaji wa kawaida.",
        "act": "Imarisha usalama wa kibiolojia na wasiliana na daktari wa mifugo.",
        "mortality": "Asante, vifo vimerekodiwa kwa {name}. Hatari mpya: {level} ({score}/100). Daktari wa mifugo atajulishwa ikihitajika.",
        "plan": "Mpango wa {name}: chukua sampuli za {matrices}, maeneo {points}, mara {freq} kwa wiki.",
        "help": "Sentinya: tuma HATARI kujua hali ya mashamba yako, VIFO kuripoti vifo, SAMPULI kupata mpango.",
        "unknown": "Nambari hii bado haijasajiliwa kwenye Sentinya. Omba ushirika wako uiongeze.",
        "nosite": "Hakuna shamba lililosajiliwa kwenye akaunti yako.",
    },
    "ha": {
        "risk": "Sentinya: {name} — haɗari {level} ({score}/100).",
        "ok": "Ci gaba da sa ido kamar yadda aka saba.",
        "act": "Ƙarfafa matakan kariya kuma tuntuɓi likitan dabbobi.",
        "mortality": "Na gode, an rubuta mutuwar dabbobi a {name}. Sabon haɗari: {level} ({score}/100). Za a sanar da likitan dabbobi idan ya cancanta.",
        "plan": "Shiri na {name}: ɗauki samfurin {matrices}, wurare {points}, sau {freq} a mako.",
        "help": "Sentinya: aika HADARI don sanin halin gonakinku, MUTUWA don bayar da rahoton mutuwa, SAMFUR don shiri.",
        "unknown": "Ba a yi rajistar wannan lambar a Sentinya ba tukuna. Ka nemi ƙungiyarka ta ƙara ta.",
        "nosite": "Babu gonar da aka yi wa rajista a asusunka.",
    },
}

REPLY_LANGS = set(T)
MAX_LEN = {"sms": 459, "whatsapp": 1000, "voice": 300}


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text.lower())


def detect_language(text: str, default: str = "fr") -> str:
    t = _norm(text)
    scores = {lang: sum(1 for w in words if re.search(rf"(^|\W){re.escape(w)}(\W|$)", t)) for lang, words in LEXICON.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else default


def detect_intent(text: str) -> str:
    t = _norm(text)
    for intent in ("mortality", "plan", "risk", "help"):
        if any(re.search(rf"(^|\W){re.escape(w)}(\W|$)", t) if w != "?" else "?" in t for w in INTENTS[intent]):
            return intent
    return "help"


def reply_language(lang: str) -> str:
    return lang if lang in REPLY_LANGS else "fr"


def render(lang: str, key: str, **kw) -> str:
    lang = reply_language(lang)
    if "level" in kw and kw["level"] in LEVEL[lang]:
        kw["level"] = LEVEL[lang][kw["level"]]
    return T[lang][key].format(**kw)


def fit(text: str, channel: str) -> str:
    """Adapte le texte au canal : longueur maximale, et texte simple pour la synthèse vocale."""
    if channel == "voice":
        text = re.sub(r"[—()/]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
    limit = MAX_LEN.get(channel, 1000)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
