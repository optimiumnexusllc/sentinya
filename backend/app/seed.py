"""Données de démonstration complètes : `python -m app.seed`.

Le scénario passe par les vraies routes de l'API, pour que chaque fonctionnalité soit visible :
surveillance, fiabilité, réseau One Health, messagerie, résistance, passeport, déclarations,
assurance, place de marché, fédération et agent de terrain. Aucune séquence réelle n'est utilisée.
"""
import random
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal, init_db
from app.core.security import hash_password
from app.models import Analysis, Organization, Role, Sample, User
from app.models_features import EdgeDevice, RiskSnapshot
from app.models_interfaces import Kit, PartnerSale

DEMO_PASSWORD = "Demo2026!"
H5 = "Influenza A virus (sous-type H5 suspecté)"


def synthetic_fastq(n_reads: int = 1500, seed: int = 7) -> bytes:
    rng = random.Random(seed)
    out = []
    for i in range(n_reads):
        length = rng.randint(300, 2500)
        seq = "".join(rng.choice("ACGT") for _ in range(length))
        qual = "".join(chr(33 + rng.randint(12, 30)) for _ in range(length))
        out.append(f"@read{i}\n{seq}\n+\n{qual}\n")
    return "".join(out).encode()


def run() -> None:
    from app.core.config import get_settings

    cfg = get_settings()
    saved = (cfg.payments_sandbox, cfg.bank_transfer_instructions)
    # La démo règle ses paiements dans le bac à sable : aucun argent réel ne circule.
    cfg.payments_sandbox = True
    cfg.bank_transfer_instructions = cfg.bank_transfer_instructions or "Démonstration : IBAN XX00 0000 0000 0000 · BIC DEMOXXXX"
    try:
        _run()
    finally:
        cfg.payments_sandbox, cfg.bank_transfer_instructions = saved


def _run() -> None:
    init_db()
    seed_admin = "admin@sentinya.io"
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "demo@sentinya.io")):
            print("Données de démonstration déjà présentes.")
            return
        # En production, admin@sentinya.io peut déjà exister avec un vrai mot de passe :
        # la démo utilise alors son propre compte d'équipe, sans toucher à l'existant.
        if db.scalar(select(User).where(User.email == seed_admin)):
            seed_admin = "admin-demo@sentinya.io"
        if not db.scalar(select(User).where(User.email == seed_admin)):
            db.add(User(email=seed_admin, full_name="Équipe Sentinya (démo)", role=Role.PLATFORM_ADMIN,
                        password_hash=hash_password(DEMO_PASSWORD)))
            db.commit()

    c = TestClient(__import__("app.main", fromlist=["app"]).app)
    api = "/api"

    def login(email):
        t = c.post(f"{api}/auth/login", data={"username": email, "password": DEMO_PASSWORD}).json()["access_token"]
        return {"Authorization": f"Bearer {t}"}

    def register(email, org, country, kind="cooperative", name="Compte démo"):
        c.post(f"{api}/auth/register", json={"organization_name": org, "organization_kind": kind, "country": country,
                                             "full_name": name, "email": email, "password": DEMO_PASSWORD})
        return login(email)

    def ok(r):
        assert r.status_code < 300, r.text
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text

    root = login(seed_admin)
    h = register("demo@sentinya.io", "Coopérative avicole et caprine de Bouaké", "CI", name="Aminata Coulibaly")
    ok(c.post(f"{api}/auth/users", headers=h, json={"email": "vet@sentinya.io", "full_name": "Dr Awa Koné",
                                                     "role": "veterinarian", "password": DEMO_PASSWORD}))
    vet = login("vet@sentinya.io")
    ok(c.patch(f"{api}/onehealth/consent", headers=h, json={"share_signals": True}))
    ok(c.put(f"{api}/messaging/phone", headers=h, json={"phone": "+2250700000001"}))

    # --- Sites et surveillance -------------------------------------------------------
    farm = ok(c.post(f"{api}/surveillance/sites", headers=h, json={
        "name": "Ferme avicole A", "species": "poultry", "latitude": 7.69, "longitude": -5.03, "country": "CI",
        "context": {"season_risk": "high"}}))
    pond = ok(c.post(f"{api}/surveillance/sites", headers=h, json={
        "name": "Bassins crevettes B", "species": "shrimp", "site_type": "pond", "latitude": 5.25,
        "longitude": -3.93, "country": "CI"}))
    ok(c.post(f"{api}/admin/benchmarks", headers=root, json={
        "pipeline_key": "pathogen-panel", "pipeline_version": "0.1.0",
        "description": "Panel volailles : 50 témoins positifs, 50 négatifs (données de démonstration)",
        "true_pos": 46, "false_neg": 4, "true_neg": 48, "false_pos": 2}))

    fastq = synthetic_fastq()
    scenarios = [
        (farm, "water", [{"target": "Escherichia coli", "category": "species", "reads": 820,
                           "relative_abundance": 0.04, "confidence": 0.9}]),
        (farm, "air", [{"target": H5, "category": "pathogen", "reads": 140, "relative_abundance": 0.012,
                         "confidence": 0.72, "notifiable": True}]),
        (pond, "water", [{"target": "Vibrio parahaemolyticus", "category": "pathogen", "reads": 300,
                           "relative_abundance": 0.02, "confidence": 0.8}]),
    ]
    for i, (site, stype, dets) in enumerate(scenarios):
        s = ok(c.post(f"{api}/samples", headers=h, json={
            "code": f"DEMO-{i + 1:03d}", "sample_type": stype, "site_id": site["id"], "country": "CI",
            "latitude": site["latitude"], "longitude": site["longitude"], "consent_data_sharing": True,
            "access_permit_ref": "APA-CI-DEMO-001", "metadata_json": {"collector_phone": f"+22507000000{i + 2}"}}))
        ok(c.post(f"{api}/samples/{s['id']}/reads", headers=h, files={"file": (f"run{i + 1}.fastq", fastq, "text/plain")}))
        a = ok(c.post(f"{api}/analyses", headers=h, json={"sample_id": s["id"], "kind": "pathogen_panel"}))
        ok(c.post(f"{api}/analyses/{a['id']}/results", headers=h, json={"detections": dets}))

    # Alerte réglementée confirmée par la vétérinaire -> déclaration pré-remplie
    task = next(t for t in ok(c.get(f"{api}/admin/reviews", headers=vet)) if t["kind"] == "alert")
    ok(c.post(f"{api}/admin/reviews/{task['id']}/decide", headers=vet, json={"approve": True, "note": "Confirmée"}))
    decl = ok(c.get(f"{api}/declarations", headers=h))[0]
    ok(c.patch(f"{api}/declarations/{decl['id']}", headers=vet, json={"susceptible": 4800, "cases": 35, "deaths": 12}))

    # --- Réseau One Health : deux autres organisations dans la même zone --------------
    for email, org, lat, lon, stype in [("nord@sentinya.io", "Réseau avicole Bouaké Nord", 7.81, -5.12, "farm"),
                                        ("faune@sentinya.io", "Station faune de la Marahoué", 7.35, -5.61, "wildlife")]:
        ho = register(email, org, "CI", kind="public_health" if stype == "wildlife" else "cooperative")
        ok(c.patch(f"{api}/onehealth/consent", headers=ho, json={"share_signals": True}))
        st = ok(c.post(f"{api}/surveillance/sites", headers=ho, json={"name": org, "species": "poultry",
                                                                      "site_type": stype, "latitude": lat, "longitude": lon}))
        sp = ok(c.post(f"{api}/samples", headers=ho, json={"code": "OH-1", "sample_type": "water", "site_id": st["id"]}))
        an = ok(c.post(f"{api}/analyses", headers=ho, json={"sample_id": sp["id"], "kind": "pathogen_panel"}))
        ok(c.post(f"{api}/analyses/{an['id']}/results", headers=ho, json={"detections": [
            {"target": H5, "reads": 90, "relative_abundance": 0.01, "confidence": 0.75, "notifiable": True}]}))

    # --- Messagerie ----------------------------------------------------------------
    for text, lang in [("Bonjour, quel est le risque de ma ferme ?", None), ("Habari, hatari ya shamba?", None),
                       ("Sannu, ina son sanin hadari", None)]:
        ok(c.post(f"{api}/messaging/simulate", headers=h, json={"channel": "whatsapp", "text": text, "language": lang}))

    # --- Sélection et résistance ------------------------------------------------------
    rng = random.Random(42)
    freqs = [rng.uniform(0.1, 0.9) for _ in range(200)]

    def geno(parents=None):
        if parents:
            return [(rng.random() < p1 / 2) + (rng.random() < p2 / 2) for p1, p2 in zip(*parents)]
        return [(rng.random() < f) + (rng.random() < f) for f in freqs]

    animals = {}
    for tag, sex in [("BOUC-01", "M"), ("BOUC-02", "M"), ("CHEV-01", "F"), ("CHEV-02", "F"), ("CHEV-03", "F")]:
        animals[tag] = ok(c.post(f"{api}/breeding/animals", headers=h, json={
            "tag": tag, "species": "goat", "sex": sex, "breed": "Naine d'Afrique de l'Ouest",
            "traits": {"poids_6m": round(rng.gauss(14, 2), 1)}, "genotype": geno()}))
    kids = [("CHEV-04", "F", "BOUC-01", "CHEV-01", "exposed_healthy"), ("CHEV-05", "F", "BOUC-01", "CHEV-02", "exposed_healthy"),
            ("BOUC-03", "M", "BOUC-01", "CHEV-03", "exposed_healthy"), ("CHEV-06", "F", "BOUC-02", "CHEV-01", "sick"),
            ("CHEV-07", "F", "BOUC-02", "CHEV-02", "sick"), ("BOUC-04", "M", "BOUC-02", "CHEV-03", "exposed_healthy")]
    for tag, sex, sire, dam, outcome in kids:
        a = ok(c.post(f"{api}/breeding/animals", headers=h, json={
            "tag": tag, "species": "goat", "sex": sex, "sire_id": animals[sire]["id"], "dam_id": animals[dam]["id"],
            "breed": "Naine d'Afrique de l'Ouest", "traits": {"poids_6m": round(rng.gauss(15, 2), 1)},
            "genotype": geno((animals[sire]["genotype"], animals[dam]["genotype"]))}))
        animals[tag] = a
        ok(c.post(f"{api}/breeding/health-events", headers=h, json={
            "animal_id": a["id"], "disease": "Peste des petits ruminants", "outcome": outcome}))

    # --- Données : jeu publié, licence, versements -------------------------------------
    ids = []
    soil_taxa = ["Bradyrhizobium elkanii", "Streptomyces griseus", "Bacillus subtilis", "Nitrospira moscoviensis",
                 "Mycobacterium vanbaalenii", "Pseudomonas fluorescens", "Acidobacterium capsulatum"]
    for i in range(8):
        s = ok(c.post(f"{api}/samples", headers=h, json={
            "code": f"SOL-CI-{i + 1:02d}", "sample_type": "soil", "country": "CI", "latitude": 7.6 + i * 0.05,
            "longitude": -5.1 + (i % 3) * 0.2, "consent_data_sharing": i < 7, "access_permit_ref": "APA-CI-2026-014",
            "host_species": "Sol de savane", "collected_at": f"2026-{9 + i % 3:02d}-{5 + i:02d}T08:30:00Z",
            "metadata_json": {"collector_phone": f"+2250500000{i % 2}"}}))
        ok(c.post(f"{api}/samples/{s['id']}/reads", headers=h,
                  files={"file": ("sol.fastq", synthetic_fastq(1800 + 150 * i, seed=40 + i), "text/plain")}))
        a16 = ok(c.post(f"{api}/analyses", headers=h, json={"sample_id": s["id"], "kind": "metagenomics_16s"}))
        picks = rng.sample(soil_taxa, 4)
        weights = sorted((rng.uniform(0.03, 0.3) for _ in picks), reverse=True)
        ok(c.post(f"{api}/analyses/{a16['id']}/results", headers=h, json={"detections": [
            {"target": t, "category": "species", "reads": int(w * 2000), "relative_abundance": round(w, 4),
             "confidence": round(rng.uniform(0.82, 0.98), 3)} for t, w in zip(picks, weights)]}))
        ids.append(s["id"])
    ds = ok(c.post(f"{api}/datahub/datasets", headers=h, json={
        "name": "Microbiomes de sols de savane — Côte d'Ivoire", "niche": "soil_microbiome_af",
        "description": "Sols de savane et de cultures vivrières, 2026", "sample_ids": ids,
        "license_type": "subscription", "price_usd": 4800}))
    ok(c.post(f"{api}/datahub/datasets/{ds['id']}/submit", headers=h))
    t = next(x for x in ok(c.get(f"{api}/admin/reviews", headers=root)) if x["kind"] == "dataset_publish")
    ok(c.post(f"{api}/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True, "note": "Conforme"}))
    buyer = register("ia@sentinya.io", "BioModel Labs", "US", kind="company", name="Sarah Mitchell")
    lr = ok(c.post(f"{api}/datahub/catalog/{ds['id']}/license", headers=buyer,
                   json={"intended_use": "Entraînement d'un modèle de fonctions microbiennes des sols"}))
    t = next(x for x in ok(c.get(f"{api}/admin/reviews", headers=root)) if x["kind"] == "license_request")
    ok(c.post(f"{api}/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True}))

    # --- Place de marché ------------------------------------------------------------
    kit = register("kits@sentinya.io", "BioKits Afrique", "SN", kind="company", name="Moussa Diop")
    pub = ok(c.post(f"{api}/marketplace/publications", headers=kit, json={
        "item_type": "pipeline", "key": "biokits-amr-poultry", "name": "Résistances antibiotiques — volailles",
        "kind": "amr", "version": "1.2.0", "description": "Gènes de résistance aux antibiotiques sur amplicons, Nanopore.",
        "source_url": "https://github.com/biokits-afrique/amr-poultry", "platforms": ["nanopore"],
        "price_per_run_usd": 4.0, "validation": {"true_pos": 48, "false_neg": 2, "true_neg": 49, "false_pos": 1}}))
    ok(c.post(f"{api}/marketplace/publications", headers=kit, json={
        "item_type": "agent", "key": "agent-aquaculture", "name": "Conseiller aquaculture", "kind": "aquaculture",
        "version": "1.0.0", "description": "Agent spécialisé dans le suivi des bassins de crevettes et de tilapias.",
        "tools": ["sampling_plan", "list_alerts", "list_sites"], "instructions": "Répondre pour les bassins."}))
    for x in ok(c.get(f"{api}/admin/reviews", headers=root)):
        if x["kind"] == "publication":
            ok(c.post(f"{api}/admin/reviews/{x['id']}/decide", headers=root, json={"approve": True}))
    ok(c.post(f"{api}/marketplace/{pub['id']}/install", headers=h))
    ok(c.post(f"{api}/marketplace/{pub['id']}/run", headers=h, json={"sample_id": ids[0]}))

    # --- Paiements (bac à sable) : licence réglée, crédits achetés, virement en attente ----
    def sandbox_pay(hh, ref, provider="sandbox"):
        r = ok(c.post(f"{api}/payments/{ref}/checkout", headers=hh, json={"provider": provider}))
        if provider == "sandbox":
            ok(c.post(f"{api}/payments/sandbox/{r['reference']}/complete", headers=hh, json={"succeed": True}))
        return r

    invoice = next(x for x in ok(c.get(f"{api}/datahub/contracts", headers=buyer)) if x["id"] == lr["id"])["payment"]
    sandbox_pay(buyer, invoice["reference"])
    bought = ok(c.post(f"{api}/billing/credits", headers=h, json={"pack_id": "cooperative", "provider": "sandbox"}))
    ok(c.post(f"{api}/payments/sandbox/{bought['reference']}/complete", headers=h, json={"succeed": True}))
    ok(c.post(f"{api}/billing/credits", headers=h, json={"pack_id": "decouverte", "provider": "manual"}))

    # --- Portail de données : contrat utilisé, clé d'accès ------------------------------
    c.get(f"{api}/datahub/licenses/{lr['id']}/download?format=csv", headers=buyer)
    ok(c.post(f"{api}/keys", headers=buyer, json={"name": "Pipeline d'entraînement", "scopes": ["data:read"]}))

    # --- Portail partenaires : BioKits Afrique, marque blanche, kits, client apporté ------
    prof = ok(c.post(f"{api}/partners/apply", headers=kit, json={
        "partner_type": "kit_maker", "brand_name": "BioKits Afrique", "brand_tagline": "Kits de prélèvement et analyses pour l'élevage ouest-africain",
        "primary_color": "#f59e0b", "accent_color": "#10b981", "support_email": "support@biokits.example"}))
    t = next(x for x in ok(c.get(f"{api}/admin/reviews", headers=root)) if x["kind"] == "partner_application")
    ok(c.post(f"{api}/admin/reviews/{t['id']}/decide", headers=root, json={"approve": True, "note": "Fabricant vérifié"}))
    water = ok(c.post(f"{api}/partners/kits", headers=kit, json={"kit_type": "water_filter", "count": 40}))["barcodes"]
    swabs = ok(c.post(f"{api}/partners/kits", headers=kit, json={"kit_type": "swab", "count": 20}))["barcodes"]
    c.post(f"{api}/auth/register", json={"organization_name": "Ferme avicole de Thiès", "organization_kind": "farm",
                                         "country": "SN", "full_name": "Ibrahima Sarr", "email": "thies@sentinya.io",
                                         "password": DEMO_PASSWORD, "referral_code": prof["referral_code"]})
    thies = login("thies@sentinya.io")
    c.post(f"{api}/auth/register", json={"organization_name": "Aquaculture Saint-Louis", "organization_kind": "farm",
                                         "country": "SN", "full_name": "Fatou Ndiaye", "email": "stlouis@sentinya.io",
                                         "password": DEMO_PASSWORD, "referral_code": prof["referral_code"]})
    stl = login("stlouis@sentinya.io")
    clients = {x["name"]: x["id"] for x in ok(c.get(f"{api}/partners/clients", headers=kit))}
    ok(c.post(f"{api}/partners/kits/sell", headers=kit, json={"barcodes": water[:12], "client_org_id": clients["Ferme avicole de Thiès"]}))
    ok(c.post(f"{api}/partners/kits/sell", headers=kit, json={"barcodes": swabs[:8], "client_org_id": clients["Aquaculture Saint-Louis"]}))
    ok(c.post(f"{api}/partners/kits/sell", headers=kit, json={"barcodes": water[12:18]}))
    ts = ok(c.post(f"{api}/surveillance/sites", headers=thies, json={"name": "Poulailler Thiès 1", "species": "poultry",
                                                                     "latitude": 14.79, "longitude": -16.93, "country": "SN"}))

    def client_run(hh, site_id, barcode, i, kind="pathogen_panel"):
        sub = ok(c.post(f"{api}/field/submissions", headers=hh, json={
            "client_id": f"mob-seed-{barcode.lower()}", "kind": "sample", "sample": {
                "kit_barcode": barcode, "sample_type": "water" if "-W-" in barcode else "swab", "site_id": site_id}}))
        ok(c.post(f"{api}/samples/{sub['sample_id']}/reads", headers=hh,
                  files={"file": ("r.fastq", synthetic_fastq(1600, seed=90 + i), "text/plain")}))
        return ok(c.post(f"{api}/analyses", headers=hh, json={"sample_id": sub["sample_id"], "kind": kind}))

    for i, code in enumerate(water[:6]):
        client_run(thies, ts["id"], code, i)
    for i, code in enumerate(swabs[:3]):
        client_run(stl, None, code, 10 + i, kind="metagenomics_16s")
    with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        old = list(db.scalars(select(PartnerSale).order_by(PartnerSale.id)))[:-4]
        for j, sale in enumerate(old):
            sale.created_at = now - timedelta(days=30 * (3 - j % 4) + 3)
        db.commit()
    biokits_org = next(x["org_id"] for x in ok(c.get(f"{api}/admin/partners", headers=root)) if x["referral_code"] == prof["referral_code"])
    ok(c.post(f"{api}/admin/partners/{biokits_org}/commissions/paid", headers=root))
    for i, code in enumerate(water[6:9]):
        client_run(thies, ts["id"], code, 20 + i)

    ok(c.put(f"{api}/payout-account", headers=kit, json={"method": "mobile_money", "provider": "wave",
                                                         "holder_name": "BioKits Afrique SARL", "phone": "+221770000042",
                                                         "currency": "XOF"}))
    contrib = [x for x in ok(c.get(f"{api}/admin/payments", headers=root))["payable"]["contributors"] if x["collector"]]
    if contrib:
        ok(c.post(f"{api}/admin/payouts", headers=root, json={"kind": "contributor", "payout_id": contrib[0]["id"],
                                                             "provider": "sandbox", "confirm": True}))

    # --- Application mobile, rapports partagés, chronologie d'alerte ---------------------
    ok(c.post(f"{api}/field/submissions", headers=h, json={
        "client_id": "mob-seed-obs-pond", "kind": "observation",
        "observation": {"site_id": pond["id"], "mortality_reported": False, "symptoms": ["Nage en surface"],
                        "notes": "Eau trouble après la pluie, oxygène à contrôler"}}))
    ok(c.post(f"{api}/field/submissions", headers=h, json={
        "client_id": "mob-seed-traits-01", "kind": "traits",
        "traits": {"animal_id": animals["CHEV-04"]["id"], "traits": {"weight_kg": 17.4, "body_condition": 3}}}))
    h5 = next(a for a in ok(c.get(f"{api}/analyses", headers=h)) if a["kind"] == "pathogen_panel")
    ok(c.post(f"{api}/analyses/{h5['id']}/shares", headers=h, json={"label": "Dr Kouassi, services vétérinaires", "expires_days": 14}))
    confirmed = next((a for a in ok(c.get(f"{api}/surveillance/alerts", headers=h)) if a["status"] == "confirmed"), None)
    if confirmed:
        ok(c.post(f"{api}/surveillance/alerts/{confirmed['id']}/actions", headers=vet, json={
            "action": "comment", "note": "Prélèvements de confirmation envoyés au laboratoire national (LANADA)."}))

    # --- Fédération, agent de terrain, assurance ---------------------------------------
    for name, region, url in [("Nœud Sénégal", "sn", "https://sn.sentinya.example"),
                              ("Nœud Kenya", "ke", "https://ke.sentinya.example")]:
        ok(c.post(f"{api}/federation/nodes", headers=root, json={"name": name, "region": region, "url": url}))
    ok(c.post(f"{api}/edge/devices", headers=h, json={"name": "Portable MinION — Bouaké"}))
    ok(c.post(f"{api}/insurance/policies", headers=h, json={
        "site_id": farm["id"], "insurer": "Assureur agricole partenaire", "trigger_level": "orange",
        "trigger_days": 3, "payout_usd": 2500, "premium_usd": 140}))
    ok(c.post(f"{api}/insurance/policies", headers=h, json={
        "site_id": pond["id"], "insurer": "Assureur agricole partenaire", "trigger_level": "red",
        "trigger_days": 5, "payout_usd": 4000, "premium_usd": 210}))

    with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        org = db.scalar(select(Organization).where(Organization.name.like("Coopérative avicole%")))
        for d, (score, lvl) in enumerate([(8, "green"), (12, "green"), (22, "green"), (38, "orange"), (41, "orange"),
                                           (44, "orange"), (40, "orange")]):
            db.add(RiskSnapshot(org_id=org.id, site_id=farm["id"], score=score, level=lvl, at=now - timedelta(days=6 - d, hours=2)))
        for d, score in enumerate([3, 5, 4, 6, 9, 7, 6]):
            db.add(RiskSnapshot(org_id=org.id, site_id=pond["id"], score=score, level="green", at=now - timedelta(days=6 - d, hours=3)))
        dev = db.scalar(select(EdgeDevice).where(EdgeDevice.org_id == org.id))
        dev.records_synced, dev.last_sync_at = 14, now - timedelta(hours=5)
        for a in db.scalars(select(Analysis).where(Analysis.org_id == org.id)):
            a.created_at = a.created_at - timedelta(days=random.Random(a.id).randint(0, 5))
        for s in db.scalars(select(Sample).where(Sample.org_id == org.id)):
            s.created_at = s.created_at - timedelta(weeks=random.Random(s.id).randint(0, 7))
        db.commit()
    ok(c.post(f"{api}/insurance/evaluate", headers=h))
    c.post(f"{api}/agents/chat", headers=h, json={"message": "Quel est le risque de mes élevages ?"})

    print("Démo prête. Comptes (mot de passe", DEMO_PASSWORD + ") : demo@sentinya.io, vet@sentinya.io, ia@sentinya.io,",
          "kits@sentinya.io, thies@sentinya.io,", seed_admin)


if __name__ == "__main__":
    run()
