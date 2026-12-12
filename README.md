<div align="center">

# Sentinya

**The early-warning intelligence for life**

Plateforme agentique de bioinformatique : de l'échantillon à la décision, pour les laboratoires,
les élevages, les coopératives et les entreprises qui entraînent des modèles d'IA en biologie.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![Nextflow](https://img.shields.io/badge/Nextflow-pipelines-0DC09D)
![Tests](https://img.shields.io/badge/tests-17%20r%C3%A9ussis-1f8a70)
![Statut](https://img.shields.io/badge/statut-MVP%20v0.1-orange)

![Tableau de bord Sentinya](docs/screenshots/dashboard.png)

</div>

---

## Sommaire

- [Pourquoi Sentinya](#pourquoi-sentinya)
- [Fonctionnalités](#fonctionnalités)
- [Captures d'écran](#captures-décran)
- [Architecture](#architecture)
- [Agents IA](#agents-ia)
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
| Échantillons | Métadonnées, géolocalisation, consentement, référence d'autorisation d'accès |
| Contrôle qualité | Dépôt FASTQ (brut ou gzip) et calcul immédiat : lectures, N50, qualité Phred, GC, verdict |
| Analyses | Catalogue de pipelines validés (panel de pathogènes, 16S, barcoding, génotypage), file d'exécution, réception des résultats |
| Validation humaine | Files de décisions pour les alertes, publications et licences |
| Audit | Journal de chaque action (qui, quoi, quand) |

### Métier 1 : surveillance des élevages

- Plans de prélèvement environnemental par espèce (eau, air, surfaces, sédiments), adaptés à la saison et aux foyers proches.
- **Score de risque 0-100 par site**, combinant détections, tendance entre analyses et contexte (mortalité, foyers).
- Une maladie réglementée ne reste **jamais en vert** et déclenche une validation par un vétérinaire.
- Conduite à tenir immédiate et carte GeoJSON des sites.

### Métier 2 : sélection génétique pour petits éleveurs

- Généalogie et **coefficients de consanguinité** (méthode tabulaire de Henderson).
- **Parenté génomique** à partir de marqueurs SNP (matrice de VanRaden).
- Valeurs génétiques et **plans d'accouplement** qui maximisent le progrès en excluant les couples trop apparentés.

### Métier 3 : place de marché de données

- Constitution de jeux de données par niche (sols européens, espèces marines, plantes médicinales, aquaculture…).
- **Filtre de conformité automatique** : consentement, géolocalisation, autorisation Nagoya, aucune donnée humaine.
- Revue de biosécurité obligatoire, catalogue public, demandes de licence, **part de revenus pour les contributeurs**.

## Captures d'écran

| Assistant IA | Surveillance des élevages |
| --- | --- |
| ![Assistant IA](docs/screenshots/agent.png) | ![Surveillance](docs/screenshots/surveillance.png) |
| **Analyses et détections** | **Sélection génétique** |
| ![Analyses](docs/screenshots/analyses.png) | ![Sélection génétique](docs/screenshots/breeding.png) |
| **Place de marché de données** | **Console d'administration** |
| ![Données](docs/screenshots/data.png) | ![Console d'administration](docs/screenshots/admin.png) |

<details>
<summary>Écran de connexion</summary>

![Connexion](docs/screenshots/login.png)

</details>

## Architecture

```mermaid
flowchart TB
    subgraph UI["Interfaces"]
        WEB["Web laboratoire"]
        SURV["Surveillance"]
        SEL["Sélection"]
        DATA["Place de marché"]
        ADMIN["Console d'administration"]
    end
    API["API FastAPI : authentification, rôles, audit"]
    subgraph AG["Orchestrateur et 9 agents IA"]
        ORCH["Orchestrateur"]
    end
    subgraph MET["Métiers"]
        M1["Surveillance"]
        M2["Sélection génétique"]
        M3["Données et licences"]
    end
    subgraph SCI["Moteurs scientifiques"]
        QC["Contrôle qualité FASTQ"]
        RISK["Score de risque"]
        GEN["Génétique"]
        COMP["Conformité"]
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
cp .env.example .env          # renseignez au minimum SENTINYA_SECRET_KEY
docker compose up --build     # web :3000, API :8000, PostgreSQL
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

## API

Documentation interactive : `http://localhost:8000/docs`.

| Préfixe | Principales routes |
| --- | --- |
| `/api/auth` | `register`, `login`, `me`, `organization`, `users` |
| `/api/samples` | créer, lister, `POST /{id}/reads` (dépôt FASTQ + contrôle qualité) |
| `/api/analyses` | mettre en file, lister, détections, `POST /{id}/results` (retour des pipelines) |
| `/api/surveillance` | `sites`, `sites/{id}/risk`, `sites/{id}/context`, `alerts`, `sampling-plan`, `map` |
| `/api/breeding` | `animals`, `animals/{id}/traits`, `inbreeding`, `matings` |
| `/api/datahub` | `datasets`, `datasets/{id}/submit`, `catalog`, `catalog/{id}/license`, `licenses` |
| `/api/agents` | `chat`, liste des agents, `pipelines`, `history` |
| `/api/admin` | `reviews`, `reviews/{id}/decide`, `audit`, `organizations`, `stats` |

Exemple : poser une question à l'assistant.

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -d "username=demo@sentinya.io&password=Demo2026!" | jq -r .access_token)

curl -s -X POST localhost:8000/api/agents/chat \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message": "Quel est le risque de mes élevages ?"}' | jq .answer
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
cd backend && pytest -q        # 17 tests : moteurs scientifiques et parcours API complets
cd frontend && npm run build   # vérification des types et compilation
```

Les tests couvrent notamment : statistiques FASTQ, règles de risque, consanguinité (cas pleins frères/sœurs : F = 0,25),
parenté génomique, règles de conformité, isolation entre organisations, parcours surveillance, sélection et données.
La CI GitHub Actions les exécute à chaque modification.

## Feuille de route

**Avant la mise en production**

- [ ] Valider le pipeline `pathogen-panel` en laboratoire (témoins positifs et négatifs, limites de détection).
- [ ] Calibrer les seuils de qualité et de risque sur des données réelles.
- [ ] Faire relire les règles de conformité (RGPD, Nagoya, lois locales) et la liste des maladies réglementées.
- [ ] Migrations Alembic, limitation de débit, supervision, sauvegardes.
- [ ] Facturation Stripe (abonnements, crédits à l'usage, zones tarifaires).

**Ce qui rendra Sentinya unique**

- [ ] **Agent embarqué hors ligne** : analyse et interprétation sur un portable à côté du séquenceur, sans Internet.
- [ ] **Score de fiabilité certifiable** pour chaque résultat, calibré sur des échantillons de référence et rejouable à l'identique.
- [ ] **Réseau d'alerte précoce « One Health »** : signaux anonymisés agrégés entre élevages, faune et environnement, par région.
- [ ] **Accès vocal multilingue** par WhatsApp, SMS et voix (français, anglais, dioula, wolof, swahili, haoussa…).
- [ ] **Sélection pour la résistance aux maladies**, nourrie par les données de surveillance.
- [ ] **Passeport de données** : consentement, origine et partage des revenus tracés jusqu'au contributeur, paiement mobile.
- [ ] **Déclarations officielles pré-remplies**, signées par le vétérinaire.
- [ ] **Assurance paramétrique** et financement des éleveurs déclenchés par les indicateurs de risque.
- [ ] **Place de marché de pipelines et d'agents** publiés par des laboratoires et des fabricants de kits.
- [ ] **Déploiement souverain et fédéré** : l'analyse va vers les données, pas l'inverse.

## Structure du dépôt

```
sentinya/
├── backend/
│   ├── app/
│   │   ├── api/          routes REST
│   │   ├── agents/       orchestrateur et agents IA
│   │   ├── core/         configuration, base, sécurité, audit
│   │   ├── pipelines/    catalogue des pipelines validés
│   │   ├── science/      QC FASTQ, risque, génétique, conformité
│   │   ├── services/     surveillance, sélection, données
│   │   ├── models.py     modèle de données
│   │   └── seed.py       données de démonstration
│   └── tests/
├── frontend/             Next.js 15 + Tailwind
├── pipelines/            Nextflow (pathogen-panel) et scripts de retour
├── docs/                 architecture et captures d'écran
├── docker-compose.yml
└── .github/workflows/    CI
```

---

<div align="center">

© 2026 OPTIMIUM NEXUS LLC — Sentinya. Tous droits réservés.

</div>
