# Architecture de Sentinya

## Couches

1. **Interfaces** : application web (Next.js) pour les laboratoires, la surveillance, la sélection, les données,
   l'assistant IA et la console d'administration. L'application mobile de terrain et l'application de bureau
   hors ligne réutiliseront la même API.
2. **API** (`backend/app/api`) : authentification JWT, rôles, isolation stricte par organisation, journal d'audit.
3. **Agents IA** (`backend/app/agents`) : orchestrateur + agents spécialisés. Chaque agent n'a accès qu'à ses outils.
4. **Métiers** (`backend/app/services`) : surveillance, sélection génétique, place de marché de données.
5. **Moteurs scientifiques** (`backend/app/science`) : contrôle qualité FASTQ, score de risque, génétique, conformité.
6. **Pipelines** (`pipelines/`) : workflows Nextflow validés et versionnés, qui renvoient leurs résultats
   à `POST /api/analyses/{id}/results`.

## Modules de l'API

| Préfixe | Rôle |
| --- | --- |
| `/api/auth` | Inscription d'une organisation, connexion, utilisateurs, organisation courante |
| `/api/samples`, `/api/analyses` | Échantillons, dépôt FASTQ avec contrôle qualité immédiat, mise en file des analyses, réception des résultats |
| `/api/surveillance` | Sites, contexte (mortalité, foyers), score de risque, alertes, plan de prélèvement, carte GeoJSON |
| `/api/breeding` | Animaux, performances, consanguinité, plans d'accouplement |
| `/api/datahub` | Jeux de données, soumission, catalogue, demandes de licence |
| `/api/agents` | Conversation avec les agents, liste des agents et des pipelines, historique |
| `/api/admin` | Files de validation, décisions, audit, organisations, statistiques |

La documentation interactive complète est servie par l'API sur `/docs`.

## Validation humaine

Les cas suivants créent une tâche dans la file de validation (`ReviewTask`) :

| Cas | Qui valide |
| --- | --- |
| Alerte sur une maladie réglementée ou niveau rouge | Vétérinaire ou responsable de l'organisation |
| Publication d'un jeu de données | Équipe Sentinya (conformité et biosécurité) |
| Demande de licence | Équipe Sentinya |

## Modèle de revenus intégré

- **Crédits d'analyse** par organisation (décomptés à chaque dépôt FASTQ).
- **Zones tarifaires** A, B, C attribuées automatiquement selon le pays.
- **Licences de données** avec part reversée aux contributeurs (`contributor_revenue_share`).
- **Hébergement** des données par région (`data_region`) pour respecter les lois locales.

## Prochaines étapes techniques

1. Migrations Alembic et passage en PostgreSQL par défaut.
2. Worker de pipelines (file de tâches) et stockage objet compatible S3.
3. Application mobile hors ligne (React Native) et notifications SMS / WhatsApp.
4. Facturation Stripe (abonnements et usage).
5. Carte interactive des sites et tableaux de bord régionaux.
