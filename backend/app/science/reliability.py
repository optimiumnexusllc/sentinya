"""F2 — Score de fiabilité d'un résultat et certificat rejouable.

Le score (0-100) répond à la question « à quel point puis-je me fier à ce résultat ? ». Il combine :
- la qualité des données brutes (contrôle qualité) ;
- les performances mesurées du pipeline sur des échantillons de référence (sensibilité, spécificité) ;
- la force des preuves pour chaque détection (lectures, confiance) ;
- le statut de validation du pipeline.
Chaque facteur est expliqué, pour que l'utilisateur sache quoi améliorer.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
from dataclasses import dataclass, field


@dataclass
class BenchmarkStats:
    true_pos: int
    false_neg: int
    true_neg: int
    false_pos: int

    @property
    def sensitivity(self) -> float:
        d = self.true_pos + self.false_neg
        return self.true_pos / d if d else 0.0

    @property
    def specificity(self) -> float:
        d = self.true_neg + self.false_pos
        return self.true_neg / d if d else 0.0

    @property
    def n(self) -> int:
        return self.true_pos + self.false_neg + self.true_neg + self.false_pos


@dataclass
class Reliability:
    score: float
    grade: str
    factors: list[dict] = field(default_factory=list)
    advice: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"score": self.score, "grade": self.grade, "factors": self.factors, "advice": self.advice}


def _grade(score: float) -> str:
    return "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "D"


def compute_reliability(qc: dict | None, detections: list[dict], benchmark: BenchmarkStats | None,
                        pipeline_validated: bool) -> Reliability:
    factors, advice = [], []

    # 1. Qualité des données (30 points)
    if qc:
        q = 30.0 if qc.get("passed") else 12.0
        q *= min(1.0, max(0.3, (qc.get("mean_quality") or 0) / 20))
        factors.append({"name": "Qualité des données", "points": round(q, 1), "max": 30,
                        "detail": f"Q{qc.get('mean_quality')} · {qc.get('n_reads')} lectures"})
        if not qc.get("passed"):
            advice.append("Refaire le séquençage ou augmenter la profondeur : le contrôle qualité n'est pas validé.")
    else:
        q = 10.0
        factors.append({"name": "Qualité des données", "points": q, "max": 30, "detail": "contrôle qualité absent"})
        advice.append("Déposer le fichier FASTQ pour que la qualité soit mesurée.")

    # 2. Performance mesurée du pipeline (40 points)
    if benchmark and benchmark.n >= 10:
        weight = min(1.0, math.log10(benchmark.n) / 2)  # 100 échantillons de référence = poids maximal
        b = 40.0 * ((benchmark.sensitivity + benchmark.specificity) / 2) * (0.6 + 0.4 * weight)
        factors.append({"name": "Performance de référence", "points": round(b, 1), "max": 40,
                        "detail": f"sensibilité {benchmark.sensitivity:.0%}, spécificité {benchmark.specificity:.0%}, "
                                  f"{benchmark.n} échantillons de référence"})
        if benchmark.n < 100:
            advice.append("Étendre la validation du pipeline à au moins 100 échantillons de référence.")
    else:
        b = 10.0
        factors.append({"name": "Performance de référence", "points": b, "max": 40,
                        "detail": "pipeline pas encore étalonné sur des échantillons de référence"})
        advice.append("Étalonner le pipeline sur des témoins positifs et négatifs connus.")

    # 3. Force des preuves (20 points)
    if detections:
        per = [min(1.0, d.get("confidence", 0)) * min(1.0, math.log10(max(d.get("reads", 1), 1) + 1) / 2.5)
               for d in detections]
        e = 20.0 * (sum(per) / len(per))
        weak = [d["target"] for d, p in zip(detections, per) if p < 0.5]
        factors.append({"name": "Force des preuves", "points": round(e, 1), "max": 20,
                        "detail": f"{len(detections)} détection(s)" + (f", {len(weak)} faible(s)" if weak else "")})
        if weak:
            advice.append("Confirmer par PCR ciblée : " + ", ".join(weak[:3]) + ".")
    else:
        e = 14.0
        factors.append({"name": "Force des preuves", "points": e, "max": 20, "detail": "aucune détection à étayer"})

    # 4. Statut du pipeline (10 points)
    v = 10.0 if pipeline_validated else 4.0
    factors.append({"name": "Pipeline validé", "points": v, "max": 10,
                    "detail": "version validée" if pipeline_validated else "version en cours de validation"})

    score = round(q + b + e + v, 1)
    return Reliability(score=score, grade=_grade(score), factors=factors, advice=advice)


def _normalize(value):
    """Forme canonique indépendante du langage : 10.0 et 10 s'écrivent pareil (JavaScript ne les distingue pas)."""
    if isinstance(value, dict):
        return {k: _normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def sign_manifest(manifest: dict, secret: str) -> str:
    canonical = json.dumps(_normalize(manifest), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hmac.new(secret.encode(), canonical.encode(), hashlib.sha256).hexdigest()


def verify_manifest(manifest: dict, signature: str, secret: str) -> bool:
    return hmac.compare_digest(sign_manifest(manifest, secret), signature)


def sha256_file(path: str | None) -> str | None:
    if not path:
        return None
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None
