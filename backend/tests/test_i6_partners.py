"""I6 — portail partenaires : candidature validée, marque blanche, parrainage, kits et commissions automatiques."""
from tests.conftest import auth_headers, register
from tests.test_science import make_fastq


def test_partner_lifecycle_branding_referrals_kits_and_commissions(client):
    root = auth_headers(client, "root@sentinya.io", "RootPass2026!")
    p = register(client, "kits-partner@example.com", org="AgroKits Sahel", country="SN")
    bad = client.post("/api/partners/apply", headers=p, json={"partner_type": "distributor", "brand_name": "AgroKits",
                                                               "primary_color": "vert", "logo_url": "javascript:alert(1)"})
    assert bad.status_code == 422
    prof = client.post("/api/partners/apply", headers=p, json={
        "partner_type": "distributor", "brand_name": "AgroKits Sahel", "brand_tagline": "La biosécurité à portée de main",
        "primary_color": "#F59E0B", "accent_color": "#10b981", "support_email": "support@agrokits.example"}).json()
    code = prof["referral_code"]
    assert prof["status"] == "pending_review" and code.startswith("AGROKI-")
    assert client.post("/api/partners/apply", headers=p, json={"partner_type": "distributor", "brand_name": "Bis"}).status_code == 409

    # Tant que le partenariat n'est pas validé : pas de marque publique, pas de parrainage, pas de kits.
    assert client.get(f"/api/public/brand/{code}").status_code == 404
    assert client.post("/api/auth/register", json={"organization_name": "Ferme X", "country": "SN", "full_name": "A",
                                                   "email": "fx@example.com", "password": "Password123!",
                                                   "referral_code": code}).status_code == 422
    assert client.post("/api/partners/kits", headers=p, json={"kit_type": "water_filter", "count": 3}).status_code == 403

    task = [t for t in client.get("/api/admin/reviews", headers=root).json() if t["kind"] == "partner_application"][0]
    client.post(f"/api/admin/reviews/{task['id']}/decide", headers=root, json={"approve": True})
    brand = client.get(f"/api/public/brand/{code.lower()}").json()
    assert brand["name"] == "AgroKits Sahel" and brand["primary_color"] == "#f59e0b"

    r = client.post("/api/auth/register", json={"organization_name": "Ferme Thiès", "country": "SN", "full_name": "Awa",
                                                "email": "thies@example.com", "password": "Password123!", "referral_code": code})
    client_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/branding", headers=client_h).json()["brand"]["name"] == "AgroKits Sahel"
    assert client.get("/api/branding", headers=register(client, "solo@example.com", org="Sans partenaire")).json()["brand"] is None

    kits = client.post("/api/partners/kits", headers=p, json={"kit_type": "water_filter", "count": 3}).json()
    assert kits["created"] == 3
    clients = client.get("/api/partners/clients", headers=p).json()
    sold = client.post("/api/partners/kits/sell", headers=p, json={"barcodes": kits["barcodes"][:2] + ["INCONNU"],
                                                                   "client_org_id": clients[0]["id"]}).json()
    assert len(sold["sold"]) == 2 and sold["refused"] == ["INCONNU"]
    assert client.post("/api/partners/kits/sell", headers=p, json={"barcodes": kits["barcodes"][2:], "client_org_id": 999999}).status_code == 404

    # Le client active un kit sur le terrain puis lance une analyse : deux commissions, une seule fois chacune.
    sub = client.post("/api/field/submissions", headers=client_h, json={
        "client_id": "mob-partner01", "kind": "sample", "sample": {"kit_barcode": kits["barcodes"][0], "sample_type": "water"}}).json()
    client.post("/api/field/submissions", headers=client_h, json={
        "client_id": "mob-partner01", "kind": "sample", "sample": {"kit_barcode": kits["barcodes"][0], "sample_type": "water"}})
    client.post(f"/api/samples/{sub['sample_id']}/reads", headers=client_h, files={"file": ("r.fastq", make_fastq(1500, 400), "text/plain")})
    client.post("/api/analyses", headers=client_h, json={"sample_id": sub["sample_id"], "kind": "pathogen_panel"})

    me = client.get("/api/partners/me", headers=p).json()
    assert me["kpis"]["clients"] == 1 and me["kpis"]["kits"] == {"used": 1, "sold": 1, "available": 1}
    assert me["kpis"]["commission_pending_usd"] == 2.0 + 35.0 * 0.15
    kinds = sorted(s["kind"] for s in client.get("/api/partners/sales", headers=p).json())
    assert kinds == ["analysis", "kit"]
    assert client.get("/api/partners/clients", headers=p).json()[0]["analyses"] == 2  # QC + panel

    upd = client.patch("/api/partners/me/branding", headers=p, json={"brand_name": "AgroKits", "primary_color": "#22c55e",
                                                                       "logo_url": "https://agrokits.example/logo.svg"}).json()
    assert upd["brand"]["logo_url"].startswith("https://")
    partner_org = [x for x in client.get("/api/admin/partners", headers=root).json() if x["referral_code"] == code][0]
    res = client.post(f"/api/admin/partners/{partner_org['org_id']}/commissions/paid", headers=root).json()
    assert res["amount_usd"] == 7.25
    assert client.get("/api/partners/me", headers=p).json()["kpis"]["commission_paid_usd"] == 7.25
    assert client.get("/api/partners/me", headers=client_h).status_code == 404
