#!/usr/bin/env nextflow
/*
 * Sentinya — panel de pathogènes d'élevage (Nanopore).
 *
 * Squelette à valider en laboratoire : il enchaîne
 *   1. la classification taxonomique des lectures avec le workflow EPI2ME wf-metagenomics
 *      (lancé comme sous-workflow externe), puis
 *   2. la conversion du rapport en détections Sentinya et leur envoi à l'API.
 *
 * Usage :
 *   nextflow run pipelines/pathogen-panel --fastq reads.fastq.gz --analysis_id 12 \
 *       --species poultry --api_url http://localhost:8000 --api_token $SENTINYA_TOKEN
 */
nextflow.enable.dsl = 2

params.fastq       = null
params.analysis_id = null
params.species     = "poultry"
params.api_url     = "http://localhost:8000"
params.api_token   = null
params.report      = null   // rapport de classification déjà produit (pour sauter l'étape 1)
params.outdir      = "results"

process CLASSIFY {
    publishDir params.outdir, mode: 'copy'
    input:
    path reads
    output:
    path "classification.tsv"
    script:
    """
    # Remplacer par l'appel validé de wf-metagenomics (EPI2ME) ou d'un classificateur équivalent.
    # La sortie attendue est un TSV : taxon<TAB>reads
    nextflow run epi2me-labs/wf-metagenomics --fastq ${reads} --out_dir wf_out -profile standard
    python3 ${projectDir}/bin/abundance_from_epi2me.py wf_out > classification.tsv
    """
}

process REPORT {
    input:
    path classification
    script:
    """
    python3 ${projectDir}/bin/report_to_sentinya.py \
        --classification ${classification} \
        --targets ${projectDir}/targets.json \
        --species ${params.species} \
        --analysis-id ${params.analysis_id} \
        --api-url ${params.api_url} \
        --token ${params.api_token}
    """
}

workflow {
    if (!params.analysis_id || !params.api_token) error "--analysis_id et --api_token sont obligatoires"
    classification = params.report ? Channel.fromPath(params.report) : CLASSIFY(Channel.fromPath(params.fastq))
    REPORT(classification)
}
