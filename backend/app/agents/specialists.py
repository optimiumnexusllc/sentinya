"""Les agents spécialisés de Sentinya. Chacun n'utilise que ses propres outils."""
from __future__ import annotations

import re

from sqlalchemy import select

from app.agents.base import Agent, AgentContext, AgentResult
from app.models import Alert, Analysis, Animal, Detection, Sample, Site
from app.pipelines.registry import PIPELINES, pipeline_for
from app.science.risk import sampling_plan
from app.services.breeding import herd, herd_inbreeding, mating_plan
from app.services.datahub import suggest_price
from app.science.compliance import check_samples_for_dataset

SPECIES_WORDS = {
    "poultry": ("volaille", "poulet", "poule", "canard", "dinde", "poultry", "chicken", "grippe aviaire", "aviaire"),
    "shrimp": ("crevette", "shrimp", "taches blanches"),
    "fish": ("poisson", "tilapia", "saumon", "truite", "fish", "pisciculture"),
    "pig": ("porc", "cochon", "pig", "swine"),
    "cattle": ("bovin", "vache", "boeuf", "cattle"),
    "goat": ("chèvre", "chevre", "caprin", "bouc", "goat"),
    "sheep": ("mouton", "brebis", "ovin", "sheep"),
}


def detect_species(text: str, default: str = "poultry") -> str:
    t = text.lower()
    for sp, words in SPECIES_WORDS.items():
        if any(w in t for w in words):
            return sp
    return default


def _int_param(ctx: AgentContext, key: str, pattern: str) -> int | None:
    if key in ctx.context:
        try:
            return int(ctx.context[key])
        except (TypeError, ValueError):
            return None
    m = re.search(pattern, ctx.message.lower())
    if not m:
        return None
    value = next((g for g in m.groups() if g), None)
    return int(value) if value else None


class IntakeAgent(Agent):
    name = "intake"
    title = "Agent d'accueil et de planification"
    description = "Transforme une question en plan de prélèvement et d'analyse."
    keywords = ("prélèvement", "prelevement", "prélever", "plan", "échantillonnage", "surveiller mon", "comment surveiller", "kit")
    tools = ("sampling_plan", "pipeline_catalog")
    guardrails = ("Ne propose que des protocoles et pipelines validés du catalogue.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        species = ctx.context.get("species") or detect_species(ctx.message)
        plan = sampling_plan(species, ctx.context.get("site_type", "farm"), ctx.context.get("head_count"),
                             ctx.context.get("season_risk", "normal"), bool(ctx.context.get("nearby_outbreak")))
        res = AgentResult(answer="", data={"plan": plan})
        res.step("sampling_plan", species=species)
        pipe = pipeline_for("pathogen_panel", "nanopore")
        res.step("pipeline_catalog", selected=pipe.key if pipe else None)
        lines = [
            f"Plan de surveillance proposé ({species}) :",
            f"- Matrices à prélever : {', '.join(plan['matrices'])}.",
            f"- {plan['sampling_points']} points de prélèvement, {plan['samples_per_week']} série(s) par semaine.",
        ]
        if pipe:
            lines.append(f"- Analyse : {pipe.name} (version {pipe.version}).")
        lines += [f"- {n}" for n in plan["notes"]]
        res.answer = "\n".join(lines)
        return res


class QCAgent(Agent):
    name = "qc"
    title = "Agent qualité"
    description = "Vérifie la qualité des données brutes et décide si elles sont exploitables."
    keywords = ("qualité", "qualite", "qc", "lectures", "n50", "phred", "exploitable", "contamination")
    tools = ("read_analysis",)
    guardrails = ("Seuils de qualité fixes, non modifiables par l'IA.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        aid = _int_param(ctx, "analysis_id", r"analyse\s*#?(\d+)")
        q = select(Analysis).where(Analysis.org_id == ctx.user.org_id, Analysis.kind == "qc")
        a = ctx.db.get(Analysis, aid) if aid else ctx.db.scalars(q.order_by(Analysis.id.desc())).first()
        res = AgentResult(answer="")
        if not a or a.org_id != ctx.user.org_id or not a.result:
            res.answer = "Je ne trouve aucun contrôle qualité terminé. Déposez un fichier FASTQ sur un échantillon."
            return res
        r = a.result
        res.step("read_analysis", analysis_id=a.id)
        res.data = {"analysis_id": a.id, "qc": r}
        verdict = "exploitable" if r.get("passed") else "à refaire ou à vérifier"
        res.answer = (
            f"Contrôle qualité de l'analyse #{a.id} : {verdict}.\n"
            f"- {r.get('n_reads')} lectures, {r.get('total_bases')} bases, N50 = {r.get('n50')}.\n"
            f"- Qualité moyenne Phred {r.get('mean_quality')}, {r.get('pct_reads_q_ok')} % des lectures au-dessus du seuil.\n"
            f"- GC = {r.get('gc_percent')} %."
        )
        if r.get("issues"):
            res.answer += "\nPoints bloquants : " + " ; ".join(r["issues"])
        return res


class BioinformaticsAgent(Agent):
    name = "bioinformatics"
    title = "Agent bioinformaticien"
    description = "Choisit le bon pipeline validé et prépare l'analyse."
    keywords = ("pipeline", "analyser", "analyse", "lancer", "séquençage", "sequencage", "16s", "barcoding", "métagénom", "genotyp", "génotyp")
    tools = ("pipeline_catalog", "queue_analysis")
    guardrails = ("Uniquement des pipelines versionnés et testés.", "Aucun code nouveau exécuté en production.")

    KIND_WORDS = {
        "metagenomics_16s": ("16s", "microbiome", "métagénom", "metagenom", "sol"),
        "barcoding": ("barcoding", "espèce", "espece", "identifier"),
        "genotyping": ("génotyp", "genotyp", "snp", "parenté"),
        "pathogen_panel": ("pathogène", "pathogene", "virus", "bactérie", "grippe", "maladie"),
    }

    def run(self, ctx: AgentContext) -> AgentResult:
        m = ctx.message.lower()
        kind = ctx.context.get("kind") or next(
            (k for k, words in self.KIND_WORDS.items() if any(w in m for w in words)), "qc"
        )
        sid = _int_param(ctx, "sample_id", r"échantillon\s*#?(\d+)|echantillon\s*#?(\d+)")
        sample = ctx.db.get(Sample, sid) if sid else None
        platform = sample.platform if sample and sample.org_id == ctx.user.org_id else ctx.context.get("platform", "nanopore")
        pipe = pipeline_for(kind, platform)
        res = AgentResult(answer="")
        res.step("pipeline_catalog", kind=kind, platform=platform, selected=pipe.key if pipe else None)
        if not pipe:
            res.answer = f"Aucun pipeline validé pour « {kind} » sur la plateforme {platform}."
            return res
        res.data = {"pipeline": pipe.key, "kind": kind}
        txt = f"Pipeline recommandé : {pipe.name} v{pipe.version} ({pipe.source}). {pipe.description}"
        if sample and sample.org_id == ctx.user.org_id:
            a = Analysis(org_id=sample.org_id, sample_id=sample.id, kind=kind, pipeline=pipe.key,
                         pipeline_version=pipe.version, status="queued", created_by=ctx.user.id)
            ctx.db.add(a)
            ctx.db.flush()
            res.step("queue_analysis", analysis_id=a.id, sample_id=sample.id)
            res.data["analysis_id"] = a.id
            txt += f"\nAnalyse #{a.id} mise en file pour l'échantillon {sample.code}."
        else:
            txt += "\nIndiquez l'échantillon (ex. « échantillon 12 ») pour que je mette l'analyse en file."
        res.answer = txt
        return res


class InterpretationAgent(Agent):
    name = "interpretation"
    title = "Agent d'interprétation"
    description = "Lit les résultats d'une analyse et rédige un rapport clair."
    keywords = ("résultat", "resultat", "rapport", "interpr", "expliquer", "explique", "détecté", "detecte")
    tools = ("read_analysis", "read_detections")
    guardrails = ("Cite son niveau de confiance.", "Signale les cas atypiques à un expert.")

    def run(self, ctx: AgentContext) -> AgentResult:
        aid = _int_param(ctx, "analysis_id", r"analyse\s*#?(\d+)")
        # Par défaut : la dernière analyse qui produit des résultats biologiques (hors contrôle qualité).
        q = select(Analysis).where(Analysis.org_id == ctx.user.org_id, Analysis.kind != "qc",
                                   Analysis.status.in_(["completed", "needs_review"]))
        a = ctx.db.get(Analysis, aid) if aid else ctx.db.scalars(q.order_by(Analysis.id.desc())).first()
        res = AgentResult(answer="")
        if not a or a.org_id != ctx.user.org_id:
            res.answer = "Je ne trouve pas d'analyse terminée à interpréter."
            return res
        dets = list(ctx.db.scalars(select(Detection).where(Detection.analysis_id == a.id)))
        res.step("read_analysis", analysis_id=a.id)
        res.step("read_detections", n=len(dets))
        res.data = {"analysis_id": a.id, "detections": [d.target for d in dets]}
        if not dets:
            res.answer = f"Analyse #{a.id} ({a.kind}) : aucune cible détectée au-dessus des seuils."
            return res
        lines = [f"Analyse #{a.id} ({a.kind}) — {len(dets)} cible(s) détectée(s) :"]
        for d in sorted(dets, key=lambda x: -x.relative_abundance):
            flag = " [RÉGLEMENTÉ]" if d.notifiable else ""
            lines.append(f"- {d.target}{flag} : {d.relative_abundance:.2%} des lectures, confiance {d.confidence:.0%}.")
            if d.confidence < 0.6:
                res.needs_human = True
        if any(d.notifiable for d in dets):
            res.needs_human = True
            lines.append("Un agent réglementé est suspecté : la confirmation doit être faite par un laboratoire agréé.")
        if res.needs_human:
            lines.append("Ce résultat est transmis pour relecture humaine.")
        res.answer = "\n".join(lines)
        return res


class SurveillanceAgent(Agent):
    name = "surveillance"
    title = "Agent de surveillance"
    description = "Suit le niveau de risque des sites et les alertes."
    keywords = ("risque", "alerte", "surveillance", "élevage", "elevage", "site", "bassin", "foyer", "épidémi")
    tools = ("list_sites", "list_alerts")
    guardrails = ("Toute alerte sur une maladie réglementée passe par un vétérinaire.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        sites = list(ctx.db.scalars(select(Site).where(Site.org_id == ctx.user.org_id).order_by(Site.risk_score.desc())))
        alerts = list(ctx.db.scalars(select(Alert).where(Alert.org_id == ctx.user.org_id, Alert.status != "dismissed")
                                     .order_by(Alert.created_at.desc()).limit(5)))
        res = AgentResult(answer="", data={"sites": [s.id for s in sites], "alerts": [a.id for a in alerts]})
        res.step("list_sites", n=len(sites))
        res.step("list_alerts", n=len(alerts))
        if not sites:
            res.answer = "Aucun site enregistré. Ajoutez vos élevages ou bassins dans l'onglet Surveillance."
            return res
        icon = {"green": "vert", "orange": "orange", "red": "rouge"}
        lines = ["État de vos sites :"] + [
            f"- {s.name} ({s.species}) : niveau {icon.get(s.risk_level, s.risk_level)}, score {s.risk_score}/100." for s in sites
        ]
        pending = [a for a in alerts if a.status == "pending_review"]
        if alerts:
            lines.append(f"{len(alerts)} alerte(s) récente(s), dont {len(pending)} en attente de validation.")
        res.needs_human = bool(pending)
        res.answer = "\n".join(lines)
        return res


class BreedingAgent(Agent):
    name = "breeding"
    title = "Agent conseiller en sélection"
    description = "Calcule la consanguinité et propose les meilleurs accouplements."
    keywords = ("accouplement", "reproduct", "sélection", "selection", "consanguin", "bouc", "bélier", "taureau", "génétique", "genetique", "troupeau")
    tools = ("herd", "inbreeding", "mating_plan")
    guardrails = ("Recommandations indicatives ; la décision reste à l'éleveur.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        species = ctx.context.get("species")
        animals = herd(ctx.db, ctx.user.org_id, species)
        res = AgentResult(answer="")
        res.step("herd", n=len(animals))
        if len(animals) < 2:
            res.answer = "Enregistrez au moins un mâle et une femelle (onglet Sélection) pour obtenir des recommandations."
            return res
        inbreeding = herd_inbreeding(animals)
        res.step("inbreeding")
        traits = sorted({t for a in animals for t in (a.traits or {})})
        trait = ctx.context.get("trait") or next((t for t in traits if t.lower() in ctx.message.lower()), traits[0] if traits else None)
        tag = {a.id: a.tag for a in animals}
        high = sorted(((tag[k], v) for k, v in inbreeding.items() if v > 0.0625), key=lambda x: -x[1])
        lines = []
        if high:
            lines.append("Animaux consanguins (F > 6,25 %) : " + ", ".join(f"{t} ({v:.1%})" for t, v in high[:5]) + ".")
        if not trait:
            lines.append("Aucun caractère mesuré : saisissez par exemple le poids à 6 mois pour classer les reproducteurs.")
            res.answer = "\n".join(lines)
            return res
        plan = mating_plan(animals, trait, float(ctx.context.get("heritability", 0.3)), 0.0625, 5, True)
        res.step("mating_plan", trait=trait, method=plan["method"])
        res.data = plan
        lines.insert(0, f"Meilleurs accouplements pour « {trait} » (méthode {plan['method']}) :")
        for p in plan["matings"]:
            lines.insert(len(lines), f"- {p['sire_tag']} x {p['dam_tag']} : valeur attendue {p['expected_offspring_value']:+.2f}, "
                                      f"consanguinité du produit {p['expected_inbreeding']:.1%}.")
        lines.append("Ces propositions sont indicatives : la décision vous appartient.")
        res.answer = "\n".join(lines)
        return res


class ComplianceAgent(Agent):
    name = "compliance"
    title = "Agent conformité et biosécurité"
    description = "Vérifie consentements, autorisations (Nagoya) et sensibilité des données avant tout partage."
    keywords = ("conformité", "conformite", "consentement", "nagoya", "rgpd", "partage", "biosécurité", "biosecurite")
    tools = ("check_samples",)
    guardrails = ("Peut bloquer un partage, jamais autoriser seul une exception.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        samples = list(ctx.db.scalars(select(Sample).where(Sample.org_id == ctx.user.org_id)))
        rep = check_samples_for_dataset(samples, {})
        res = AgentResult(answer="", data={"eligible": rep.eligible, "excluded": rep.excluded})
        res.step("check_samples", n=len(samples))
        reasons: dict[str, int] = {}
        for e in rep.excluded:
            reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
        lines = [f"{len(rep.eligible)} échantillon(s) sur {len(samples)} peuvent entrer dans un jeu de données."]
        lines += [f"- {n} écarté(s) : {r}" for r, n in reasons.items()]
        res.answer = "\n".join(lines)
        return res


class DataCommercialAgent(Agent):
    name = "data_commercial"
    title = "Agent commercial des données"
    description = "Repère les jeux de données vendables et propose un prix."
    keywords = ("jeu de données", "dataset", "vendre", "licence", "prix", "place de marché", "monétiser", "catalogue")
    tools = ("check_samples", "suggest_price")
    guardrails = ("Toute vente est validée par un humain.",)

    def run(self, ctx: AgentContext) -> AgentResult:
        samples = list(ctx.db.scalars(select(Sample).where(Sample.org_id == ctx.user.org_id)))
        rep = check_samples_for_dataset(samples, {})
        eligible = [s for s in samples if s.id in rep.eligible]
        groups: dict[str, list[int]] = {}
        for s in eligible:
            groups.setdefault(f"{s.sample_type}:{s.country or '??'}", []).append(s.id)
        res = AgentResult(answer="", needs_human=True)
        res.step("check_samples", eligible=len(eligible))
        if not groups:
            res.answer = "Aucun échantillon éligible pour l'instant (consentement, géolocalisation ou autorisation manquants)."
            return res
        lines = ["Jeux de données possibles :"]
        proposals = []
        for key, ids in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            stype, country = key.split(":")
            price = suggest_price({"n_samples": len(ids), "countries": {country: len(ids)}}, "non_exclusive")
            proposals.append({"sample_type": stype, "country": country, "sample_ids": ids, "suggested_price_usd": price})
            plural = "s" if len(ids) > 1 else ""
            lines.append(f"- {stype} ({country}) : {len(ids)} échantillon{plural}, prix indicatif {price:,.0f} USD.")
        res.step("suggest_price", n=len(proposals))
        res.data = {"proposals": proposals}
        lines.append("Toute mise en vente sera validée par l'équipe avant publication.")
        res.answer = "\n".join(lines)
        return res


class SupportAgent(Agent):
    name = "support"
    title = "Agent d'aide"
    description = "Répond aux questions générales et oriente vers le bon agent."
    tools = ("pipeline_catalog",)

    def run(self, ctx: AgentContext) -> AgentResult:
        res = AgentResult(answer="")
        res.step("pipeline_catalog", n=len(PIPELINES))
        res.answer = (
            "Je peux vous aider à : planifier des prélèvements, vérifier la qualité d'un séquençage, choisir et lancer "
            "une analyse, interpréter des résultats, suivre le risque de vos élevages, choisir des accouplements, "
            "vérifier la conformité et préparer un jeu de données. Que souhaitez-vous faire ?"
        )
        return res


AGENTS: list[Agent] = [
    IntakeAgent(), QCAgent(), BioinformaticsAgent(), InterpretationAgent(), SurveillanceAgent(),
    BreedingAgent(), ComplianceAgent(), DataCommercialAgent(), SupportAgent(),
]
AGENTS_BY_NAME = {a.name: a for a in AGENTS}
