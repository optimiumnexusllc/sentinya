/** Libellés français partagés par les interfaces. */
export const SPECIES: Record<string, string> = {
  poultry: "Volaille", shrimp: "Crevettes", fish: "Poissons", tilapia: "Tilapia", pig: "Porcins",
  cattle: "Bovins", goat: "Caprins", sheep: "Ovins",
};
export const species = (v?: string | null) => (v ? SPECIES[v] || v : "—");
export const SAMPLE_TYPES: Record<string, string> = {
  water: "Eau", air: "Air", surface: "Surface", feces: "Fèces", feather: "Plumes", swab: "Écouvillon",
  tissue: "Tissu", blood: "Sang", soil: "Sol", leaf: "Feuille",
};
export const sampleType = (v?: string | null) => (v ? SAMPLE_TYPES[v] || v : "—");
export const usd = (v: number) => new Intl.NumberFormat("fr-FR", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(v || 0);
export const fmtDate = (v?: string | null) => (v ? new Date(v).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" }) : "—");
export const fmtDateTime = (v?: string | null) => (v ? new Date(v).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "—");
export const ANALYSIS_KINDS: Record<string, string> = {
  qc: "Contrôle qualité", pathogen_panel: "Panel de pathogènes", metagenomics_16s: "Métagénomique 16S",
  barcoding: "Identification d'espèce", genotyping: "Génotypage", amr: "Résistances antibiotiques", aquaculture: "Aquaculture",
};
export const analysisKind = (v?: string | null) => (v ? ANALYSIS_KINDS[v] || v : "—");
export const ORG_KINDS: Record<string, string> = { laboratory: "Laboratoire", farm: "Élevage", cooperative: "Coopérative",
  public_health: "Santé publique", company: "Entreprise" };
