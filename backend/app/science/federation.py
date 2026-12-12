"""F10 — Requêtes fédérées : l'analyse va vers les données, seules des statistiques agrégées circulent.

Chaque nœud (un pays, un institut) garde ses données. Un coordinateur envoie une requête signée ;
chaque nœud répond uniquement par des agrégats soumis au k-anonymat. Aucune ligne individuelle ne sort.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time

MAX_SKEW_SECONDS = 300
K_MIN = 3


def sign(body: dict, secret: str, ts: int | None = None) -> tuple[str, int]:
    ts = ts or int(time.time())
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(secret.encode(), f"{ts}.{canonical}".encode(), hashlib.sha256).hexdigest(), ts


def verify(body: dict, signature: str, ts: int, secret: str, now: int | None = None) -> bool:
    now = now or int(time.time())
    if abs(now - ts) > MAX_SKEW_SECONDS:
        return False
    expected, _ = sign(body, secret, ts)
    return hmac.compare_digest(expected, signature)


def k_anonymize(groups: dict[tuple, set], k: int = K_MIN) -> tuple[list[dict], int]:
    rows, suppressed = [], 0
    for key, members in groups.items():
        if len(members) < k:
            suppressed += 1
            continue
        rows.append({"key": list(key), "count": len(members)})
    return rows, suppressed


def merge(results: list[dict]) -> dict:
    """Additionne les agrégats de plusieurs nœuds, clé par clé."""
    total: dict[tuple, int] = {}
    for r in results:
        for row in r.get("rows", []):
            total[tuple(row["key"])] = total.get(tuple(row["key"]), 0) + row["count"]
    return {"rows": [{"key": list(k), "count": v} for k, v in sorted(total.items(), key=lambda kv: -kv[1])],
            "nodes": [r.get("node_id") for r in results], "suppressed": sum(r.get("suppressed", 0) for r in results)}
