#!/usr/bin/env python3
"""Convertit un rapport de classification (taxon<TAB>reads) en détections Sentinya et les envoie à l'API.

Ne dépend que de la bibliothèque standard, pour tourner sur un portable de terrain.
"""
import argparse
import json
import sys
import urllib.request


def load_classification(path: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            taxon, reads = line.rstrip("\n").split("\t")[:2]
            counts[taxon] = counts.get(taxon, 0) + int(reads)
    return counts


def build_detections(counts: dict[str, int], targets: list[dict], min_reads: int = 5) -> list[dict]:
    total = sum(counts.values()) or 1
    out = []
    for t in targets:
        reads = sum(n for taxon, n in counts.items() if taxon.lower().startswith(t["taxon"].lower()))
        if reads < min_reads:
            continue
        # Confiance simple : croît avec le nombre de lectures (à recalibrer sur données de validation).
        confidence = round(min(0.99, 0.5 + 0.1 * (reads ** 0.5) / 3), 2)
        out.append({"target": t["label"], "category": "pathogen", "reads": reads,
                    "relative_abundance": round(reads / total, 6), "confidence": confidence,
                    "notifiable": bool(t.get("notifiable"))})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--classification", required=True)
    ap.add_argument("--targets", required=True)
    ap.add_argument("--species", required=True)
    ap.add_argument("--analysis-id", required=True, type=int)
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--token", required=True)
    ap.add_argument("--min-reads", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    with open(a.targets, encoding="utf-8") as fh:
        targets = json.load(fh).get(a.species, [])
    detections = build_detections(load_classification(a.classification), targets, a.min_reads)
    payload = {"detections": detections, "qc_passed": True, "pipeline_version": "0.1.0"}
    if a.dry_run:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    req = urllib.request.Request(
        f"{a.api_url.rstrip('/')}/api/analyses/{a.analysis_id}/results",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {a.token}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        print(resp.read().decode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
