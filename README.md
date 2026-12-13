<div align="center">

![Sentinya](docs/assets/banner.png)

**Plateforme agentique de bioinformatique : de l'échantillon à la décision.**<br>
Surveillance des élevages, sélection génétique, données biologiques conformes et monétisables, pilotées par 9 agents IA.

![Version](https://img.shields.io/badge/version-0.2.0-2cf2c0?labelColor=0a111d)
![Tests](https://img.shields.io/badge/tests-50%20r%C3%A9ussis-2cf2c0?labelColor=0a111d)
![Python](https://img.shields.io/badge/Python-3.12-38bdf8?logo=python&logoColor=white&labelColor=0a111d)
![FastAPI](https://img.shields.io/badge/FastAPI-API-38bdf8?logo=fastapi&logoColor=white&labelColor=0a111d)
![Next.js](https://img.shields.io/badge/Next.js-15-8b5cf6?logo=nextdotjs&logoColor=white&labelColor=0a111d)
![Docker](https://img.shields.io/badge/d%C3%A9ploiement-1%20commande-8b5cf6?logo=docker&logoColor=white&labelColor=0a111d)

[Interfaces](#six-interfaces-un-seul-socle) ·
[Fonctionnalités](#les-10-fonctionnalités-qui-rendent-sentinya-unique) ·
[Visite guidée](#visite-guidée) ·
[Mise en production](#mise-en-production-en-une-commande) ·
[Architecture](#architecture) ·
[API](#api) ·
[Feuille de route](#feuille-de-route)

</div>

![Tableau de bord Sentinya](docs/screenshots/dashboard.png)

## En bref

- **Un bioinformaticien IA pour ceux qui n'en ont pas** : un éleveur, une coopérative ou un petit laboratoire passe d'un fichier de séquençage à une décision claire, sans écrire une ligne de code.
- **Fiable et traçable** : uniquement des pipelines validés, une note de fiabilité expliquée et un certificat signé pour chaque résultat.
- **Pensé pour le terrain** : analyse sans Internet, réponses par WhatsApp, SMS ou voix dans la langue de l'éleveur.
- **Les données restent à leurs propriétaires** : consentement, protocole de Nagoya, hébergement souverain, revenus partagés avec les contributeurs.
- **En service en une commande** : installation, HTTPS, sauvegardes, mises à jour avec retour arrière automatique.

## Sommaire

- [Pourquoi Sentinya](#pourquoi-sentinya)
- [Six interfaces, un seul socle](#six-interfaces-un-seul-socle)
- [Les 10 fonctionnalités qui rendent Sentinya unique](#les-10-fonctionnalités-qui-rendent-sentinya-unique)
- [Socle commun](#socle-commun)
- [Paiements et versements](#paiements-et-versements)
- [Visite guidée](#visite-guidée)
- [Mise en production en une commande](#mise-en-production-en-une-commande)
- [Démarrage local](#démarrage-local)
- [Architecture](#architecture)
- [Agents IA](#agents-ia)
- [Configuration](#configuration)
- [API](#api)
- [Sécurité, conformité et biosécurité](#sécurité-conformité-et-biosécurité)
- [Tests et qualité](#tests-et-qualité)
- [Feuille de route](#feuille-de-route)
- [Structure du dépôt](#structure-du-dépôt)

## Pourquoi Sentinya

Le séquençage ne coûte presque plus rien : un séquenceur portable et un laboratoire de poche suffisent.
**L'analyse, elle, reste réservée aux bioinformaticiens**, et il en manque partout, surtout dans les élevages,
l'agriculture et les pays du Sud. Sentinya comble ce vide avec trois engagements :

1. **Des résultats fiables** : pipelines validés et versionnés, seuils fixes, traçabilité complète.
2. **L'humain garde la main** : alertes sanitaires, publications de données et licences passent par une validation humaine.
3. **Les données restent à leurs propriétaires** : consentement explicite, autorisations d'accès, hébergement par région, partage des revenus.

## Six interfaces, un seul socle

Chaque public a son interface ; toutes partagent les mêmes données, les mêmes règles de conformité et le même journal d'audit.

| Interface | Pour qui | Ce qu'elle permet | Accès |
| --- | --- | --- | --- |
| **Web laboratoire** | Biologistes, techniciens, vétérinaires | Échantillons, dépôt FASTQ, analyses en langage naturel, **rapport imprimable** (PDF), **partage en lecture seule** par lien expirant et révocable | `/analyses/<id>` |
| **Application mobile terrain** | Éleveurs, collecteurs, coopératives | Application installable : **scan du code-barres du kit**, GPS, photo réduite automatiquement, caractères des animaux, signalements, alertes et conseils ; **fonctionne sans réseau** et synchronise au retour de la connexion | `/terrain` |
| **Bureau hors ligne (Edge)** | Laboratoires de terrain (MinION, Bento Lab) | Interface graphique locale : déposer un run, analyse et rapport sur place, file locale, synchronisation par **clé de poste** (sans session qui expire, révocable) | `python edge/sentinya_edge.py app` |
| **Tableau de surveillance** | Services vétérinaires, intégrateurs, groupements | Carte des sites (utilisable hors ligne), tendances, détections, **gestion des alertes** (prise en charge, confirmation vétérinaire, clôture, chronologie), **écran mural** | `/surveillance`, `/mur` |
| **Portail de données** | Entreprises d'IA, agrochimie, biotech, recherche | Catalogue, fiche avec statistiques et aperçu pseudonymisé, demande de licence, **téléchargement CSV/JSON**, **accès API par clé**, suivi des contrats (durée, plafond) | `/portail`, `/api/v1/data` |
| **Portail partenaires** | Fabricants de kits, distributeurs, réseaux de contributeurs | **Marque blanche** (nom, logo, couleurs), lien de parrainage, clients apportés, kits à code-barres, **commissions automatiques** (analyses, kits activés) | `/partenaires`, `/login?ref=CODE` |

## Les 10 fonctionnalités qui rendent Sentinya unique

| # | Fonctionnalité | Ce qui est livré |
| --- | --- | --- |
| 1 | **Agent embarqué hors ligne** | `edge/sentinya_edge.py` : contrôle qualité, détections, risque et rapport sur un portable sans Internet ; synchronisation sans doublon dès que le réseau revient |
| 2 | **Fiabilité certifiable** | Note A à D expliquée (qualité, performance sur témoins de référence, force des preuves, pipeline validé) ; certificat signé, vérifiable et rejouable |
| 3 | **Réseau d'alerte précoce One Health** | Signaux des élevages, de la faune et de l'environnement agrégés par zone, sans jamais identifier une organisation (k-anonymat) |
| 4 | **WhatsApp, SMS et voix** | Réponses en français, anglais, swahili et haoussa ; dioula et wolof en mode IA ; webhook sécurisé et simulateur intégré |
| 5 | **Sélection pour la résistance aux maladies** | Test sur descendance, précision, index combinant résistance et production, accouplements selon l'index |
| 6 | **Passeport de données** | Chaîne d'événements infalsifiable de la collecte à la licence ; revenus reversés aux contributeurs par mobile money |
| 7 | **Déclarations officielles pré-remplies** | Préparées dès la confirmation d'une alerte réglementée ; champs manquants signalés ; signature réservée au vétérinaire |
| 8 | **Assurance paramétrique et financement** | Indemnisation déclenchée par un indicateur objectif ; score de biosécurité sur 1000 pour les prêteurs |
| 9 | **Place de marché de pipelines et d'agents** | Laboratoires et fabricants de kits publient, l'équipe valide, les éditeurs touchent 70 % de chaque exécution |
| 10 | **Déploiement souverain et fédéré** | Résidence des données par région, requêtes signées avec anti-rejeu, agrégats anonymes, tolérance aux nœuds injoignables |

## Socle commun

| Module | Ce qu'il fait |
| --- | --- |
| Comptes et organisations | Multi-organisations isolées, rôles (propriétaire, vétérinaire, éleveur, scientifique…), jetons JWT |
| Échantillons | Métadonnées, géolocalisation, consentement révocable, autorisation d'accès Nagoya |
| Contrôle qualité | Dépôt FASTQ (brut ou gzip) : lectures, N50, qualité Phred, GC, verdict, empreinte SHA-256 |
| Analyses | Pipelines validés (panel de pathogènes, 16S, barcoding, génotypage), file d'exécution, retour des résultats |
| Surveillance | Score de risque 0-100 par site, historique, alertes, plans de prélèvement, carte |
| Sélection génétique | Consanguinité (Henderson), parenté génomique (VanRaden), plans d'accouplement |
| Données | Jeux de données conformes par niche, revue de biosécurité, catalogue, licences |
| Validation humaine et audit | Files de décisions pour alertes, publications et licences ; journal de chaque action |

## Paiements et versements

Sentinya encaisse les crédits d'analyse et les licences de données, puis reverse leur part aux contributeurs et aux
partenaires. Plusieurs passerelles fonctionnent en parallèle et chaque client voit celles qui servent son pays.

| Passerelle | Zone | Encaissement | Versement |
| --- | --- | --- | --- |
| **Stripe** | Monde (USD) | Cartes et portefeuilles, page hébergée | Stripe Connect |
| **Wave** | Sénégal, Côte d'Ivoire, UEMOA (XOF) | Lien Wave | Vers un numéro Wave |
| **CinetPay** | UEMOA, CEMAC, RDC, Guinée | Mobile money et cartes | — |
| **Paystack** | Nigeria, Ghana, Kenya, Afrique du Sud | Cartes, banque, mobile money | — |
| **Flutterwave** | Panafricain | Cartes, mobile money, banque | Mobile money et banque |
| **Virement bancaire** | Partout | Coordonnées affichées, réception confirmée par l'équipe | Exécuté puis confirmé |

- **Aucune donnée de carte chez Sentinya** : le payeur règle sur la page de la passerelle.
- **Chaque notification est vérifiée trois fois** :
  - sa signature HMAC est contrôlée et les notifications rejouées sont écartées ;
  - le statut est relu auprès de la passerelle ;
  - le montant et la devise sont comparés au montant attendu.
- **Les droits sont livrés une seule fois.** Un double paiement de licence est signalé pour remboursement.
- **Les licences de données s'ouvrent au paiement** (HTTP 402 avant), avec la rémunération des contributeurs.
- **Les versements sont réservés à l'équipe** : confirmation explicite, plafond unitaire et protection contre le double versement.
- **Les réglages se font depuis la console** : passerelles actives, routage par pays, taux de change, offres de crédits, réconciliation.

| Facturation du client | Console de l'équipe : passerelles |
| --- | --- |
| ![Facturation](docs/screenshots/billing.png) | ![Passerelles de paiement](docs/screenshots/payments-admin.png) |
| **Versements aux contributeurs et partenaires** | **Bac à sable de démonstration (aucun argent réel)** |
| ![Versements](docs/screenshots/payouts-admin.png) | ![Bac à sable](docs/screenshots/checkout-sandbox.png) |

Clés, adresses de notification et mise en service : **[docs/paiements.md](docs/paiements.md)**.

## Visite guidée

Interface sombre en verre dépoli : compteurs animés, jauges, radar et indicateurs en temps réel.
Captures réalisées sur les données de démonstration (`python -m app.seed`).

### Les six interfaces

**Application mobile terrain** : accueil de tournée, prélèvement (kit scanné, GPS), mesures d'un animal, signalement.

![Application mobile terrain](docs/screenshots/mobile.png)

| Web laboratoire : rapport imprimable et partage | Rapport partagé (sans compte, position arrondie) |
| --- | --- |
| ![Rapport d'analyse](docs/screenshots/report.png) | ![Rapport partagé](docs/screenshots/shared-report.png) |
| **Bureau hors ligne (Edge)** | **Tableau de surveillance et gestion des alertes** |
| ![Application de bureau hors ligne](docs/screenshots/desktop-app.png) | ![Tableau de surveillance](docs/screenshots/surveillance.png) |
| **Portail de données : fiche et aperçu** | **Portail de données : contrats** |
| ![Portail de données](docs/screenshots/portal.png) | ![Contrats](docs/screenshots/portal-contracts.png) |
| **Portail partenaires** | **Ventes et commissions** |
| ![Portail partenaires](docs/screenshots/partners.png) | ![Ventes et commissions](docs/screenshots/partners-sales.png) |
| **Connexion en marque blanche (lien de parrainage)** | **Espace d'un client apporté par le partenaire** |
| ![Connexion en marque blanche](docs/screenshots/login-partner.png) | ![Client en marque blanche](docs/screenshots/client-branded.png) |

**Écran mural de veille sanitaire** (salle de crise, actualisation automatique) :

![Écran mural](docs/screenshots/wall.png)

### Les 10 fonctionnalités

| Tableau de bord | Assistant IA (9 agents) |
| --- | --- |
| ![Tableau de bord](docs/screenshots/dashboard.png) | ![Assistant IA](docs/screenshots/agent.png) |
| **1 · Agent hors ligne** | **2 · Analyses et fiabilité certifiable** |
| ![Agent hors ligne](docs/screenshots/edge.png) | ![Analyses et fiabilité](docs/screenshots/analyses.png) |
| **3 · Réseau One Health** | **4 · WhatsApp, SMS et voix** |
| ![Réseau One Health](docs/screenshots/onehealth.png) | ![Messagerie multilingue](docs/screenshots/messaging.png) |
| **5 · Sélection et résistance** | **6 · Données, passeports et revenus** |
| ![Sélection et résistance](docs/screenshots/breeding.png) | ![Données et passeports](docs/screenshots/data.png) |
| **7 · Déclarations officielles** | **8 · Assurance et financement** |
| ![Déclarations officielles](docs/screenshots/declarations.png) | ![Assurance et financement](docs/screenshots/insurance.png) |
| **9 · Place de marché de pipelines** | **10 · Souveraineté et fédération** |
| ![Place de marché](docs/screenshots/marketplace.png) | ![Fédération](docs/screenshots/federation-admin.png) |
| **Échantillons** | **Console d'administration** |
| ![Échantillons](docs/screenshots/samples.png) | ![Console d'administration](docs/screenshots/admin.png) |

<details>
<summary>Autres écrans : connexion, kits du partenaire, marque blanche, fédération côté client</summary>

![Connexion](docs/screenshots/login.png)
![Kits du partenaire](docs/screenshots/partners-kits.png)
![Réglage de la marque blanche](docs/screenshots/partners-brand.png)
![Fédération, vue client](docs/screenshots/federation.png)

</details>

> Les nœuds partenaires de la démonstration (Sénégal, Kenya) ont des adresses fictives : la capture montre
> volontairement qu'un nœud injoignable n'empêche pas la requête fédérée d'aboutir.

## Mise en production en une commande

Sur un serveur Linux neuf (Ubuntu, Debian, Fedora, RHEL), avec un domaine qui pointe vers lui :

```bash
curl -fsSL https://raw.githubusercontent.com/optimiumnexusllc/sentinya/main/deploy/sentinya.sh \
  | sudo bash -s -- install --domain app.sentinya.com --email vous@exemple.com
```

Dépôt privé : clonez d'abord avec un jeton GitHub, puis lancez le même script.

```bash
sudo git clone https://<JETON>@github.com/optimiumnexusllc/sentinya.git /opt/sentinya
sudo /opt/sentinya/deploy/sentinya.sh install --domain app.sentinya.com --email vous@exemple.com
```

L'installation est entièrement automatique :

| Étape | Ce que fait le script |
| --- | --- |
| Prérequis | Installe git, curl, openssl et Docker ; ouvre les ports 80 et 443 du pare-feu |
| Code source | `git clone` dans `/opt/sentinya` ; crée la commande `sentinya` |
| Secrets | Génère clé de signature, mots de passe, secrets de messagerie et de fédération (`.env`, droits 600) |
| Démarrage | Construit et lance PostgreSQL, l'API, l'interface et le proxy Caddy avec HTTPS Let's Encrypt |
| Contrôle | Vérifie la santé de chaque service et l'accès au site |
| Automatisation | Programme une sauvegarde quotidienne ; affiche l'adresse et le mot de passe administrateur |

<div align="center">

![Aide du script de déploiement](docs/assets/terminal-help.png)

</div>

| Commande | Rôle |
| --- | --- |
| `sudo sentinya update` | Sauvegarde, `git pull`, reconstruction, contrôle de santé ; **retour arrière automatique** si la nouvelle version échoue |
| `sudo sentinya rollback` | Revient à la version précédente en quelques secondes |
| `sentinya status` · `sentinya logs api` · `sentinya doctor` | État et version, journaux, diagnostic (DNS, ports, disque, mémoire) |
| `sudo sentinya backup` · `sudo sentinya restore F` | Sauvegarde ou restauration complète : base, fichiers, configuration |
| `sudo sentinya schedule --auto-update` | Ajoute une mise à jour automatique chaque dimanche |

Le workflow GitHub **Déploiement** peut aussi mettre le serveur à jour après chaque CI réussie sur `main`.
Procédure complète, configuration et dépannage : **[docs/deploiement.md](docs/deploiement.md)**.

## Démarrage local

**Avec Docker** (identique à la production) :

```bash
git clone https://github.com/optimiumnexusllc/sentinya.git && cd sentinya
docker compose up -d --build                  # http://localhost
docker compose exec api python -m app.seed    # données de démonstration
```

**Sans Docker** (Python 3.11+, Node.js 20+) :

```bash
git clone https://github.com/optimiumnexusllc/sentinya.git && cd sentinya

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.seed                   # données de démonstration
uvicorn app.main:app --reload        # http://localhost:8000/docs

cd ../frontend                       # dans un autre terminal
npm install && npm run dev           # http://localhost:3000
```

**Comptes de démonstration** (mot de passe `Demo2026!`) :

| Compte | Accès |
| --- | --- |
| `demo@sentinya.io` | Coopérative cliente : surveillance, sélection, données, assurance, messagerie, assistant IA |
| `vet@sentinya.io` | Vétérinaire : confirmation des alertes réglementées, signature des déclarations |
| `ia@sentinya.io` | Acheteur de données (BioModel Labs) : portail de données, contrats, clé d'accès |
| `kits@sentinya.io` | Partenaire (BioKits Afrique) : marque blanche, kits, clients apportés, commissions |
| `thies@sentinya.io` | Client apporté par BioKits Afrique : interface à la marque du partenaire |
| `admin@sentinya.io` | Équipe Sentinya : console, validations, place de marché, fédération |

Application mobile : ouvrez `/terrain` sur un téléphone, puis « Ajouter à l'écran d'accueil ».
Application de bureau : `python edge/sentinya_edge.py app` (ou `edge/lancer-sentinya-edge.bat` sous Windows).

## Architecture

```mermaid
flowchart TB
    subgraph CLIENTS["Utilisateurs"]
        WEB["Interface web"]
        MSG["WhatsApp / SMS / voix"]
        EDGE["Agent hors ligne"]
    end
    PROXY["Caddy : HTTPS automatique"]
    API["API FastAPI : comptes, rôles, audit"]
    subgraph AG["Orchestrateur et 9 agents IA"]
        ORCH["Orchestrateur"]
    end
    subgraph MET["Métiers"]
        M1["Surveillance et One Health"]
        M2["Sélection et résistance"]
        M3["Données, passeports, revenus"]
        M4["Déclarations et assurance"]
        M5["Place de marché et fédération"]
    end
    subgraph SCI["Moteurs scientifiques"]
        QC["Contrôle qualité"]
        RISK["Risque"]
        GEN["Génétique"]
        REL["Fiabilité"]
        COMP["Conformité"]
    end
    DB[("PostgreSQL")]
    PIPE["Pipelines Nextflow"]
    SEQ["MinION, Bento Lab, séquenceurs"]
    LLM["Modèle de langage (optionnel)"]
    NODES["Nœuds fédérés"]

    CLIENTS --> PROXY --> API --> AG --> MET --> SCI
    MET --> DB
    SEQ --> PIPE -->|résultats| API
    ORCH -. faits uniquement .-> LLM
    NODES <-->|HMAC, agrégats anonymes| PROXY
```

| Couche | Technologies |
| --- | --- |
| Interface | Next.js 15, React 19, Tailwind CSS ; thème sombre, composants animés (jauges, radar, sparklines) |
| API | FastAPI, SQLAlchemy 2, Pydantic, JWT ; PostgreSQL 16 en production, SQLite en développement |
| Science | NumPy ; moteurs purs et testés (FASTQ, risque, génétique, fiabilité, résistance, fédération) |
| Agents | Orchestrateur et 9 agents ; règles hors ligne par défaut, modèle Claude en option |
| Pipelines | Nextflow, intégration EPI2ME, script de retour des résultats |
| Exploitation | Docker Compose, Caddy, script `deploy/sentinya.sh`, GitHub Actions (CI et déploiement continu) |

Détails techniques : [docs/architecture.md](docs/architecture.md).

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

**Deux modes** : **hors ligne** (par défaut), avec des réponses construites par les outils, sans Internet ni clé ;
**IA**, avec `SENTINYA_ANTHROPIC_API_KEY`, où un modèle reformule la réponse **à partir des seuls faits produits par
les outils**. Les séquences brutes ne quittent jamais la plateforme. Chaque exécution est journalisée.

## Configuration

En production, `deploy/sentinya.sh` crée le fichier `.env` avec des secrets aléatoires. Toutes les variables sont
préfixées par `SENTINYA_` (voir [.env.example](.env.example)).

| Variable | Rôle | Défaut |
| --- | --- | --- |
| `SENTINYA_DOMAIN` | Domaine public (HTTPS automatique) | vide (`http://IP`) |
| `SENTINYA_SECRET_KEY` | Signature des jetons et des certificats | générée |
| `POSTGRES_PASSWORD` | Mot de passe de la base | généré |
| `SENTINYA_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` | Compte administrateur créé au démarrage | générés |
| `SENTINYA_ANTHROPIC_API_KEY` / `SENTINYA_LLM_MODEL` | Mode IA des agents | vide / `claude-sonnet-5-5` |
| `SENTINYA_MESSAGING_WEBHOOK_SECRET` | Secret de la passerelle WhatsApp / SMS / voix | généré |
| `SENTINYA_NODE_ID` / `SENTINYA_NODE_REGION` | Identité et région du nœud | nom du serveur / `any` |
| `SENTINYA_ENFORCE_RESIDENCY` | Refuse (HTTP 451) les données hébergées dans une autre région | `false` |
| `SENTINYA_FEDERATION_SECRET` | Secret HMAC partagé entre nœuds | généré |
| `SENTINYA_MAX_UPLOAD_MB` | Taille maximale d'un dépôt FASTQ | `512` |
| `SENTINYA_DATABASE_URL` | Base de données (développement) | `sqlite:///./sentinya.db` |
| `SENTINYA_STRIPE_*`, `SENTINYA_WAVE_*`, `SENTINYA_CINETPAY_*`, `SENTINYA_PAYSTACK_*`, `SENTINYA_FLUTTERWAVE_*` | Clés des passerelles de paiement ([docs/paiements.md](docs/paiements.md)) | vides |
| `SENTINYA_BANK_TRANSFER_INSTRUCTIONS` | Coordonnées du virement bancaire | vide |
| `SENTINYA_PAYMENTS_SANDBOX` | Passerelle de démonstration sans argent réel | `false` |
| `SENTINYA_PAYOUT_MAX_USD` | Plafond d'un versement | `1000` |

## API

Documentation interactive : `/docs` (par exemple `https://app.sentinya.com/docs`).

| Préfixe | Principales routes |
| --- | --- |
| `/api/auth` | `register`, `login`, `me`, `organization`, `users`, `phone` |
| `/api/samples`, `/api/analyses` | échantillons, dépôt FASTQ et contrôle qualité, file d'analyses, détections, retour des pipelines |
| `/api/analyses/{id}/reliability`, `/certificate`, `/api/certificates/verify` | note de fiabilité, certificat signé, vérification |
| `/api/surveillance` | `sites`, risque, historique, `alerts`, `sampling-plan`, `map` |
| `/api/breeding` | `animals`, `inbreeding`, `matings`, `health-events`, `resistance`, `index-matings` |
| `/api/datahub` | `datasets`, `catalog`, `licenses`, `passport/{sample_id}`, `payouts` |
| `/api/onehealth` | `consent`, `regions`, `nearby` |
| `/api/messaging` | `inbound` (webhook), `simulate`, `logs` |
| `/api/declarations` | lister, compléter, `sign` (vétérinaire), `export` |
| `/api/insurance`, `/api/finance/score` | polices, `evaluate`, déclenchements, score de biosécurité |
| `/api/marketplace` | `publications`, `catalog`, `install`, `run` |
| `/api/federation` | `status`, `query`, `nodes`, `fanout` |
| `/api/edge` | `devices`, `sync`, `device-sync` et `device-status` (clé de poste), révocation |
| `/api/analyses/{id}/report`, `/shares`, `/api/public/reports/{token}` | rapport complet, liens de partage, lecture publique |
| `/api/field` | `bootstrap`, `kits/{code}`, `submissions` (idempotent), `samples/{id}/photo` |
| `/api/surveillance` | `overview`, `alerts/{id}/actions`, `alerts/{id}/timeline` |
| `/api/datahub/catalog/{id}`, `/contracts`, `/licenses/{id}/download` | fiche, contrats, téléchargement plafonné |
| `/api/keys`, `/api/v1/data/licenses` | clés d'accès, accès programmatique (en-tête `X-API-Key`) |
| `/api/partners` | `apply`, `me`, `me/branding`, `clients`, `sales`, `kits`, `kits/sell` ; `/api/public/brand/{code}` |
| `/api/agents` | `chat`, agents, `pipelines`, `history` |
| `/api/admin` | `reviews`, `audit`, `organizations`, `stats`, `benchmarks`, `payouts` |

```bash
TOKEN=$(curl -s -X POST https://app.sentinya.com/api/auth/login \
  -d "username=demo@sentinya.io&password=Demo2026!" | jq -r .access_token)

curl -s -X POST https://app.sentinya.com/api/agents/chat \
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
python edge/sentinya_edge.py sync --api https://app.sentinya.com --token $TOKEN --device-id 1 --device-key edge_...
```

### Brancher un pipeline

```bash
python pipelines/pathogen-panel/bin/report_to_sentinya.py \
  --classification classification.tsv --targets pipelines/pathogen-panel/targets.json \
  --species poultry --analysis-id 12 --api-url https://app.sentinya.com --token $TOKEN
```

Le score de risque du site, les alertes, les déclarations et les tâches de validation se mettent à jour automatiquement.

## Sécurité, conformité et biosécurité

- **Isolation** : chaque requête est filtrée par organisation ; un objet d'une autre organisation renvoie 404.
- **Secrets** : générés à l'installation, jamais versionnés ; mots de passe en PBKDF2-SHA256 (310 000 itérations).
- **Exploitation** : HTTPS automatique, seul le proxy est exposé, conteneurs non root, en-têtes de sécurité, sauvegardes quotidiennes avec rotation.
- **Audit** : chaque action sensible est journalisée.
- **Consentement et Nagoya** : un échantillon sans consentement, sans géolocalisation ou sans autorisation d'accès n'entre jamais dans un jeu de données commercial ; le retrait du consentement est immédiat.
- **Données humaines** : jamais commercialisées.
- **Biosécurité** : la présence de pathogènes impose une revue avant publication ; les fichiers de cibles ne contiennent que des noms de taxons, aucune séquence.
- **Diagnostic** : la plateforme ne pose pas de diagnostic officiel ; les maladies réglementées sont confirmées par un laboratoire agréé et déclarées par un vétérinaire.

## Tests et qualité

```bash
cd backend && pytest -q        # 62 tests
cd frontend && npm run build   # types et compilation
shellcheck deploy/sentinya.sh  # script de déploiement
```

Les tests couvrent les moteurs scientifiques (FASTQ, risque, consanguinité, parenté génomique, conformité), l'isolation
entre organisations et une suite par fonctionnalité : synchronisation hors ligne sans doublon, signature des certificats,
k-anonymat, webhook de messagerie, test sur descendance, chaîne des passeports, signature vétérinaire, déclencheurs
d'assurance, validation des publications, anti-rejeu et résidence des données. Une suite par interface vérifie le
partage expirant et révocable, la synchronisation mobile rejouable, l'application de bureau (y compris son refus des
requêtes venues d'autres sites), les droits sur les alertes, les plafonds de licence et les commissions des partenaires. La suite des paiements simule chaque passerelle : signatures
valides, périmées ou falsifiées, rejeu, montant modifié, routage par pays, virement confirmé à la main, double paiement
d'une licence, versements avec confirmation, plafond et protection contre le double versement, livraison unique sous
concurrence, versement à l'issue incertaine bloqué jusqu'à décision humaine.

**Accessibilité (WCAG 2.2 AA)** : chaque champ de formulaire porte un nom lisible par les lecteurs d'écran, le focus
clavier est toujours visible, les contrastes de texte atteignent au moins 4,5:1 et les animations s'arrêtent pour qui
les a désactivées dans son système.

La CI GitHub Actions exécute à chaque modification : tests de l'API, compilation de l'interface, vérification du script
de déploiement et de la configuration Compose, construction des images de production.

## Feuille de route

**Livré en v0.2**

- [x] Les 10 fonctionnalités différenciantes, chacune avec sa page et sa suite de tests
- [x] Les six interfaces : web laboratoire, mobile terrain hors ligne, bureau hors ligne, surveillance, portail de données, portail partenaires
- [x] Interface futuriste et dynamique
- [x] Déploiement tout-en-un : HTTPS, sauvegardes, mises à jour avec retour arrière, déploiement continu
- [x] Paiements multi-passerelles (Stripe, Wave, CinetPay, Paystack, Flutterwave, virement) et versements

**Avant la mise en production commerciale**

- [ ] Valider le pipeline `pathogen-panel` en laboratoire (témoins positifs et négatifs, limites de détection).
- [ ] Calibrer les seuils de qualité et de risque sur des données réelles.
- [ ] Faire relire les règles de conformité (RGPD, Nagoya, lois locales) et la liste des maladies réglementées.
- [ ] Faire relire les messages en swahili, haoussa, dioula et wolof par des locuteurs natifs.
- [ ] Brancher les passerelles de messagerie réelles (WhatsApp Business, SMS, voix).
- [ ] Ouvrir les comptes marchands (KYC) et valider chaque passerelle de paiement en mode test avec de vraies clés.
- [ ] Migrations Alembic, limitation de débit, supervision.
- [ ] Abonnements récurrents et factures fiscales.
- [ ] Partenariats assureurs et services vétérinaires officiels, pays par pays.

## Structure du dépôt

```
sentinya/
├── backend/
│   ├── app/
│   │   ├── api/          routes REST
│   │   ├── payments/     passerelles de paiement et versements
│   │   ├── agents/       orchestrateur et agents IA
│   │   ├── core/         configuration, base, sécurité, audit
│   │   ├── pipelines/    catalogue des pipelines validés
│   │   ├── science/      QC, risque, génétique, conformité, fiabilité, résistance, fédération…
│   │   ├── services/     surveillance, sélection, données, passeports, déclarations
│   │   └── seed.py       données de démonstration
│   └── tests/            62 tests
├── frontend/             Next.js 15 + Tailwind
├── edge/                 agent hors ligne : ligne de commande et application de bureau
├── pipelines/            Nextflow (pathogen-panel) et scripts de retour
├── deploy/               sentinya.sh (installation, mise à jour, sauvegardes) et Caddyfile
├── docs/                 architecture, déploiement, captures et visuels
├── docker-compose.yml
└── .github/workflows/    CI et déploiement continu
```

---

<div align="center">

**Sentinya** · © 2026 OPTIMIUM NEXUS LLC · Tous droits réservés.

</div>
