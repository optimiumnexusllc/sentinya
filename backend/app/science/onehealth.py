"""F3 — Réseau d'alerte précoce « One Health ».

Les détections des organisations volontaires sont regroupées par cellule géographique et par cible.
Protection de la vie privée par k-anonymat : une cellule n'est publiée que si elle réunit au moins
K sites distincts appartenant à au moins 2 organisations. Aucun nom, aucune coordonnée exacte n'est publié.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

K_MIN_SITES = 3
K_MIN_ORGS = 2

DOMAIN = {"farm": "animal", "pond": "animal", "lab": "animal", "field": "environment",
          "environment": "environment", "wildlife": "wildlife"}


@dataclass
class Signal:
    org_id: int
    site_id: int
    site_type: str
    latitude: float
    longitude: float
    target: str
    confidence: float
    notifiable: bool


def cell_of(lat: float, lon: float, size: float) -> tuple[float, float]:
    return (math.floor(lat / size) * size, math.floor(lon / size) * size)


def aggregate(signals: list[Signal], cell_size: float = 1.0, k_sites: int = K_MIN_SITES,
              k_orgs: int = K_MIN_ORGS) -> dict:
    groups: dict[tuple, list[Signal]] = defaultdict(list)
    for s in signals:
        groups[(*cell_of(s.latitude, s.longitude, cell_size), s.target)].append(s)

    cells, suppressed = [], 0
    for (clat, clon, target), items in groups.items():
        sites = {s.site_id for s in items}
        orgs = {s.org_id for s in items}
        if len(sites) < k_sites or len(orgs) < k_orgs:
            suppressed += 1
            continue
        domains = sorted({DOMAIN.get(s.site_type, "animal") for s in items})
        notifiable = any(s.notifiable for s in items)
        level = "alert" if notifiable or len(domains) > 1 else "watch"
        cells.append({
            "cell": {"south": clat, "west": clon, "north": clat + cell_size, "east": clon + cell_size,
                     "center": [round(clat + cell_size / 2, 4), round(clon + cell_size / 2, 4)]},
            "target": target,
            "n_sites": len(sites),
            "n_organizations": len(orgs),
            "n_detections": len(items),
            "mean_confidence": round(sum(s.confidence for s in items) / len(items), 3),
            "notifiable": notifiable,
            "domains": domains,
            "level": level,
        })
    cells.sort(key=lambda c: (c["level"] != "alert", -c["n_sites"]))
    return {"cell_size_degrees": cell_size, "k_anonymity": {"min_sites": k_sites, "min_organizations": k_orgs},
            "cells": cells, "suppressed_groups": suppressed}


def neighbours(lat: float, lon: float, size: float) -> set[tuple[float, float]]:
    clat, clon = cell_of(lat, lon, size)
    return {(round(clat + i * size, 6), round(clon + j * size, 6)) for i in (-1, 0, 1) for j in (-1, 0, 1)}
