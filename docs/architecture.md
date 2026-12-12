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

## Les 10 fonctionnalités différenciantes (v0.2)

| # | Module | Code | Mécanisme clé |
| --- | --- | --- | --- |
| 1 | Agent hors ligne | `edge/`, `api/edge.py` | File locale SQLite, synchronisation idempotente (`device_id` + `local_id` uniques), clé de poste hachée |
| 2 | Fiabilité | `science/reliability.py`, `api/reliability.py` | Note sur 100 (qualité 30, référence 40, preuves 20, pipeline 10), manifeste canonique signé HMAC-SHA256 |
| 3 | One Health | `api/onehealth.py` | Agrégation par cellule géographique, k-anonymat (≥ 3 organisations), consentement `share_signals` |
| 4 | Messagerie | `api/messaging.py` | Webhook à secret partagé, détection de langue, réponses fr/en/sw/ha, traduction IA pour dioula et wolof |
| 5 | Résistance | `science/resistance.py` | Test sur descendance, précision √(n/(n+k)), index de sélection, accouplements filtrés par parenté |
| 6 | Passeport | `services/passport.py` | Chaîne d'événements hachée SHA-256, vérification d'intégrité, répartition des revenus et versements |
| 7 | Déclarations | `services/declarations.py`, `api/declarations.py` | Brouillon à la confirmation d'une alerte réglementée, champs requis, signature réservée au vétérinaire |
| 8 | Assurance | `science/parametric.py`, `api/insurance.py` | Série de jours au-dessus d'un niveau, déclenchement unique par période, score de biosécurité 0-1000 |
| 9 | Place de marché | `api/marketplace.py` | Publication validée par l'équipe, hôtes de confiance, outils autorisés pour les agents, rémunération éditeur |
| 10 | Fédération | `science/federation.py`, `api/federation.py` | Requête signée et horodatée (anti-rejeu 5 min), calcul local, k-anonymat, fusion, résidence (HTTP 451) |

## Prochaines étapes techniques

1. Migrations Alembic et passage en PostgreSQL par défaut.
2. Worker de pipelines (file de tâches) et stockage objet compatible S3.
3. Passerelles réelles WhatsApp Business, SMS, voix et mobile money.
4. Facturation Stripe (abonnements et usage).
5. Exécutable unique pour l'agent hors ligne.
