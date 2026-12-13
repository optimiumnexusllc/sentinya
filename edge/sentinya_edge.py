#!/usr/bin/env python3
"""Sentinya Edge — l'agent de terrain qui fonctionne sans Internet.

Il tourne sur un portable posé à côté d'un MinION ou d'un Bento Lab :
  1. contrôle qualité du fichier FASTQ ;
  2. conversion du rapport de classification en détections (cibles par espèce) ;
  3. score de risque et rapport d'interprétation, calculés localement ;
  4. mise en file locale (SQLite), puis synchronisation idempotente quand le réseau revient.

Usage :
  python edge/sentinya_edge.py analyze --fastq run.fastq.gz --species poultry --classification class.tsv \
      --sample-code TERRAIN-001 --sample-type water --lat 7.69 --lon -5.03 --country CI
  python edge/sentinya_edge.py list
  python edge/sentinya_edge.py sync --api http://serveur:8000 --token JWT --device-id 1 --device-key edge_...
  python edge/sentinya_edge.py app      # application de bureau (interface graphique locale)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sqlite3
import sys
import threading
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.science.fastq_qc import compute_qc  # noqa: E402
from app.science.risk import DetectionSignal, compute_site_risk  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "report_to_sentinya", ROOT / "pipelines" / "pathogen-panel" / "bin" / "report_to_sentinya.py")
_report = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_report)
DEFAULT_TARGETS = ROOT / "pipelines" / "pathogen-panel" / "targets.json"
DEFAULT_DB = Path.home() / ".sentinya-edge" / "queue.db"


class LocalQueue:
    """File locale SQLite ; partageable entre les fils d'exécution de l'application de bureau."""

    def __init__(self, path: Path = DEFAULT_DB):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS records (local_id TEXT PRIMARY KEY, payload TEXT, "
                              "synced INTEGER DEFAULT 0, created_at TEXT)")

    def add(self, record: dict) -> None:
        with self.lock:
            self.conn.execute("INSERT INTO records VALUES (?, ?, 0, ?)",
                              (record["local_id"], json.dumps(record, ensure_ascii=False), record["analyzed_at"]))
            self.conn.commit()

    def pending(self) -> list[dict]:
        with self.lock:
            rows = self.conn.execute("SELECT payload FROM records WHERE synced = 0 ORDER BY created_at").fetchall()
        return [json.loads(p) for (p,) in rows]

    def all(self) -> list[tuple[str, int]]:
        with self.lock:
            return self.conn.execute("SELECT local_id, synced FROM records ORDER BY created_at").fetchall()

    def records(self) -> list[tuple[dict, bool]]:
        with self.lock:
            rows = self.conn.execute("SELECT payload, synced FROM records ORDER BY created_at").fetchall()
        return [(json.loads(p), bool(s)) for p, s in rows]

    def mark_synced(self, ids: list[str]) -> None:
        with self.lock:
            self.conn.executemany("UPDATE records SET synced = 1 WHERE local_id = ?", [(i,) for i in ids])
            self.conn.commit()


def offline_report(qc: dict, detections: list[dict], risk) -> str:
    lines = [f"Rapport hors ligne — qualité {'exploitable' if qc.get('passed') else 'à vérifier'} "
             f"({qc.get('n_reads', 0)} lectures, Q{qc.get('mean_quality')})."]
    if not detections:
        lines.append("Aucune cible suivie détectée au-dessus du seuil.")
    for d in detections:
        flag = " (maladie réglementée suspectée)" if d["notifiable"] else ""
        lines.append(f"- {d['target']}{flag} : {d['relative_abundance']:.2%} des lectures, confiance {d['confidence']:.0%}.")
    level = {"green": "faible", "orange": "modéré", "red": "élevé"}.get(risk.level, risk.level)
    lines.append(f"Risque estimé : {level} ({risk.score}/100).")
    lines += [f"- {r}" for r in risk.recommendations[:3]]
    lines.append("Résultat provisoire : il sera relu et confirmé après synchronisation.")
    return "\n".join(lines)


def analyze(fastq: Path, species: str, sample: dict, classification: Path | None = None,
            targets: Path = DEFAULT_TARGETS, platform: str = "nanopore", queue: LocalQueue | None = None) -> dict:
    qc = compute_qc(Path(fastq).read_bytes(), platform).to_dict()
    detections: list[dict] = []
    if classification:
        tlist = json.loads(Path(targets).read_text(encoding="utf-8")).get(species, [])
        detections = _report.build_detections(_report.load_classification(str(classification)), tlist)
    risk = compute_site_risk([DetectionSignal(d["target"], d["relative_abundance"], d["confidence"], d["notifiable"], 0)
                              for d in detections])
    record = {
        "local_id": f"{sample.get('code', 'S')}-{uuid.uuid4().hex[:8]}",
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "sample": {**sample, "platform": platform},
        "qc": qc,
        "detections": detections,
        "pipeline_version": "edge-0.1.0",
        "offline_report": offline_report(qc, detections, risk),
        "local_risk": {"score": risk.score, "level": risk.level},
    }
    if queue:
        queue.add(record)
    return record


def http_post(url: str, payload: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


def sync(queue: LocalQueue, api: str, token: str, device_id: int, device_key: str, post=http_post) -> dict:
    records = queue.pending()
    if not records:
        return {"created": [], "skipped": [], "deferred": []}
    payload = {"device_id": device_id,
               "records": [{k: v for k, v in r.items() if k != "local_risk"} for r in records]}
    result = post(f"{api.rstrip('/')}/api/edge/sync", payload,
                  {"Authorization": f"Bearer {token}", "X-Device-Key": device_key})
    queue.mark_synced(result.get("created", []) + result.get("skipped", []))
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Sentinya Edge — agent de terrain hors ligne")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--fastq", type=Path, required=True)
    a.add_argument("--species", default="poultry")
    a.add_argument("--classification", type=Path)
    a.add_argument("--targets", type=Path, default=DEFAULT_TARGETS)
    a.add_argument("--platform", default="nanopore")
    a.add_argument("--sample-code", required=True)
    a.add_argument("--sample-type", default="water")
    a.add_argument("--site-id", type=int)
    a.add_argument("--lat", type=float)
    a.add_argument("--lon", type=float)
    a.add_argument("--country")
    sub.add_parser("list")
    s = sub.add_parser("sync")
    s.add_argument("--api", required=True)
    s.add_argument("--token", required=True)
    s.add_argument("--device-id", type=int, required=True)
    s.add_argument("--device-key", required=True)
    g = sub.add_parser("app", help="ouvre l'application de bureau hors ligne")
    g.add_argument("--port", type=int, default=8765)
    g.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    q = LocalQueue(args.db)
    if args.cmd == "app":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from desktop import EdgeApp, serve
        serve(EdgeApp(q, analyze, args.db.parent), args.port, not args.no_browser)
        return 0
    if args.cmd == "analyze":
        rec = analyze(args.fastq, args.species, {
            "code": args.sample_code, "sample_type": args.sample_type, "site_id": args.site_id,
            "latitude": args.lat, "longitude": args.lon, "country": args.country,
        }, args.classification, args.targets, args.platform, q)
        print(rec["offline_report"])
        print(f"\nEnregistré localement : {rec['local_id']}")
    elif args.cmd == "list":
        for local_id, synced in q.all():
            print(f"{local_id}\t{'synchronisé' if synced else 'en attente'}")
    else:
        print(json.dumps(sync(q, args.api, args.token, args.device_id, args.device_key), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
