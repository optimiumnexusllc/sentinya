<div align="center">

# Sentinya

**The early-warning intelligence for life**

Plateforme agentique de bioinformatique : de l'échantillon à la décision, pour les laboratoires,
les élevages, les coopératives et les entreprises qui entraînent des modèles d'IA en biologie.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![Nextflow](https://img.shields.io/badge/Nextflow-pipelines-0DC09D)
![Tests](https://img.shields.io/badge/tests-41%20r%C3%A9ussis-1f8a70)
![Statut](https://img.shields.io/badge/statut-v0.2-blue)

![Tableau de bord Sentinya](docs/screenshots/dashboard.png)

</div>

---

## Sommaire

- [Pourquoi Sentinya](#pourquoi-sentinya)
- [Fonctionnalités](#fonctionnalités)
- [Captures d'écran](#captures-décran)
- [Architecture](#architecture)
- [Agents IA](#agents-ia)
- [Mise en production en une commande](#mise-en-production-en-une-commande)
- [Démarrage rapide](#démarrage-rapide)
- [Configuration](#configuration)
- [API](#api)
- [Sécurité, conformité et biosécurité](#sécurité-conformité-et-biosécurité)
- [Tests](#tests)
- [Feuille de route](#feuille-de-route)
- [Structure du dépôt](#structure-du-dépôt)

---

## Pourquoi Sentinya

Le séquençage ne coûte presque plus rien : un séquenceur portable et un laboratoire de poche suffisent.
**L'analyse, elle, reste réservée aux bioinformaticiens**, et il en manque partout, surtout dans les
élevages, l'agriculture et les pays du Sud.

Sentinya met un **bioinformaticien IA** à disposition de ceux qui n'en ont pas, avec trois engagements :

1. **Des résultats fiables** : uniquement des pipelines validés et versionnés, des seuils fixes, une traçabilité complète.
2. **L'humain garde la main** : alertes sanitaires, publications de données et licences passent par une validation humaine.
3. **Les données restent à leurs propriétaires** : consentement explicite, autorisations d'accès (protocole de Nagoya),
   hébergement par région et partage des revenus avec les contributeurs.

## Fonctionnalités

### Socle commun

| Module | Ce qu'il fait |
| --- | --- |
| Comptes et organisations | Multi-organisations isolées, rôles (propriétaire, vétérinaire, éleveur, scientifique…), jetons JWT |
| Échantillons | Métadonnées, géolocalisation, consentement (révocable), autorisation d'accès Nagoya |
| Contrôle qualité | Dépôt FASTQ (brut ou gzip) : lectures, N50, qualité Phred, GC, verdict, empreinte SHA-256 du fichier brut |
| Analyses | Pipelines validés (panel de pathogènes, 16S, barcoding, génotypage), file d'exécution, retour des résultats |
| Surveillance | Score de risque 0-100 par site, historique, alertes, plans de prélèvement, carte |
| Sélection génétique | Consanguinité (Henderson), parenté génomique (VanRaden), plans d'accouplement |
| Données | Jeux de données conformes par niche, revue de biosécurité, catalogue, licences |
| Validation humaine et audit | Files de décisions pour alertes, publications, licences ; journal de chaque action |

### Les 10 fonctionnalités qui rendent Sentinya unique

| # | Fonctionnalité | Ce qui est livré |
| --- | --- | --- |
| 1 | **Agent embarqué hors ligne** | `edge/sentinya_edge.py` : QC, détections, risque et rapport sur un portable sans Internet ; file locale SQLite ; synchronisation idempotente avec clé de poste |
| 2 | **Fiabilité certifiable** | Note A-D expliquée (qualité, performance sur témoins de référence, force des preuves, pipeline validé) ; certificat signé HMAC, vérifiable et rejouable |
| 3 | **Réseau One Health** | Signaux de plusieurs organisations (élevages, faune, environnement) agrégés par cellule géographique avec k-anonymat ; consentement par organisation |
| 4 | **Accès multilingue WhatsApp / SMS / voix** | Webhook sécurisé, réponses en français, anglais, swahili, haoussa ; dioula et wolof détectés et traduits en mode IA ; simulateur intégré |
| 5 | **Sélection pour la résistance** | Événements sanitaires, test sur descendance, précision, index de sélection combinant résistance et production, accouplements selon l'index |
| 6 | **Passeport de données** | Chaîne d'événements hachée (collecte, analyse, inclusion, licence) ; partage des revenus et versements mobile money aux contributeurs |
| 7 | **Déclarations officielles pré-remplies** | Brouillon créé à la confirmation d'une alerte réglementée ; champs requis signalés ; signature réservée au vétérinaire ; export |
| 8 | **Assurance paramétrique et financement** | Polices à déclencheur objectif (niveau de risque pendant N jours), indemnisation calculée et transmise ; score de biosécurité 0-1000 pour les prêteurs |
| 9 | **Place de marché de pipelines et d'agents** | Laboratoires et fabricants de kits publient, l'équipe valide, les clients installent et lancent ; rémunération des éditeurs (70 %) |
| 10 | **Déploiement souverain et fédéré** | Résidence des données par région (HTTP 451), requêtes signées HMAC avec anti-rejeu, agrégats k-anonymes, fusion tolérante aux nœuds injoignables |

## Captures d'écran

Interface sombre, en verre dépoli, avec compteurs animés, jauges et indicateurs en temps réel.

| Tableau de bord | Assistant IA |
| --- | --- |
| ![Tableau de bord](docs/screenshots/dashboard.png) | ![Assistant IA](docs/screenshots/agent.png) |
| **1 · Agent hors ligne** | **2 · Analyses et fiabilité certifiable** |
| ![Agent hors ligne](docs/screenshots/edge.png) | ![Analyses](docs/screenshots/analyses.png) |
| **3 · Réseau One Health** | **4 · WhatsApp, SMS, voix** |
| ![One Health](docs/screenshots/onehealth.png) | ![Messagerie](docs/screenshots/messaging.png) |
| **5 · Sélection et résistance** | **6 · Données, passeports et revenus** |
| ![Sélection](docs/screenshots/breeding.png) | ![Données](docs/screenshots/data.png) |
| **7 · Déclarations officielles** | **8 · Assurance et financement** |
| ![Déclarations](docs/screenshots/declarations.png) | ![Assurance](docs/screenshots/insurance.png) |
| **9 · Place de marché de pipelines** | **10 · Souveraineté et fédération** |
| ![Place de marché](docs/screenshots/marketplace.png) | ![Fédération](docs/screenshots/federation-admin.png) |
| **Surveillance des élevages** | **Console d'administration** |
| ![Surveillance](docs/screenshots/surveillance.png) | ![Console](docs/screenshots/admin.png) |

<details>
<summary>Autres écrans : connexion, échantillons</summary>

![Connexion](docs/screenshots/login.png)
![Échantillons](docs/screenshots/samples.png)

</details>

> Les nœuds partenaires de la démonstration (Sénégal, Kenya) ont des adresses fictives : la capture montre
> volontairement qu'un nœud injoignable n'empêche pas la requête fédérée d'aboutir.

## Architecture

```mermaid
flowchart TB
    subgraph UI["Interfaces"]
        WEB["Web laboratoire"]
        SURV["Surveillance"]
        SEL["Sélection"]
        DATA["Place de marché"]
        ADMIN["Console d'administration"]
        MSG["WhatsApp / SMS / voix"]
    end
    EDGE["Agent embarqué hors ligne"] -->|synchronisation| API
    NODES["Nœuds fédérés partenaires"] <-->|HMAC, agrégats| API
    API["API FastAPI : authentification, rôles, audit"]
    subgraph AG["Orchestrateur et 9 agents IA"]
        ORCH["Orchestrateur"]
    end
    subgraph MET["Métiers"]
        M1["Surveillance"]
        M2["Sélection génétique"]
        M3["Données, passeports, revenus"]
        M4["One Health, déclarations, assurance"]
        M5["Place de marché, fédération"]
    end
    subgraph SCI["Moteurs scientifiques"]
        QC["Contrôle qualité FASTQ"]
        RISK["Score de risque"]
        GEN["Génétique"]
        COMP["Conformité"]
        REL["Fiabilité et certificats"]
        RES["Résistance et index"]
    end
    DB[("PostgreSQL / SQLite")]
    PIPE["Pipelines Nextflow"]
    LLM["Modèle de langage (optionnel)"]
    SEQ["MinION, Bento Lab, séquenceurs"]

    UI --> API --> AG --> MET --> SCI
    MET --> DB
    SEQ --> PIPE -->|résultats| API
    ORCH -. faits uniquement .-> LLM
```

| Dossier | Rôle |
| --- | --- |
| `backend/app/api` | Routes REST |
| `backend/app/agents` | Orchestrateur, agents spécialisés, client LLM |
| `backend/app/services` | Logique métier (surveillance, sélection, données) |
| `backend/app/science` | Moteurs scientifiques purs, testés unitairement |
| `backend/app/pipelines` | Catalogue des pipelines autorisés |
| `frontend/app` | Interface Next.js |
| `pipelines/` | Workflows Nextflow et conversion des résultats |
| `edge/` | Agent embarqué hors ligne (CLI) |

Plus de détails : [docs/architecture.md](docs/architecture.md).

## Agents IA

| Agent | Mission | Garde-fou |
| --- | --- | --- |
| Accueil et planification | Transforme une question en plan de prélèvement et d'analyse | Protocoles validés uniquement |
| Qualité | Vérifie les données brutes, décide si elles sont exploitables | Seuils fixes, non modifiables par l'IA |
| Bioinformaticien | Choisit le pipeline validé et met l'analyse en file | Aucun code nouveau en production |
| Interprétation | Explique les résultats en langage clair | Cite sa confiance, signale les cas atypiques |
| Surveillance | Suit le risque des sites et les alertes | Maladie réglementée : vétérinaire obligatoire |
| Conseil en sélection | Consanguinité et accouplements | Recommandations indicatives |
| Conformité et biosécurité | Consentements, Nagoya, sensibilité des données | Peut bloquer, jamais autoriser seul |
| Commercial des données | Repère les jeux vendables et propose un prix | Toute vente validée par un humain |
| Aide | Oriente vers le bon agent | — |

**Deux modes :**

- **Hors ligne** (par défaut) : réponses déterministes construites par les outils. Fonctionne sans Internet ni clé API.
- **IA** : avec `SENTINYA_ANTHROPIC_API_KEY`, un modèle reformule la réponse **à partir des seuls faits produits par les outils**.
  Les séquences brutes ne quittent jamais la plateforme.

Chaque exécution est journalisée (agent, étapes, mode) et consultable dans la console.

## Mise en production en une commande

Sur un serveur Linux neuf, avec un domaine qui pointe vers lui :

```bash
curl -fsSL https://raw.githubusercontent.com/optimiumnexusllc/sentinya/main/deploy/sentinya.sh \
  | sudo bash -s -- install --domain app.sentinya.com --email vous@exemple.com
```

Dépôt privé :

```bash
sudo git clone https://<JETON>@github.com/optimiumnexusllc/sentinya.git /opt/sentinya
sudo /opt/sentinya/deploy/sentinya.sh install --domain app.sentinya.com --email vous@exemple.com
```

Le script installe Docker si besoin, clone le dépôt, génère tous les secrets, construit et démarre la base,
l'API, l'interface et le proxy HTTPS (certificat Let's Encrypt automatique), vérifie la santé des services et
programme une sauvegarde quotidienne. Il affiche ensuite l'adresse du site et le mot de passe administrateur.

| Commande | Rôle |
| --- | --- |
| `sudo sentinya update` | Sauvegarde, `git pull`, reconstruction, contrôle de santé, **retour arrière automatique** en cas d'échec |
| `sudo sentinya rollback` | Revient à la version précédente en quelques secondes |
| `sentinya status` / `sentinya logs api` | État, version, santé ; journaux |
| `sudo sentinya backup` / `restore F` | Sauvegarde ou restauration complète (base, fichiers, configuration) |
| `sudo sentinya schedule --auto-update` | Mise à jour automatique hebdomadaire en plus de la sauvegarde quotidienne |
| `sentinya doctor` | Diagnostic : DNS, ports, disque, mémoire, secrets |

Le workflow GitHub **Déploiement** peut aussi mettre le serveur à jour après chaque CI réussie sur `main`.
Procédure complète : [docs/deploiement.md](docs/deploiement.md).

## Démarrage rapide

**Prérequis :** Python 3.11+, Node.js 20+.

```bash
git clone https://github.com/optimiumnexusllc/sentinya.git
cd sentinya

# API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.seed                   # données de démonstration
uvicorn app.main:app --reload        # http://localhost:8000/docs

# Interface web (dans un autre terminal)
cd frontend
npm install
npm run dev                          # http://localhost:3000
```

**Comptes de démonstration** (mot de passe `Demo2026!`) :

| Compte | Accès |
| --- | --- |
| `demo@sentinya.io` | Coopérative cliente : surveillance, sélection, données, assistant IA |
| `admin@sentinya.io` | Équipe Sentinya : console d'administration, validation des publications |

### Avec Docker

```bash
docker compose up -d --build  # base, API, interface et proxy : http://localhost
docker compose exec api python -m app.seed   # données de démonstration
```

## Configuration

Toutes les variables sont préfixées par `SENTINYA_` (voir [.env.example](.env.example)).

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `SENTINYA_DATABASE_URL` | Base de données | `sqlite:///./sentinya.db` |
| `SENTINYA_SECRET_KEY` | Signature des jetons (32 caractères minimum) | valeur de développement |
| `SENTINYA_CORS_ORIGINS` | Origines autorisées pour l'interface | `http://localhost:3000` |
| `SENTINYA_ANTHROPIC_API_KEY` | Active le mode IA des agents | vide (mode hors ligne) |
| `SENTINYA_LLM_MODEL` | Modèle utilisé | `claude-sonnet-5-5` |
| `SENTINYA_STORAGE_DIR` | Stockage des fichiers bruts | `./storage` |
| `SENTINYA_MAX_UPLOAD_MB` | Taille maximale d'un dépôt | `512` |
| `SENTINYA_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` | Compte administrateur créé au démarrage | vide |
| `SENTINYA_MESSAGING_WEBHOOK_SECRET` | Secret de la passerelle WhatsApp / SMS / voix | vide (webhook désactivé) |
| `SENTINYA_NODE_ID` / `SENTINYA_NODE_REGION` | Identité et région de ce nœud | `sentinya-main` / `any` |
| `SENTINYA_ENFORCE_RESIDENCY` | Refuse les données hébergées dans une autre région | `false` |
| `SENTINYA_FEDERATION_SECRET` | Secret HMAC partagé entre nœuds | vide (fédération désactivée) |

## API

Documentation interactive : `http://localhost:8000/docs`.

| Préfixe | Principales routes |
| --- | --- |
| `/api/auth` | `register`, `login`, `me`, `organization`, `users` |
| `/api/samples` | créer, lister, `POST /{id}/reads` (dépôt FASTQ + contrôle qualité) |
| `/api/analyses` | mettre en file, lister, détections, `POST /{id}/results` (retour des pipelines) |
| `/api/surveillance` | `sites`, `sites/{id}/risk`, `sites/{id}/context`, `alerts`, `sampling-plan`, `map` |
| `/api/breeding` | `animals`, `inbreeding`, `matings`, `health-events`, `resistance`, `index-matings` |
| `/api/datahub` | `datasets`, `catalog`, `licenses`, `passport/{sample_id}`, `payouts` |
| `/api/agents` | `chat`, liste des agents, `pipelines`, `history` |
| `/api/admin` | `reviews`, `reviews/{id}/decide`, `audit`, `organizations`, `stats`, `benchmarks`, `payouts` |
| `/api/edge` | `devices`, `sync` (idempotent, clé de poste) |
| `/api/analyses/{id}/reliability`, `/certificate` | Note de fiabilité, certificat signé ; `/api/certificates/verify` |
| `/api/onehealth` | `consent`, `regions`, `nearby` |
| `/api/messaging` | `phone`, `inbound` (webhook), `simulate`, `logs` |
| `/api/declarations` | lister, compléter, `sign` (vétérinaire), `export` |
| `/api/insurance`, `/api/finance/score` | polices, `evaluate`, déclenchements, score de biosécurité |
| `/api/marketplace` | `publications`, `catalog`, `install`, `run` |
| `/api/federation` | `status`, `query`, `nodes`, `fanout` |

Exemple : poser une question à l'assistant.

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -d "username=demo@sentinya.io&password=Demo2026!" | jq -r .access_token)

curl -s -X POST localhost:8000/api/agents/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message": "Quel est le risque de mes élevages ?"}' | jq .answer
```

### Agent embarqué hors ligne

```bash
# Sur le terrain, sans réseau
python edge/sentinya_edge.py analyze --fastq run.fastq.gz --species poultry \
  --classification classification.tsv --sample-code TERRAIN-001 --sample-type water
python edge/sentinya_edge.py list
# Dès que le réseau revient (sans doublon)
python edge/sentinya_edge.py sync --api https://votre-serveur --token $TOKEN --device-id 1 --device-key edge_...
```

### Brancher un pipeline

Un pipeline (Nextflow, EPI2ME ou un laboratoire partenaire) renvoie ses résultats ainsi :

```bash
python pipelines/pathogen-panel/bin/report_to_sentinya.py \
  --classification classification.tsv --targets pipelines/pathogen-panel/targets.json \
  --species poultry --analysis-id 12 --api-url http://localhost:8000 --token $TOKEN
```

Le score de risque du site, les alertes et les tâches de validation sont alors mis à jour automatiquement.

## Sécurité, conformité et biosécurité

- **Isolation** : chaque requête est filtrée par organisation ; un objet d'une autre organisation renvoie 404.
- **Mots de passe** : PBKDF2-SHA256 (310 000 itérations), comparaison à temps constant.
- **Audit** : chaque action sensible est journalisée.
- **Consentement et Nagoya** : un échantillon sans consentement, sans géolocalisation ou sans autorisation d'accès
  n'entre jamais dans un jeu de données commercial.
- **Données humaines** : jamais commercialisées.
- **Biosécurité** : la présence de pathogènes impose une revue avant publication ; les fichiers de cibles ne contiennent
  que des noms de taxons, aucune séquence.
- **Diagnostic** : la plateforme ne pose pas de diagnostic officiel ; les maladies réglementées sont confirmées par un
  laboratoire agréé et déclarées selon les procédures de chaque pays.

## Tests

```bash
cd backend && pytest -q        # 41 tests : moteurs scientifiques, parcours API, une suite par fonctionnalité (F1 à F10)
cd frontend && npm run build   # vérification des types et compilation
```

Les tests couvrent notamment : statistiques FASTQ, règles de risque, consanguinité (cas pleins frères/sœurs : F = 0,25),
parenté génomique, règles de conformité, isolation entre organisations, synchronisation hors ligne sans doublon,
signature et vérification des certificats, k-anonymat, webhook de messagerie, test sur descendance, intégrité de la chaîne
des passeports, signature réservée au vétérinaire, déclencheurs d'assurance, validation des publications, anti-rejeu
et résidence des données.
La CI GitHub Actions les exécute à chaque modification.

## Feuille de route

**Avant la mise en production**

- [ ] Valider le pipeline `pathogen-panel` en laboratoire (témoins positifs et négatifs, limites de détection).
- [ ] Calibrer les seuils de qualité et de risque sur des données réelles.
- [ ] Faire relire les règles de conformité (RGPD, Nagoya, lois locales) et la liste des maladies réglementées.
- [x] Déploiement automatisé, HTTPS, sauvegardes et retour arrière (`deploy/sentinya.sh`).
- [ ] Migrations Alembic, limitation de débit, supervision.
- [ ] Facturation Stripe (abonnements, crédits à l'usage, zones tarifaires).

**Livré en v0.2 : les 10 fonctionnalités différenciantes**

- [x] Agent embarqué hors ligne
- [x] Score de fiabilité certifiable
- [x] Réseau d'alerte précoce One Health
- [x] Accès multilingue par WhatsApp, SMS et voix
- [x] Sélection pour la résistance aux maladies
- [x] Passeport de données et partage des revenus
- [x] Déclarations officielles pré-remplies
- [x] Assurance paramétrique et financement
- [x] Place de marché de pipelines et d'agents
- [x] Déploiement souverain et fédéré

**Étapes suivantes**

- [ ] Brancher les vraies passerelles (WhatsApp Business, SMS, synthèse vocale) et le paiement mobile money.
- [ ] Faire relire les messages en swahili, haoussa, dioula et wolof par des locuteurs natifs.
- [ ] Signer des partenariats assureurs et services vétérinaires officiels pays par pays.
- [ ] Empaqueter l'agent hors ligne (exécutable unique, Windows et Linux ARM).

## Structure du dépôt

```
sentinya/
├── backend/
│   ├── app/
│   │   ├── api/          routes REST
│   │   ├── agents/       orchestrateur et agents IA
│   │   ├── core/         configuration, base, sécurité, audit
│   │   ├── pipelines/    catalogue des pipelines validés
│   │   ├── science/      QC, risque, génétique, conformité, fiabilité, résistance, fédération…
│   │   ├── services/     surveillance, sélection, données, passeports, déclarations
│   │   ├── models.py     modèle de données
│   │   └── seed.py       données de démonstration
│   └── tests/
├── frontend/             Next.js 15 + Tailwind
├── edge/                 agent embarqué hors ligne
├── pipelines/            Nextflow (pathogen-panel) et scripts de retour
├── docs/                 architecture et captures d'écran
├── deploy/               sentinya.sh (installation, mise à jour, sauvegardes) et Caddyfile
├── docker-compose.yml
└── .github/workflows/    CI
```

---

<div align="center">

© 2026 OPTIMIUM NEXUS LLC — Sentinya. Tous droits réservés.

</div>
