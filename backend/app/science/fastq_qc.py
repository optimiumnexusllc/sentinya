"""Contrôle qualité de fichiers FASTQ (Nanopore, Illumina), sans dépendance externe.

Calcule les indicateurs standard : nombre de lectures, bases, longueurs (moyenne, N50),
qualité moyenne (Phred), contenu GC, part des lectures au-dessus du seuil de qualité.
"""
from __future__ import annotations

import gzip
import io
import math
from dataclasses import asdict, dataclass, field

# Seuils par plateforme : (qualité moyenne minimale, lectures minimales, longueur médiane minimale)
THRESHOLDS = {
    "nanopore": {"min_mean_q": 10.0, "min_reads": 1000, "min_median_len": 200},
    "illumina": {"min_mean_q": 28.0, "min_reads": 10000, "min_median_len": 50},
    "sanger": {"min_mean_q": 20.0, "min_reads": 1, "min_median_len": 300},
}


@dataclass
class QCResult:
    n_reads: int = 0
    total_bases: int = 0
    mean_length: float = 0.0
    median_length: float = 0.0
    n50: int = 0
    max_length: int = 0
    mean_quality: float = 0.0
    gc_percent: float = 0.0
    pct_reads_q_ok: float = 0.0
    platform: str = "nanopore"
    passed: bool = False
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _open_text(data: bytes) -> io.TextIOBase:
    if data[:2] == b"\x1f\x8b":
        return io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(data)), encoding="ascii", errors="replace")
    return io.TextIOWrapper(io.BytesIO(data), encoding="ascii", errors="replace")


def _read_mean_q(qual: str) -> float:
    """Qualité moyenne d'une lecture, calculée sur les probabilités d'erreur (méthode correcte)."""
    if not qual:
        return 0.0
    err = sum(10 ** (-(ord(c) - 33) / 10) for c in qual) / len(qual)
    return -10 * math.log10(err) if err > 0 else 60.0


def compute_qc(data: bytes, platform: str = "nanopore", max_reads: int = 2_000_000) -> QCResult:
    th = THRESHOLDS.get(platform, THRESHOLDS["nanopore"])
    res = QCResult(platform=platform)
    lengths: list[int] = []
    gc = 0
    q_ok = 0
    err_sum = 0.0
    base_count_for_q = 0

    fh = _open_text(data)
    while res.n_reads < max_reads:
        header = fh.readline()
        if not header:
            break
        seq = fh.readline().strip()
        plus = fh.readline()
        qual = fh.readline().strip()
        if not header.startswith("@") or not plus.startswith("+"):
            res.issues.append("Format FASTQ invalide (en-tête ou séparateur manquant)")
            break
        if len(seq) != len(qual):
            res.issues.append(f"Lecture {res.n_reads + 1} : séquence et qualité de longueurs différentes")
            continue
        res.n_reads += 1
        n = len(seq)
        lengths.append(n)
        su = seq.upper()
        gc += su.count("G") + su.count("C")
        if _read_mean_q(qual) >= th["min_mean_q"]:
            q_ok += 1
        err_sum += sum(10 ** (-(ord(c) - 33) / 10) for c in qual)
        base_count_for_q += n

    if res.n_reads == 0:
        res.issues.append("Aucune lecture exploitable")
        return res

    lengths.sort()
    res.total_bases = sum(lengths)
    res.mean_length = round(res.total_bases / res.n_reads, 1)
    mid = len(lengths) // 2
    res.median_length = float(lengths[mid] if len(lengths) % 2 else (lengths[mid - 1] + lengths[mid]) / 2)
    res.max_length = lengths[-1]
    half, acc = res.total_bases / 2, 0
    for L in reversed(lengths):
        acc += L
        if acc >= half:
            res.n50 = L
            break
    mean_err = err_sum / base_count_for_q if base_count_for_q else 1.0
    res.mean_quality = round(-10 * math.log10(mean_err), 2) if mean_err > 0 else 60.0
    res.gc_percent = round(100 * gc / res.total_bases, 2) if res.total_bases else 0.0
    res.pct_reads_q_ok = round(100 * q_ok / res.n_reads, 2)

    if res.mean_quality < th["min_mean_q"]:
        res.issues.append(f"Qualité moyenne {res.mean_quality} < {th['min_mean_q']}")
    if res.n_reads < th["min_reads"]:
        res.issues.append(f"Trop peu de lectures ({res.n_reads} < {th['min_reads']})")
    if res.median_length < th["min_median_len"]:
        res.issues.append(f"Lectures trop courtes (médiane {res.median_length} < {th['min_median_len']})")
    res.passed = not res.issues
    return res
