# Déploiement, mise à jour et mise en service

Toute l'exploitation de Sentinya passe par un seul script : [`deploy/sentinya.sh`](../deploy/sentinya.sh).
Il installe les prérequis, clone le dépôt, génère les secrets, construit et démarre la plateforme, obtient le
certificat HTTPS, vérifie la santé des services, programme les sauvegardes et gère les mises à jour avec retour
arrière automatique.

## Sommaire

1. [Ce qu'il vous faut](#1-ce-quil-vous-faut)
2. [Installation en une commande](#2-installation-en-une-commande)
3. [Ce que fait l'installation](#3-ce-que-fait-linstallation)
4. [Mise à jour](#4-mise-à-jour)
5. [Exploitation au quotidien](#5-exploitation-au-quotidien)
6. [Sauvegardes et restauration](#6-sauvegardes-et-restauration)
7. [Déploiement continu depuis GitHub](#7-déploiement-continu-depuis-github)
8. [Configuration](#8-configuration)
9. [Architecture de production](#9-architecture-de-production)
10. [Dépannage](#10-dépannage)
11. [Développement local](#11-développement-local)

---

## 1. Ce qu'il vous faut

| Élément | Minimum conseillé |
| --- | --- |
| Serveur | Ubuntu 22.04/24.04, Debian 12, Fedora, RHEL/Rocky 9 (Linux 64 bits) |
| Ressources | 2 vCPU, 4 Go de mémoire (2 Go suffisent hors construction), 20 Go de disque |
| Réseau | Ports 80 et 443 ouverts |
| Domaine (recommandé) | Un enregistrement DNS **A** de votre domaine vers l'IP du serveur, par exemple `app.sentinya.com` |
| Accès | Un compte root ou sudo |

Docker, git, curl et openssl sont installés automatiquement s'ils manquent.

## 2. Installation en une commande

### Dépôt public

```bash
curl -fsSL https://raw.githubusercontent.com/optimiumnexusllc/sentinya/main/deploy/sentinya.sh \
  | sudo bash -s -- install --domain app.sentinya.com --email vous@exemple.com
```

### Dépôt privé (ou installation pas à pas)

```bash
# 1. Cloner le dépôt (jeton GitHub avec accès en lecture, ou clé SSH)
sudo git clone https://<JETON>@github.com/optimiumnexusllc/sentinya.git /opt/sentinya
# ou : sudo git clone git@github.com:optimiumnexusllc/sentinya.git /opt/sentinya

# 2. Installer et mettre en service
cd /opt/sentinya
sudo ./deploy/sentinya.sh install --domain app.sentinya.com --email vous@exemple.com
```

### Options utiles

| Option | Effet |
| --- | --- |
| `--domain D` | Domaine public ; HTTPS automatique (Let's Encrypt). Sans domaine : `http://IP-du-serveur` |
| `--email E` | E-mail du certificat et du compte administrateur |
| `--anthropic-key K` | Active le mode IA des agents |
| `--demo` | Charge les données de démonstration (à éviter sur un serveur public) |
| `--dir CHEMIN` | Dossier d'installation (défaut `/opt/sentinya`) |
| `--branch B`, `--repo URL` | Autre branche ou autre dépôt |
| `-y` | Aucune question |

À la fin, le script affiche l'adresse du site, celle de la documentation de l'API et **le mot de passe administrateur
généré** (conservé aussi dans `/opt/sentinya/.env`, lisible par root uniquement).

## 3. Ce que fait l'installation

| Étape | Détail |
| --- | --- |
| Prérequis | Installe git, curl, openssl, puis Docker et Docker Compose (script officiel `get.docker.com`) ; ouvre 80 et 443 dans ufw ou firewalld |
| Code source | `git clone` du dépôt dans `/opt/sentinya` ; crée la commande `sentinya` |
| Secrets | Crée `.env` (droits 600) : clé de signature, mot de passe PostgreSQL, compte administrateur, secrets de messagerie et de fédération, identité du nœud |
| DNS | Vérifie que le domaine pointe vers le serveur et prévient sinon |
| Construction | Construit les images `sentinya-api` et `sentinya-web`, étiquetées avec le commit git |
| Démarrage | Lance PostgreSQL, l'API, l'interface et le proxy Caddy (HTTPS automatique) |
| Contrôle | Attend que chaque service soit sain, puis interroge `/api/health` à travers le proxy |
| Automatisation | Programme une sauvegarde quotidienne (03:17) avec rotation |

## 4. Mise à jour

```bash
sudo sentinya update
```

Déroulement :

1. vérifie l'absence de modifications locales (sinon `--force` les met de côté avec `git stash`) ;
2. récupère les nouveaux commits et affiche leur liste ; ne fait rien si tout est déjà à jour ;
3. **sauvegarde** la base, les fichiers et la configuration ;
4. met le code à jour, ajoute au `.env` les nouvelles clés éventuelles sans toucher aux existantes ;
5. construit les nouvelles images et redémarre ;
6. contrôle la santé ; **en cas d'échec, revient automatiquement à la version précédente** et le signale.

Options : `--force` reconstruit même sans nouveau commit. Pour revenir manuellement en arrière :

```bash
sudo sentinya rollback
```

Les trois dernières versions restent en cache : le retour arrière prend quelques secondes.

Mise à jour automatique chaque dimanche à 04:43 (avec le même retour arrière) :

```bash
sudo sentinya schedule --auto-update
```

## 5. Exploitation au quotidien

| Commande | Rôle |
| --- | --- |
| `sentinya status` | Version en service, état des conteneurs, santé du site, dernière sauvegarde |
| `sentinya logs` / `sentinya logs api` | Journaux en continu (tous, ou `api`, `web`, `db`, `proxy`) |
| `sentinya restart [svc]` | Redémarre tout ou un service, puis vérifie la santé |
| `sentinya stop` / `sentinya start` | Arrête ou relance |
| `sentinya doctor` | Diagnostic : prérequis, DNS, ports, disque, mémoire, secrets |
| `sentinya demo` | Charge la démonstration (comptes `demo@`, `vet@`, mot de passe `Demo2026!`) |
| `sentinya uninstall` | Arrête et retire les conteneurs (données conservées) ; `--purge` supprime tout |

## 6. Sauvegardes et restauration

```bash
sudo sentinya backup                                   # à la demande
sudo sentinya restore /opt/sentinya/backups/sentinya-20261212-031700.tar.gz
```

Chaque archive (droits 600) contient l'export PostgreSQL, les fichiers bruts déposés, le `.env` et le commit en
service. Les 14 dernières sont conservées (`SENTINYA_BACKUP_KEEP`). Copiez régulièrement le dossier `backups/` hors du
serveur (stockage objet, autre machine) : une sauvegarde restée sur le même disque ne protège pas d'une panne de ce disque.

## 7. Déploiement continu depuis GitHub

Le workflow [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) met le serveur à jour après chaque CI
réussie sur `main`, ou à la demande (onglet Actions → Déploiement → Run workflow).

1. Sur le serveur, créez un utilisateur de déploiement autorisé à lancer le script sans mot de passe :

   ```bash
   sudo adduser --disabled-password --gecos "" deploy
   echo 'deploy ALL=(root) NOPASSWD:SETENV: /opt/sentinya/deploy/sentinya.sh' | sudo tee /etc/sudoers.d/sentinya
   sudo -u deploy ssh-keygen -t ed25519 -N "" -f /home/deploy/.ssh/id_ed25519
   sudo -u deploy sh -c 'cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys'
   sudo cat /home/deploy/.ssh/id_ed25519      # clé privée à copier dans GitHub
   ```

2. Dans GitHub → Settings → Secrets and variables → Actions :

   | Type | Nom | Valeur |
   | --- | --- | --- |
   | Variable | `DEPLOY_ENABLED` | `true` |
   | Secret | `DEPLOY_HOST` | IP ou domaine du serveur |
   | Secret | `DEPLOY_USER` | `deploy` |
   | Secret | `DEPLOY_SSH_KEY` | la clé privée ci-dessus |
   | Secret | `DEPLOY_PORT` | facultatif (22 par défaut) |
   | Variable | `DEPLOY_DIR` | facultatif (`/opt/sentinya` par défaut) |

3. Pour un dépôt privé, le serveur doit pouvoir faire `git fetch` : clé de déploiement GitHub en lecture seule, ou
   jeton dans l'URL du dépôt (`git -C /opt/sentinya remote set-url origin https://<JETON>@github.com/…`).

La CI vérifie aussi le script (shellcheck), la configuration Compose et la construction des images de production.

## 8. Configuration

Le fichier `/opt/sentinya/.env` est créé par le script. Modifiez-le puis lancez `sudo sentinya restart`.

| Variable | Rôle |
| --- | --- |
| `SENTINYA_DOMAIN` | Domaine public |
| `SENTINYA_SITE_ADDRESS`, `SENTINYA_PUBLIC_URL` | Calculées par le script à partir du domaine |
| `SENTINYA_ACME_EMAIL` | E-mail Let's Encrypt |
| `SENTINYA_SECRET_KEY` | Signature des jetons et des certificats (ne jamais changer en production sans raison) |
| `POSTGRES_PASSWORD` | Mot de passe de la base |
| `SENTINYA_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` | Compte administrateur créé au premier démarrage |
| `SENTINYA_ANTHROPIC_API_KEY`, `SENTINYA_LLM_MODEL` | Mode IA des agents |
| `SENTINYA_MESSAGING_WEBHOOK_SECRET` | Secret de la passerelle WhatsApp / SMS / voix |
| `SENTINYA_NODE_ID`, `SENTINYA_NODE_REGION`, `SENTINYA_ENFORCE_RESIDENCY`, `SENTINYA_FEDERATION_SECRET` | Déploiement souverain et fédéré |
| `SENTINYA_MAX_UPLOAD_MB` | Taille maximale d'un dépôt FASTQ |
| `SENTINYA_HTTP_PORT`, `SENTINYA_HTTPS_PORT` | Ports publics si 80/443 sont déjà pris (HTTPS automatique impossible hors 80/443) |
| `SENTINYA_STRIPE_*`, `SENTINYA_WAVE_*`, `SENTINYA_CINETPAY_*`, `SENTINYA_PAYSTACK_*`, `SENTINYA_FLUTTERWAVE_*`, `SENTINYA_BANK_TRANSFER_INSTRUCTIONS` | Passerelles de paiement : clés et adresses de notification dans [paiements.md](paiements.md). `SENTINYA_PAYMENTS_SANDBOX` reste à `false` (le script le force et avertit sinon) |

Variables du script : `SENTINYA_DIR`, `SENTINYA_BRANCH`, `SENTINYA_REPO`, `SENTINYA_BACKUP_KEEP`,
`SENTINYA_HEALTH_TIMEOUT`, `SENTINYA_SKIP_DEPS=1`.

## 9. Architecture de production

```mermaid
flowchart LR
    U["Navigateur, WhatsApp, agents hors ligne"] -->|HTTPS 443| P["Caddy<br/>certificats automatiques"]
    P -->|/api, /docs| A["API FastAPI<br/>2 workers"]
    P -->|le reste| W["Interface Next.js"]
    A --> D[("PostgreSQL 16")]
    A --> S[("Fichiers bruts")]
    N["Nœuds fédérés"] <-->|HMAC| P
```

- Un seul domaine : l'interface appelle l'API sur sa propre adresse, sans configuration CORS.
- Seul le proxy expose des ports ; la base et l'API ne sont pas joignables depuis l'extérieur.
- Conteneurs non root, redémarrage automatique, contrôles de santé, journaux limités (5 × 10 Mo par service).
- En-têtes de sécurité (`nosniff`, `DENY`, politique de référent), compression zstd/gzip, HTTP/3.
- Volumes persistants : `pgdata`, `storage`, `caddy_data` (certificats), `caddy_config`.

## 10. Dépannage

| Symptôme | Piste |
| --- | --- |
| `git clone a échoué` | Dépôt privé : utilisez un jeton (`--repo https://<JETON>@github.com/…`) ou une clé SSH |
| Le site ne répond pas en HTTPS | `sentinya doctor` : le DNS doit pointer vers le serveur et les ports 80/443 être ouverts ; `sentinya logs proxy` |
| Services non sains | `sentinya logs api` ; la mise à jour a déjà remis la version précédente en service |
| Construction très lente ou interrompue | Moins de 2 Go de mémoire : ajoutez un fichier d'échange (`fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`) |
| Mot de passe administrateur perdu | Il figure dans `/opt/sentinya/.env` (`SENTINYA_BOOTSTRAP_ADMIN_PASSWORD`) |
| Port 80 ou 443 déjà occupé | Arrêtez l'autre serveur web, ou définissez `SENTINYA_HTTP_PORT` / `SENTINYA_HTTPS_PORT` |

## 11. Développement local

```bash
git clone https://github.com/optimiumnexusllc/sentinya.git && cd sentinya

# Tout dans Docker, comme en production : http://localhost
docker compose up -d --build

# Ou sans Docker
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && python -m app.seed && uvicorn app.main:app --reload   # :8000
cd ../frontend && npm install && npm run dev                                                 # :3000
```
