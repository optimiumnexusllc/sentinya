"""Règles de conformité appliquées avant tout partage ou toute vente de données (métier 1)."""
from __future__ import annotations

from dataclasses import dataclass, field

# Échantillons d'origine humaine : jamais commercialisés par la plateforme.
HUMAN_SAMPLE_TYPES = {"human_blood", "human_swab", "human_tissue"}
# Catégories de détection jugées sensibles : publication soumise à revue de biosécurité.
SENSITIVE_CATEGORIES = {"pathogen"}


@dataclass
class ComplianceReport:
    eligible: list[int] = field(default_factory=list)
    excluded: list[dict] = field(default_factory=list)
    needs_biosecurity_review: bool = False
    notes: list[str] = field(default_factory=list)


def check_samples_for_dataset(samples: list, detections_by_sample: dict[int, list]) -> ComplianceReport:
    """Filtre les échantillons utilisables dans un jeu de données commercial.

    Règles : consentement explicite du contributeur ; référence d'autorisation d'accès
    (protocole de Nagoya) pour les échantillons collectés hors de l'UE/US ; aucune donnée
    humaine ; géolocalisation présente ; revue de biosécurité si des pathogènes sont présents.
    """
    rep = ComplianceReport()
    for s in samples:
        reason = None
        if not s.consent_data_sharing:
            reason = "consentement au partage absent"
        elif s.sample_type in HUMAN_SAMPLE_TYPES:
            reason = "échantillon d'origine humaine"
        elif s.latitude is None or s.longitude is None:
            reason = "géolocalisation manquante"
        elif s.country and s.country.upper() not in _NO_PERMIT_NEEDED and not s.access_permit_ref:
            reason = "autorisation d'accès (Nagoya / APA) manquante"
        if reason:
            rep.excluded.append({"sample_id": s.id, "reason": reason})
            continue
        rep.eligible.append(s.id)
        if any(getattr(d, "category", None) in SENSITIVE_CATEGORIES for d in detections_by_sample.get(s.id, [])):
            rep.needs_biosecurity_review = True
    if rep.needs_biosecurity_review:
        rep.notes.append("Des pathogènes sont présents : revue de biosécurité obligatoire avant publication.")
    rep.notes.append("Les lectures d'origine humaine doivent être retirées par le pipeline avant toute livraison.")
    return rep


# Pays pour lesquels la plateforme n'exige pas de référence d'autorisation.
# Par prudence, la liste est minimale : la France, par exemple, a son propre régime
# d'accès et de partage des avantages. À valider pays par pays avec un juriste.
_NO_PERMIT_NEEDED = {"US"}
