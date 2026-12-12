# Sentinya

**The early-warning intelligence for life.** Plateforme agentique de bioinformatique pour les laboratoires,
les élevages et les coopératives : du prélèvement au rapport, pilotée par des agents IA avec validation humaine.

Sentinya repose sur un socle commun et trois métiers :

| Métier | Ce que fait la plateforme |
| --- | --- |
| **Surveillance des élevages** | Plans de prélèvement (eau, air, surfaces), analyses, score de risque par site, alertes et conduite à tenir. Les maladies réglementées passent toujours par un vétérinaire et un laboratoire agréé. |
| **Sélection génétique** | Généalogie, consanguinité, parenté génomique (SNP), valeurs génétiques et plans d'accouplement pour les petits éleveurs. |
| **Place de marché de données** | Jeux de séquences annotées et géolocalisées, filtrés par consentement et autorisation d'accès (Nagoya), validés avant publication, avec partage des revenus. |

## Architecture

```
frontend/   Next.js 15 (web laboratoire, surveillance, sélection, données, assistant IA, console d'administration)
backend/    FastAPI + SQLAlchemy (API, agents IA, moteurs scientifiques, conformité, audit)
pipelines/  Pipelines Nextflow (panel de pathogènes) et conversion des résultats vers l'API
docs/       Architecture, modèle économique, feuille de route
```

Les détails sont dans [docs/architecture.md](docs/architecture.md).

## Démarrage rapide (développement)

```bash
# API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.seed                      # données de démonstration
uvicorn app.main:app --reload           # http://localhost:8000/docs

# Interface web (autre terminal)
cd frontend
npm install
npm run dev                             # http://localhost:3000
```

Comptes de démonstration (après `python -m app.seed`), mot de passe `Demo2026!` :
- `demo@sentinya.io` : coopérative cliente (surveillance, sélection, données) ;
- `admin@sentinya.io` : équipe Sentinya (console d'administration, validations de publication).

## Avec Docker

```bash
cp .env.example .env        # puis renseignez SENTINYA_SECRET_KEY, mots de passe, clé IA éventuelle
docker compose up --build   # API :8000, web :3000, PostgreSQL
```

## Agents IA

Neuf agents spécialisés (accueil et planification, qualité, bioinformaticien, interprétation, surveillance,
conseil en sélection, conformité, commercial des données, aide), coordonnés par un orchestrateur.

- **Sans clé API**, les agents fonctionnent en mode hors ligne avec des règles déterministes.
- **Avec `SENTINYA_ANTHROPIC_API_KEY`**, un grand modèle reformule les réponses à partir des seuls faits
  produits par les outils. Les séquences brutes ne sont jamais envoyées au modèle.
- Chaque exécution est journalisée (étapes, mode, agent) et les décisions sensibles créent une tâche
  dans la file de validation humaine.

## Tests

```bash
cd backend && pytest -q        # moteurs scientifiques + parcours API complets
cd frontend && npm run build   # vérification des types et compilation
```

## Points à valider avant la production

- Calibrer les seuils de qualité, de détection et de risque sur des données de validation réelles.
- Valider le pipeline `pathogen-panel` en laboratoire, avec des témoins positifs et négatifs.
- Faire relire les règles de conformité (consentement, protocole de Nagoya, RGPD, lois locales) par un juriste.
- Vérifier avec les services vétérinaires la liste des maladies réglementées par pays (`pipelines/pathogen-panel/targets.json`).
- Ajouter les migrations de base de données (Alembic), la limitation de débit et la supervision.
