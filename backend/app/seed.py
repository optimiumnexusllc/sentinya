"""Données de démonstration : `python -m app.seed`.

Crée un administrateur plateforme, une coopérative avec deux sites, des échantillons,
des analyses avec détections (noms de cibles uniquement, aucune séquence) et un troupeau
de chèvres avec généalogie, performances et génotypes simulés.
"""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.db import SessionLocal, init_db
from app.core.security import hash_password
from app.models import Analysis, Animal, Organization, Role, Sample, Site, User
from app.science.fastq_qc import compute_qc
from app.services.surveillance import ingest_detections

DEMO_PASSWORD = "Demo2026!"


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
    init_db()
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == "demo@sentinya.io")):
            print("Données de démonstration déjà présentes.")
            return
        db.add(User(email="admin@sentinya.io", full_name="Équipe Sentinya", role=Role.PLATFORM_ADMIN,
                    password_hash=hash_password(DEMO_PASSWORD)))
        org = Organization(name="Coopérative avicole et caprine de démonstration", country="CI", kind="cooperative",
                           pricing_zone="C", data_region="local", plan="growth", analysis_credits=200)
        db.add(org)
        db.flush()
        owner = User(org_id=org.id, email="demo@sentinya.io", full_name="Compte démo", role=Role.OWNER,
                     password_hash=hash_password(DEMO_PASSWORD))
        db.add(owner)
        farm = Site(org_id=org.id, name="Ferme avicole A", site_type="farm", species="poultry",
                    latitude=7.69, longitude=-5.03, country="CI", context={"season_risk": "high"})
        pond = Site(org_id=org.id, name="Bassins crevettes B", site_type="pond", species="shrimp",
                    latitude=5.25, longitude=-3.93, country="CI", context={})
        db.add_all([farm, pond])
        db.flush()

        now = datetime.now(timezone.utc)
        fastq = synthetic_fastq()
        qc = compute_qc(fastq, "nanopore")
        scenarios = [
            (farm, "water", [{"target": "Escherichia coli", "category": "species", "reads": 820,
                               "relative_abundance": 0.04, "confidence": 0.9, "notifiable": False}]),
            (farm, "air", [{"target": "Influenza A virus (sous-type H5 suspecté)", "category": "pathogen", "reads": 140,
                             "relative_abundance": 0.012, "confidence": 0.72, "notifiable": True}]),
            (pond, "water", [{"target": "Vibrio parahaemolyticus", "category": "pathogen", "reads": 300,
                               "relative_abundance": 0.02, "confidence": 0.8, "notifiable": False}]),
        ]
        for i, (site, stype, dets) in enumerate(scenarios):
            s = Sample(org_id=org.id, site_id=site.id, code=f"DEMO-{i + 1:03d}", sample_type=stype,
                       latitude=site.latitude, longitude=site.longitude, country="CI", platform="nanopore",
                       collected_at=now - timedelta(days=7 - 3 * i), consent_data_sharing=True,
                       access_permit_ref="APA-CI-DEMO-001", status="sequenced", created_by=owner.id)
            db.add(s)
            db.flush()
            db.add(Analysis(org_id=org.id, sample_id=s.id, kind="qc", pipeline="qc-builtin", status="completed",
                            result=qc.to_dict(), completed_at=now))
            a = Analysis(org_id=org.id, sample_id=s.id, kind="pathogen_panel", pipeline="pathogen-panel",
                         pipeline_version="0.1.0", status="running", created_at=now - timedelta(days=6 - 3 * i))
            db.add(a)
            db.flush()
            ingest_detections(db, a, dets, True, owner)

        rng = random.Random(42)
        n_snp = 200
        freqs = [rng.uniform(0.1, 0.9) for _ in range(n_snp)]

        def genotype(parents=None):
            if parents:
                return [(rng.random() < p1 / 2) + (rng.random() < p2 / 2) for p1, p2 in zip(*parents)]
            return [(rng.random() < f) + (rng.random() < f) for f in freqs]

        founders = []
        for tag, sex in [("BOUC-01", "M"), ("BOUC-02", "M"), ("CHEV-01", "F"), ("CHEV-02", "F"), ("CHEV-03", "F")]:
            a = Animal(org_id=org.id, tag=tag, species="goat", sex=sex, breed="Naine d'Afrique de l'Ouest",
                       traits={"poids_6m": round(rng.gauss(14, 2), 1)}, genotype=genotype())
            db.add(a)
            founders.append(a)
        db.flush()
        b1, b2, c1, c2, c3 = founders
        kids = [("CHEV-04", "F", b1, c1), ("CHEV-05", "F", b1, c2), ("BOUC-03", "M", b2, c3), ("CHEV-06", "F", b2, c1)]
        for tag, sex, sire, dam in kids:
            db.add(Animal(org_id=org.id, tag=tag, species="goat", sex=sex, sire_id=sire.id, dam_id=dam.id,
                          breed="Naine d'Afrique de l'Ouest", traits={"poids_6m": round(rng.gauss(15, 2), 1)},
                          genotype=genotype((sire.genotype, dam.genotype))))
        db.commit()
        print("Démo prête : demo@sentinya.io / admin@sentinya.io, mot de passe", DEMO_PASSWORD)


if __name__ == "__main__":
    run()
