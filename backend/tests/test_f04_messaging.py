"""F4 — l'éleveur écrit dans sa langue par WhatsApp ou SMS, ou parle (transcription), et reçoit une réponse adaptée."""
from app.science.messaging import detect_intent, detect_language, fit
from tests.conftest import register

WH = {"X-Sentinya-Webhook-Secret": "whsec-test"}


def test_language_and_intent_detection():
    assert detect_language("Habari, hatari ya shamba langu?") == "sw"
    assert detect_language("Sannu, ina son sanin hadari") == "ha"
    assert detect_language("Bonjour, quel est le risque ?") == "fr"
    assert detect_language("Hello, what is the risk on my farm?") == "en"
    assert detect_language("Salaam, nanga def") == "wo"
    assert detect_intent("Kuku 20 wamekufa leo") == "mortality"
    assert detect_intent("what is the risk") == "risk"
    assert detect_intent("bonjour") == "help"


def test_channel_formatting():
    long = "a" * 1000
    assert len(fit(long, "sms")) == 459
    assert "(" not in fit("Risque (15/100) — élevé", "voice")


def test_webhook_flow(client):
    h = register(client, "wa@example.com", org="Coop WA", country="KE")
    client.post("/api/surveillance/sites", headers=h, json={"name": "Shamba A", "species": "poultry"})
    assert client.put("/api/messaging/phone", headers=h, json={"phone": "0712"}).status_code == 400
    assert client.put("/api/messaging/phone", headers=h, json={"phone": "+254712345678"}).status_code == 200

    msg = {"channel": "whatsapp", "from": "+254712345678", "text": "Habari, hatari ya shamba?"}
    assert client.post("/api/messaging/inbound", json=msg).status_code == 401  # sans signature
    r = client.post("/api/messaging/inbound", headers=WH, json=msg).json()
    assert r["language"] == "sw" and r["intent"] == "risk" and "hatari" in r["reply"]

    r = client.post("/api/messaging/inbound", headers=WH,
                    json={"channel": "sms", "from": "+254712345678", "text": "Kuku wamekufa leo"}).json()
    assert r["intent"] == "mortality" and "Asante" in r["reply"]
    site = client.get("/api/surveillance/sites", headers=h).json()[0]
    assert site["context"]["mortality_reported"] is True and site["risk_score"] >= 15

    voice = client.post("/api/messaging/inbound", headers=WH,
                        json={"channel": "voice", "from": "+254712345678", "text": "help", "language": "en"}).json()
    assert voice["language"] == "en" and "RISK" in voice["reply"]

    unknown = client.post("/api/messaging/inbound", headers=WH,
                          json={"channel": "sms", "from": "+22500000000", "text": "Sannu, hadari?"}).json()
    assert unknown["language"] == "ha" and "rajista" in unknown["reply"]

    wolof = client.post("/api/messaging/inbound", headers=WH,
                        json={"channel": "sms", "from": "+254712345678", "text": "Salaam, nanga def"}).json()
    assert wolof["language"] == "wo"  # réponse en français tant qu'aucun modèle n'est configuré

    logs = client.get("/api/messaging/logs", headers=h).json()
    assert len(logs) >= 8 and {l["direction"] for l in logs} == {"in", "out"}
