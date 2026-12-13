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
| `/api/billing`, `/api/payments`, `/api/payout-account` | Achat de crédits, paiement d'une licence, page de retour, compte de versement |
| `/api/payments/webhooks/{passerelle}` | Notifications signées de Stripe, Wave, CinetPay, Paystack, Flutterwave |
| `/api/admin/payments`, `/api/admin/payouts` | Passerelles, routage, taux, réconciliation, virements reçus, versements |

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

## Les six interfaces

| Interface | Code | Mécanismes clés |
| --- | --- | --- |
| Web laboratoire | `frontend/app/(app)/analyses/[id]`, `app/partage/[token]`, `api/reports.py`, `services/reports.py` | Rapport structuré (conclusion lisible, QC, détections, fiabilité, empreinte SHA-256) ; impression A4 ; lien de partage dont seul le haché SHA-256 est stocké, expirant (1 à 90 jours), révocable, compteur de vues ; position arrondie à 0,1° dans la version publique |
| Mobile terrain | `frontend/app/terrain`, `lib/fieldQueue.ts`, `public/sw-terrain.js`, `api/field.py` | Application installable (manifeste, service worker) ; file IndexedDB ; envoi idempotent par `client_id` ; lecture de code-barres (BarcodeDetector, saisie manuelle sinon) ; photo réduite à 1600 px avant envoi ; cache des sites, animaux et alertes |
| Bureau hors ligne | `edge/desktop.py`, `edge/sentinya_edge.py app`, `api/edge.py` (`device-sync`, `device-status`) | Serveur local stdlib sur 127.0.0.1 ; contrôle de l'en-tête Host (rebinding DNS), en-tête obligatoire et contrôle d'Origin sur les envois ; file SQLite partagée entre fils d'exécution ; clé de poste révocable, sans expiration de session |
| Surveillance | `frontend/app/(app)/surveillance`, `app/mur`, `components/SiteMap.tsx`, `api/alerts.py` | Vue d'ensemble en un appel ; carte SVG sans fond externe ; machine à états des alertes (à valider → prise en charge → confirmée/écartée → clôturée, réouverture) ; confirmation d'une maladie réglementée réservée au vétérinaire ; chronologie ; synchronisation avec la file de validation |
| Portail de données | `frontend/app/(app)/portail`, `api/dataportal.py`, `services/dataportal.py` | Enregistrements pseudonymisés (identifiant HMAC par jeu, codes retirés, position à 0,1°, mois) ; retrait du consentement effectif immédiatement ; conditions de licence (durée, plafond) ; registre des accès ; clés `sk_live_` hachées, portées, révocables |
| Portail partenaires | `frontend/app/(app)/partenaires`, `components/Brand.tsx`, `api/partners.py`, `services/partners.py` | Candidature validée par l'équipe ; marque blanche (couleurs #RRGGBB, logo https uniquement) ; parrainage à l'inscription ; commissions automatiques et uniques (analyse : 15 % du prix catalogue ; kit activé : 2 USD) ; versement depuis la console |

## Prochaines étapes techniques

1. Migrations Alembic et passage en PostgreSQL par défaut.
2. Worker de pipelines (file de tâches) et stockage objet compatible S3.
3. Passerelles réelles WhatsApp Business, SMS, voix et mobile money.
4. Facturation Stripe (abonnements et usage).
5. Exécutable unique pour l'agent hors ligne.

## Paiements

`app/payments/` isole chaque passerelle derrière un même adaptateur, avec quatre opérations :
`create_checkout`, `parse_webhook`, `verify` et `payout`. Le service (`payments/service.py`) gère le reste.

1. Il choisit les passerelles selon le pays et convertit le prix en dollars dans la devise de la passerelle.
2. Il crée un `Payment`, puis redirige le payeur vers la page hébergée.
3. À chaque notification, il vérifie la signature, puis déduplique l'événement (`PaymentEvent`, unique par passerelle et identifiant).
4. Il relit le statut auprès de la passerelle.
5. Il livre les droits une seule fois (`fulfilled`) : crédits d'analyse, ou licence avec ses conditions et la répartition des revenus.

Les versements (`PayoutTransfer`) suivent ces règles :

- ils sont lancés par l'équipe et plafonnés ;
- ils sont confirmés soit par la passerelle, soit à la main pour un virement bancaire ;
- les sommes ne sont marquées payées qu'une fois le versement réussi.

Détails et mise en service : [paiements.md](paiements.md).
