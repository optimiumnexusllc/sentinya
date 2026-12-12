import gzip

import numpy as np
import pytest

from app.science.compliance import check_samples_for_dataset
from app.science.fastq_qc import compute_qc
from app.science.genetics import (
    PedigreeAnimal,
    genomic_relationship,
    inbreeding_coefficients,
    recommend_matings,
    relationship_matrix,
)
from app.science.risk import DetectionSignal, compute_site_risk


def make_fastq(n, length, qchar="5"):
    return "".join(f"@r{i}\n{'ACGT' * (length // 4)}\n+\n{qchar * length}\n" for i in range(n)).encode()


def test_qc_basic_stats():
    res = compute_qc(make_fastq(1200, 400), "nanopore")  # '5' = Phred 20
    assert res.n_reads == 1200
    assert res.mean_length == 400
    assert res.n50 == 400
    assert res.gc_percent == 50.0
    assert res.mean_quality == pytest.approx(20.0, abs=0.01)
    assert res.passed


def test_qc_gzip_and_failures():
    data = gzip.compress(make_fastq(10, 100, qchar="#"))  # Phred 2, trop peu de lectures, trop court
    res = compute_qc(data, "nanopore")
    assert res.n_reads == 10
    assert not res.passed
    assert len(res.issues) == 3


def test_qc_invalid_format():
    res = compute_qc(b"not a fastq file\n", "nanopore")
    assert not res.passed


def test_risk_notifiable_never_green():
    r = compute_site_risk([DetectionSignal("Agent réglementé", 0.001, 0.6, True, 0)])
    assert r.level in {"orange", "red"}
    assert r.requires_human
    assert r.notifiable_targets == ["Agent réglementé"]


def test_risk_green_when_nothing():
    r = compute_site_risk([], {})
    assert r.level == "green" and r.score == 0


def test_risk_trend_and_context():
    signals = [DetectionSignal("Vibrio", 0.10, 0.9, False, 0), DetectionSignal("Vibrio", 0.01, 0.9, False, 1)]
    r = compute_site_risk(signals, {"mortality_reported": True, "nearby_outbreak": True})
    assert r.level == "orange" and r.score > 50
    assert any("hausse" in d for d in r.drivers)
    assert len(r.recommendations) >= 3


def test_pedigree_inbreeding_full_sib_mating():
    # Deux fondateurs -> deux pleins frère/sœur -> produit consanguin : F = 0.25
    animals = [PedigreeAnimal(1, None, None), PedigreeAnimal(2, None, None),
               PedigreeAnimal(3, 1, 2), PedigreeAnimal(4, 1, 2), PedigreeAnimal(5, 3, 4)]
    f = inbreeding_coefficients(animals)
    assert f[5] == pytest.approx(0.25)
    assert f[3] == 0
    ids, A = relationship_matrix(animals)
    i3, i4 = ids.index(3), ids.index(4)
    assert A[i3, i4] == pytest.approx(0.5)


def test_pedigree_order_independent_and_cycle():
    f = inbreeding_coefficients([PedigreeAnimal(5, 3, 4), PedigreeAnimal(3, 1, 2), PedigreeAnimal(4, 1, 2),
                                 PedigreeAnimal(1, None, None), PedigreeAnimal(2, None, None)])
    assert f[5] == pytest.approx(0.25)
    with pytest.raises(ValueError):
        inbreeding_coefficients([PedigreeAnimal(1, 2, None), PedigreeAnimal(2, 1, None)])


def test_genomic_relationship_symmetric():
    rng = np.random.default_rng(0)
    geno = {i: list(rng.integers(0, 3, 300)) for i in range(5)}
    ids, G = genomic_relationship(geno)
    assert G.shape == (5, 5)
    assert np.allclose(G, G.T)
    assert np.mean(np.diag(G)) == pytest.approx(1.0, abs=0.25)


def test_matings_exclude_related():
    plan = recommend_matings([1, 2], [3, 4], {1: 2.0, 2: 1.0, 3: 1.0, 4: 3.0},
                             {(1, 4): 0.25}, max_kinship=0.0625)
    pairs = {(p["sire_id"], p["dam_id"]) for p in plan}
    assert (1, 4) not in pairs
    assert plan[0]["score"] >= plan[-1]["score"]


class S:
    def __init__(self, id, consent=True, lat=1.0, lon=1.0, country="US", permit=None, stype="soil"):
        self.id, self.consent_data_sharing, self.latitude, self.longitude = id, consent, lat, lon
        self.country, self.access_permit_ref, self.sample_type = country, permit, stype


def test_compliance_rules():
    rep = check_samples_for_dataset(
        [S(1), S(2, consent=False), S(3, lat=None), S(4, country="CI"), S(5, country="CI", permit="APA-1"),
         S(6, stype="human_blood")],
        {},
    )
    assert rep.eligible == [1, 5]
    reasons = {e["sample_id"]: e["reason"] for e in rep.excluded}
    assert "consentement" in reasons[2]
    assert "géolocalisation" in reasons[3]
    assert "Nagoya" in reasons[4]
    assert "humaine" in reasons[6]
