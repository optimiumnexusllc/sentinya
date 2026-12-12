"""Catalogue des pipelines validés. Les agents ne peuvent lancer que ces pipelines-là."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Pipeline:
    key: str
    kind: str
    name: str
    version: str
    engine: str  # builtin (exécuté dans l'API), nextflow (exécuté par un worker)
    source: str
    platforms: tuple[str, ...]
    description: str


PIPELINES: dict[str, Pipeline] = {
    p.key: p
    for p in [
        Pipeline(
            "qc-builtin", "qc", "Contrôle qualité des lectures", "1.0.0", "builtin",
            "sentinya", ("nanopore", "illumina", "sanger"),
            "Lectures, longueurs, N50, qualité Phred, GC. Exécuté immédiatement.",
        ),
        Pipeline(
            "pathogen-panel", "pathogen_panel", "Panel de pathogènes d'élevage", "0.1.0", "nextflow",
            "pipelines/pathogen-panel (sur la base de wf-metagenomics EPI2ME)", ("nanopore",),
            "Recherche ciblée des pathogènes d'une espèce d'élevage + gènes de résistance.",
        ),
        Pipeline(
            "metagenomics-16s", "metagenomics_16s", "Métagénomique 16S", "0.1.0", "nextflow",
            "nf-core/ampliseq ou EPI2ME wf-16s", ("nanopore", "illumina"),
            "Composition des communautés bactériennes (sols, eau, intestin).",
        ),
        Pipeline(
            "barcoding", "barcoding", "Identification d'espèces (barcoding)", "0.1.0", "nextflow",
            "pipelines/barcoding (COI, rbcL, matK, ITS)", ("nanopore", "sanger"),
            "Identification d'espèces animales, végétales et fongiques.",
        ),
        Pipeline(
            "genotyping", "genotyping", "Génotypage à bas coût", "0.1.0", "nextflow",
            "nf-core/sarek (mode panel) ou appel de SNP sur amplicons", ("nanopore", "illumina"),
            "Appel de SNP pour la parenté et la sélection.",
        ),
    ]
}


def pipeline_for(kind: str, platform: str) -> Pipeline | None:
    for p in PIPELINES.values():
        if p.kind == kind and platform in p.platforms:
            return p
    return None
