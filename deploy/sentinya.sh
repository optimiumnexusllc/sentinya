#!/usr/bin/env bash
# =============================================================================
#  Sentinya : déploiement, mise à jour et mise en service tout-en-un
#  © 2026 OPTIMIUM NEXUS LLC
#
#  Installation complète sur un serveur neuf (Ubuntu, Debian, Fedora, RHEL…) :
#    curl -fsSL https://raw.githubusercontent.com/optimiumnexusllc/sentinya/main/deploy/sentinya.sh \
#      | sudo bash -s -- install --domain app.sentinya.com --email vous@exemple.com
#
#  Ou depuis une copie du dépôt :
#    sudo ./deploy/sentinya.sh install --domain app.sentinya.com --email vous@exemple.com
#
#  Aide : ./deploy/sentinya.sh help
# =============================================================================
set -Eeuo pipefail

VERSION_SCRIPT="2.0.0"
REPO_URL="${SENTINYA_REPO:-https://github.com/optimiumnexusllc/sentinya.git}"
BRANCH="${SENTINYA_BRANCH:-main}"
DEFAULT_DIR="/opt/sentinya"
INSTALL_DIR="${SENTINYA_DIR:-$DEFAULT_DIR}"
BACKUP_KEEP="${SENTINYA_BACKUP_KEEP:-14}"
HEALTH_TIMEOUT="${SENTINYA_HEALTH_TIMEOUT:-300}"

DOMAIN=""; EMAIL=""; LLM_KEY=""; WITH_DEMO=0; ASSUME_YES=0; FORCE=0; AUTO_UPDATE=0; PURGE=0
SKIP_DEPS="${SENTINYA_SKIP_DEPS:-0}"

# ---------------------------------------------------------------- affichage --
if [[ -t 1 ]]; then C0=$'\e[0m'; CB=$'\e[1m'; CG=$'\e[32m'; CY=$'\e[33m'; CR=$'\e[31m'; CC=$'\e[36m'; else C0=""; CB=""; CG=""; CY=""; CR=""; CC=""; fi
step() { printf '\n%s==>%s %s%s%s\n' "$CC" "$C0" "$CB" "$*" "$C0"; }
ok()   { printf '  %s✓%s %s\n' "$CG" "$C0" "$*"; }
warn() { printf '  %s!%s %s\n' "$CY" "$C0" "$*" >&2; }
die()  { printf '\n%s✗ %s%s\n' "$CR" "$*" "$C0" >&2; exit 1; }
trap '[[ $BASH_SUBSHELL -eq 0 ]] && die "Échec à la ligne $LINENO : $BASH_COMMAND"' ERR

usage() {
  cat <<EOF
${CB}Sentinya ${VERSION_SCRIPT}${C0} : déploiement tout-en-un

${CB}Usage${C0} : sentinya <commande> [options]   (ou ./deploy/sentinya.sh)

${CB}Commandes${C0}
  install      Prérequis (Docker, git), git clone, secrets, construction, démarrage, vérification
  update       Sauvegarde, git pull, reconstruction, redémarrage ; retour arrière automatique en cas d'échec
  rollback     Revient à la version déployée précédente
  status       État des services, version, santé de l'API et du site
  logs [svc]   Journaux en continu (svc : api, web, db, proxy)
  start | stop | restart
  backup       Sauvegarde base + fichiers + configuration dans backups/
  restore F    Restaure une sauvegarde (fichier .tar.gz)
  demo         Charge les données de démonstration
  schedule     Sauvegarde quotidienne automatique (cron) ; --auto-update ajoute une mise à jour hebdomadaire
  doctor       Diagnostic : prérequis, ports, DNS, espace disque, configuration
  uninstall    Arrête et supprime les conteneurs (--purge supprime aussi données et dossier)
  help         Cette aide

${CB}Options${C0}
  --domain D        Nom de domaine public (HTTPS automatique). Sans domaine : http://IP-du-serveur
  --email E         E-mail du certificat HTTPS et du compte administrateur
  --dir CHEMIN      Dossier d'installation (défaut : ${DEFAULT_DIR}, ou le dépôt d'où le script est lancé)
  --branch B        Branche git (défaut : ${BRANCH})
  --repo URL        Dépôt git (défaut : ${REPO_URL})
  --anthropic-key K Active le mode IA des agents
  --demo            Charge la démonstration après l'installation
  --force           update : reconstruit même sans nouveau commit, ignore les modifications locales
  --auto-update     schedule : ajoute la mise à jour automatique hebdomadaire
  --purge           uninstall : supprime aussi les volumes et le dossier
  -y, --yes         Ne pose aucune question

${CB}Variables utiles${C0}
  SENTINYA_REPO, SENTINYA_BRANCH, SENTINYA_DIR, SENTINYA_BACKUP_KEEP (${BACKUP_KEEP}),
  SENTINYA_HEALTH_TIMEOUT (${HEALTH_TIMEOUT} s), SENTINYA_SKIP_DEPS=1 (ne pas installer de paquets)
EOF
}

# ------------------------------------------------------------------ outils --
ORIG_ARGS=()
need_root() {
  [[ $EUID -eq 0 ]] && return 0
  if command -v sudo >/dev/null 2>&1 && [[ -f "$0" ]]; then exec sudo -E bash "$0" "${ORIG_ARGS[@]}"; fi
  die "Lancez ce script en root : sudo bash sentinya.sh … (ou « curl … | sudo bash -s -- … »)."
}

trust_repo() {
  # Évite le refus « dubious ownership » de git quand root gère un dossier créé par un autre utilisateur.
  git config --global --get-all safe.directory 2>/dev/null | grep -qxF "$INSTALL_DIR" \
    || git config --global --add safe.directory "$INSTALL_DIR"
}

confirm() {
  [[ $ASSUME_YES -eq 1 ]] && return 0
  [[ -t 0 ]] || return 0
  read -r -p "  $1 [o/N] " r; [[ "$r" =~ ^[oOyY]$ ]]
}

rand_hex() { openssl rand -hex "$1"; }

# Exécute docker compose dans le dossier d'installation.
dc() { (cd "$INSTALL_DIR" && docker compose "$@"); }

current_rev() { git -C "$INSTALL_DIR" rev-parse --short=12 HEAD; }

# Lit ou écrit une clé du .env sans toucher aux autres.
env_get() { grep -E "^$1=" "$INSTALL_DIR/.env" 2>/dev/null | tail -1 | cut -d= -f2- || true; }
env_set() {
  local key=$1 val=$2 f="$INSTALL_DIR/.env"
  touch "$f"
  if grep -qE "^${key}=" "$f"; then
    local tmp; tmp=$(mktemp)
    awk -v k="$key" -v v="$val" 'BEGIN{FS=OFS="="} $1==k{print k"="v; next} {print}' "$f" > "$tmp" && cat "$tmp" > "$f" && rm -f "$tmp"
  else
    printf '%s=%s\n' "$key" "$val" >> "$f"
  fi
}
env_default() { [[ -n "$(env_get "$1")" ]] || env_set "$1" "$2"; }

public_ip() {
  local ip
  ip=$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)
  [[ -n "$ip" ]] || ip=$(hostname -I 2>/dev/null | awk '{print $1}')
  echo "${ip:-localhost}"
}

# ------------------------------------------------------------- prérequis --
install_deps() {
  step "Prérequis système"
  if [[ "$SKIP_DEPS" == "1" ]]; then warn "Installation des paquets ignorée (SENTINYA_SKIP_DEPS=1)"; fi
  local pkgs=() p
  for p in git curl openssl; do command -v "$p" >/dev/null 2>&1 || pkgs+=("$p"); done
  if ((${#pkgs[@]})) && [[ "$SKIP_DEPS" != "1" ]]; then
    if command -v apt-get >/dev/null 2>&1; then
      DEBIAN_FRONTEND=noninteractive apt-get update -qq
      DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${pkgs[@]}" ca-certificates >/dev/null
    elif command -v dnf >/dev/null 2>&1; then dnf install -y -q "${pkgs[@]}" ca-certificates
    elif command -v yum >/dev/null 2>&1; then yum install -y -q "${pkgs[@]}" ca-certificates
    elif command -v apk >/dev/null 2>&1; then apk add --no-cache "${pkgs[@]}" ca-certificates bash
    else die "Installez manuellement : ${pkgs[*]}"; fi
  fi
  for p in git curl openssl; do command -v "$p" >/dev/null 2>&1 || die "$p est requis."; done
  ok "git, curl, openssl"

  if ! command -v docker >/dev/null 2>&1; then
    [[ "$SKIP_DEPS" == "1" ]] && die "Docker est requis."
    step "Installation de Docker (script officiel get.docker.com)"
    curl -fsSL https://get.docker.com | sh
  fi
  if command -v systemctl >/dev/null 2>&1 && ! docker info >/dev/null 2>&1; then
    systemctl enable --now docker >/dev/null 2>&1 || true
  fi
  docker info >/dev/null 2>&1 || die "Le service Docker ne répond pas."
  docker compose version >/dev/null 2>&1 || die "Le plugin « docker compose » est requis (Docker 24 ou plus récent)."
  ok "Docker $(docker version --format '{{.Server.Version}}'), $(docker compose version --short)"

  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow 80/tcp >/dev/null && ufw allow 443/tcp >/dev/null && ufw allow 443/udp >/dev/null
    ok "Pare-feu ufw : ports 80 et 443 ouverts"
  elif command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
    firewall-cmd -q --permanent --add-service=http --add-service=https && firewall-cmd -q --reload
    ok "Pare-feu firewalld : http et https ouverts"
  fi
}

# --------------------------------------------------------------- code source --
fetch_code() {
  step "Code source"
  if [[ -d "$INSTALL_DIR/.git" ]]; then
    ok "Dépôt déjà présent dans $INSTALL_DIR ($(current_rev))"
  else
    if [[ -e "$INSTALL_DIR" && -n "$(ls -A "$INSTALL_DIR" 2>/dev/null)" ]]; then
      die "$INSTALL_DIR existe et n'est pas vide. Choisissez un autre dossier avec --dir."
    fi
    mkdir -p "$(dirname "$INSTALL_DIR")"
    git clone --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR" \
      || die "git clone a échoué. Dépôt privé ? Utilisez --repo https://<jeton>@github.com/optimiumnexusllc/sentinya.git ou une clé SSH."
    ok "git clone $REPO_URL ($BRANCH) → $INSTALL_DIR"
  fi
  trust_repo
  chmod +x "$INSTALL_DIR/deploy/sentinya.sh"
  ln -sf "$INSTALL_DIR/deploy/sentinya.sh" /usr/local/bin/sentinya 2>/dev/null && ok "Commande « sentinya » disponible partout" || true
}

# ------------------------------------------------------------- configuration --
configure() {
  step "Configuration et secrets (.env)"
  local f="$INSTALL_DIR/.env" created=0
  if [[ ! -f "$f" ]]; then
    umask 077; : > "$f"; created=1
    echo "# Configuration Sentinya, générée le $(date -u +%FT%TZ). Ne jamais committer ce fichier." >> "$f"
  fi
  chmod 600 "$f"

  [[ -n "$DOMAIN" ]] && env_set SENTINYA_DOMAIN "$DOMAIN"
  [[ -n "$EMAIL" ]] && env_set SENTINYA_ACME_EMAIL "$EMAIL"
  [[ -n "$LLM_KEY" ]] && env_set SENTINYA_ANTHROPIC_API_KEY "$LLM_KEY"
  DOMAIN=$(env_get SENTINYA_DOMAIN)

  local site url
  if [[ -n "$DOMAIN" ]]; then site="$DOMAIN"; url="https://$DOMAIN"
  else site=":80"; url="http://$(public_ip)"; fi
  env_set SENTINYA_SITE_ADDRESS "$site"
  env_set SENTINYA_PUBLIC_URL "$url"
  # Paiements : jamais de passerelle de démonstration en production sans le vouloir.
  [[ -z "$(env_get SENTINYA_PAYMENTS_SANDBOX)" ]] && env_set SENTINYA_PAYMENTS_SANDBOX false
  if [[ "$(env_get SENTINYA_PAYMENTS_SANDBOX)" == "true" ]]; then
    warn "SENTINYA_PAYMENTS_SANDBOX=true : la passerelle de démonstration crédite sans argent réel. Désactivez-la en production."
  fi

  local admin_email; admin_email=$(env_get SENTINYA_ACME_EMAIL)
  env_default SENTINYA_ACME_EMAIL "${admin_email:-admin@sentinya.io}"
  env_default SENTINYA_SECRET_KEY "$(rand_hex 32)"
  env_default POSTGRES_PASSWORD "$(rand_hex 24)"
  env_default SENTINYA_BOOTSTRAP_ADMIN_EMAIL "$(env_get SENTINYA_ACME_EMAIL)"
  local new_admin_pw=""
  if [[ -z "$(env_get SENTINYA_BOOTSTRAP_ADMIN_PASSWORD)" ]]; then
    new_admin_pw="$(rand_hex 9)Aa1!"; env_set SENTINYA_BOOTSTRAP_ADMIN_PASSWORD "$new_admin_pw"
  fi
  env_default SENTINYA_MESSAGING_WEBHOOK_SECRET "whsec_$(rand_hex 24)"
  env_default SENTINYA_FEDERATION_SECRET "$(rand_hex 32)"
  env_default SENTINYA_NODE_ID "sentinya-$(hostname -s 2>/dev/null | tr -cd 'a-zA-Z0-9-' | tr 'A-Z' 'a-z')"
  env_default SENTINYA_NODE_REGION "any"
  env_default SENTINYA_ENFORCE_RESIDENCY "false"
  env_default SENTINYA_LLM_MODEL "claude-sonnet-5-5"
  env_default SENTINYA_MAX_UPLOAD_MB "512"

  [[ $created -eq 1 ]] && ok ".env créé avec des secrets aléatoires (droits 600)" || ok ".env existant conservé, clés manquantes ajoutées"
  ok "Adresse publique : $url"
  if [[ -n "$new_admin_pw" ]]; then
    ADMIN_NOTICE="Compte administrateur : $(env_get SENTINYA_BOOTSTRAP_ADMIN_EMAIL) / mot de passe : $new_admin_pw (aussi dans $f)"
  fi
}

check_dns() {
  [[ -n "$DOMAIN" ]] || return 0
  local resolved ip
  resolved=$(getent hosts "$DOMAIN" 2>/dev/null | awk '{print $1}' | head -1 || true)
  ip=$(public_ip)
  if [[ -z "$resolved" ]]; then warn "$DOMAIN ne résout pas encore. Créez un enregistrement DNS A vers $ip ; le certificat HTTPS sera obtenu dès qu'il sera actif."
  elif [[ "$resolved" != "$ip" ]]; then warn "$DOMAIN pointe vers $resolved, ce serveur semble être $ip. Vérifiez votre DNS."
  else ok "DNS : $DOMAIN → $ip"; fi
}

# --------------------------------------------------------------- démarrage --
build_and_start() {
  local tag=$1
  step "Construction des images (version $tag)"
  SENTINYA_TAG=$tag dc build --pull || return 1
  ok "Images sentinya-api:$tag et sentinya-web:$tag"
  step "Démarrage"
  SENTINYA_TAG=$tag dc up -d --no-build --remove-orphans || return 1
}

container_health() {
  local id; id=$(dc ps -q "$1" 2>/dev/null | head -1)
  [[ -n "$id" ]] || { echo "absent"; return; }
  docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" 2>/dev/null || echo "absent"
}

wait_healthy() {
  step "Vérification de la santé des services"
  local deadline=$((SECONDS + HEALTH_TIMEOUT)) s svc all
  while :; do
    all=1
    for svc in db api web; do
      s=$(container_health "$svc")
      [[ "$s" == "healthy" ]] || all=0
    done
    [[ "$(container_health proxy)" == "running" ]] || all=0
    [[ $all -eq 1 ]] && break
    if ((SECONDS > deadline)); then
      for svc in db api web proxy; do warn "$svc : $(container_health "$svc")"; done
      return 1
    fi
    sleep 3
  done
  for svc in db api web proxy; do ok "$svc : $(container_health "$svc")"; done
  smoke_test
}

smoke_test() {
  local port body
  port=$(env_get SENTINYA_HTTP_PORT); port=${port:-80}
  if [[ -n "$DOMAIN" ]]; then
    body=$(curl -fsSk --noproxy "*" --max-time 10 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/api/health" 2>/dev/null || true)
    [[ -n "$body" ]] || body=$(curl -fsS --noproxy "*" --max-time 10 -H "Host: $DOMAIN" "http://127.0.0.1:$port/api/health" 2>/dev/null || true)
  else
    body=$(curl -fsS --noproxy "*" --max-time 10 "http://127.0.0.1:$port/api/health" 2>/dev/null || true)
  fi
  if [[ "$body" == *'"status":"ok"'* ]]; then ok "Site et API joignables : $body"
  else warn "API saine mais pas encore joignable via le proxy (certificat HTTPS en cours ?). Vérifiez : sentinya status"; fi
}

record_release() {
  local rev=$1 f="$INSTALL_DIR/.sentinya-releases"
  printf '%s %s\n' "$(date -u +%FT%TZ)" "$rev" >> "$f"
  docker tag "sentinya-api:$rev" sentinya-api:latest
  docker tag "sentinya-web:$rev" sentinya-web:latest
}
previous_release() { awk '{print $2}' "$INSTALL_DIR/.sentinya-releases" 2>/dev/null | tail -2 | head -1; }
deployed_release() { awk '{print $2}' "$INSTALL_DIR/.sentinya-releases" 2>/dev/null | tail -1; }

prune_images() {
  # Garde les 3 dernières versions pour permettre un retour arrière rapide.
  local keep img
  keep=$(awk '{print $2}' "$INSTALL_DIR/.sentinya-releases" 2>/dev/null | tail -3 | tr '\n' '|')
  for img in sentinya-api sentinya-web; do
    docker images "$img" --format '{{.Tag}}' | while read -r t; do
      [[ "$t" == "latest" || "|$keep" == *"|$t|"* ]] || docker rmi "$img:$t" >/dev/null 2>&1 || true
    done
  done
  docker image prune -f >/dev/null 2>&1 || true
}

# ---------------------------------------------------------------- commandes --
cmd_install() {
  need_root
  echo "${CB}Sentinya · installation tout-en-un${C0} (OPTIMIUM NEXUS LLC)"
  install_deps
  fetch_code
  configure
  check_dns
  local rev; rev=$(current_rev)
  build_and_start "$rev"
  wait_healthy || die "Les services ne sont pas sains. Journaux : sentinya logs"
  record_release "$rev"
  if [[ $WITH_DEMO -eq 1 ]]; then cmd_demo; fi
  if [[ ! -f /etc/cron.d/sentinya ]]; then cmd_schedule; fi
  step "Sentinya est en service"
  ok "Adresse : $(env_get SENTINYA_PUBLIC_URL)"
  ok "Documentation de l'API : $(env_get SENTINYA_PUBLIC_URL)/docs"
  [[ -n "${ADMIN_NOTICE:-}" ]] && ok "$ADMIN_NOTICE"
  ok "Mise à jour : sentinya update · État : sentinya status · Sauvegarde : sentinya backup"
}

cmd_update() {
  need_root
  [[ -d "$INSTALL_DIR/.git" ]] || die "Aucune installation dans $INSTALL_DIR. Lancez d'abord : sentinya.sh install"
  echo "${CB}Sentinya · mise à jour${C0}"
  install_deps
  trust_repo
  local before after
  before=$(current_rev)

  step "Récupération du code"
  if [[ -n "$(git -C "$INSTALL_DIR" status --porcelain --untracked-files=no)" ]]; then
    [[ $FORCE -eq 1 ]] || die "Modifications locales dans $INSTALL_DIR. Committez-les ou relancez avec --force (elles seront mises de côté avec git stash)."
    git -C "$INSTALL_DIR" stash push -m "sentinya-update-$(date +%s)" >/dev/null
    warn "Modifications locales mises de côté (git stash list)"
  fi
  git -C "$INSTALL_DIR" fetch --prune origin "$BRANCH"
  after=$(git -C "$INSTALL_DIR" rev-parse --short=12 "origin/$BRANCH")
  if [[ "$before" == "$after" && $FORCE -eq 0 && "$(deployed_release)" == "$before" ]]; then
    ok "Déjà à jour ($before). Utilisez --force pour tout reconstruire."
    return 0
  fi
  ok "$before → $after"
  git -C "$INSTALL_DIR" log --oneline "$before..$after" 2>/dev/null | head -20 | sed 's/^/    /' || true

  cmd_backup
  git -C "$INSTALL_DIR" checkout -q "$BRANCH"
  git -C "$INSTALL_DIR" reset -q --hard "origin/$BRANCH"
  configure
  if build_and_start "$after" && wait_healthy; then
    record_release "$after"
    prune_images
    step "Mise à jour terminée : version $after en service"
  else
    warn "La nouvelle version n'est pas saine : retour automatique à $before"
    git -C "$INSTALL_DIR" reset -q --hard "$before"
    if docker image inspect "sentinya-api:$before" >/dev/null 2>&1; then
      SENTINYA_TAG=$before dc up -d --no-build --remove-orphans
    else
      build_and_start "$before"
    fi
    wait_healthy || die "Le retour arrière n'est pas sain non plus. Restaurez la dernière sauvegarde : sentinya restore <fichier>"
    die "Mise à jour annulée, la version $before est de nouveau en service. Journaux : sentinya logs api"
  fi
}

cmd_rollback() {
  need_root
  local prev; prev=$(previous_release)
  [[ -n "$prev" && "$prev" != "$(deployed_release)" ]] || die "Aucune version précédente enregistrée."
  confirm "Revenir à la version $prev ?" || exit 0
  step "Retour à la version $prev"
  git -C "$INSTALL_DIR" reset -q --hard "$prev"
  if docker image inspect "sentinya-api:$prev" >/dev/null 2>&1; then SENTINYA_TAG=$prev dc up -d --no-build --remove-orphans
  else build_and_start "$prev"; fi
  wait_healthy || die "La version $prev n'est pas saine."
  record_release "$prev"
  ok "Version $prev en service"
}

cmd_backup() {
  step "Sauvegarde"
  local ts dir tmp out
  ts=$(date +%Y%m%d-%H%M%S); dir="$INSTALL_DIR/backups"; mkdir -p "$dir"; chmod 700 "$dir"
  tmp=$(mktemp -d)
  if [[ "$(container_health db)" != "healthy" ]]; then warn "Base arrêtée : sauvegarde ignorée"; rm -rf "$tmp"; return 0; fi
  dc exec -T db pg_dump -U sentinya -d sentinya -Fc > "$tmp/db.dump"
  if [[ -n "$(dc ps -q api)" ]]; then dc exec -T api tar czf - -C /data storage > "$tmp/storage.tar.gz" 2>/dev/null || warn "Fichiers bruts non sauvegardés"; fi
  cp "$INSTALL_DIR/.env" "$tmp/env"
  current_rev > "$tmp/revision"
  out="$dir/sentinya-$ts.tar.gz"
  tar czf "$out" -C "$tmp" .
  chmod 600 "$out"; rm -rf "$tmp"
  ok "$out ($(du -h "$out" | cut -f1))"
  # Rotation
  find "$dir" -maxdepth 1 -name 'sentinya-*.tar.gz' -printf '%T@ %p\n' 2>/dev/null | sort -rn | tail -n +$((BACKUP_KEEP + 1)) | cut -d' ' -f2- | xargs -r rm -f
  ok "Rotation : $BACKUP_KEEP sauvegardes conservées"
}

cmd_restore() {
  need_root
  local file=${1:-}
  [[ -f "$file" ]] || die "Indiquez une sauvegarde : sentinya restore backups/sentinya-AAAAMMJJ-HHMMSS.tar.gz"
  confirm "Remplacer TOUTES les données actuelles par $file ?" || exit 0
  step "Restauration de $file"
  local tmp; tmp=$(mktemp -d); tar xzf "$file" -C "$tmp"
  [[ -f "$tmp/env" ]] && { cp "$tmp/env" "$INSTALL_DIR/.env"; chmod 600 "$INSTALL_DIR/.env"; ok "Configuration restaurée"; }
  dc up -d db
  local _; for _ in $(seq 1 60); do [[ "$(container_health db)" == "healthy" ]] && break; sleep 2; done
  dc stop api web >/dev/null 2>&1 || true
  dc exec -T db pg_restore -U sentinya -d sentinya --clean --if-exists --no-owner < "$tmp/db.dump"
  ok "Base restaurée"
  if [[ -f "$tmp/storage.tar.gz" ]]; then
    dc up -d api
    dc exec -T api sh -c 'rm -rf /data/storage/* && tar xzf - -C /data' < "$tmp/storage.tar.gz"
    ok "Fichiers bruts restaurés"
  fi
  rm -rf "$tmp"
  SENTINYA_TAG=$(deployed_release) dc up -d --no-build
  wait_healthy || die "Services non sains après restauration."
}

cmd_demo() {
  step "Données de démonstration"
  dc exec -T api python -m app.seed
  warn "Les comptes de démonstration utilisent le mot de passe Demo2026! : à ne pas laisser sur un serveur public."
}

cmd_status() {
  [[ -d "$INSTALL_DIR" ]] || die "Aucune installation dans $INSTALL_DIR."
  DOMAIN=$(env_get SENTINYA_DOMAIN)
  echo "${CB}Sentinya${C0} · dossier $INSTALL_DIR"
  echo "  Version en service : $(deployed_release) · code : $(current_rev) · branche : $(git -C "$INSTALL_DIR" rev-parse --abbrev-ref HEAD)"
  echo "  Adresse : $(env_get SENTINYA_PUBLIC_URL)"
  dc ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
  smoke_test
  local last; last=$(ls -1t "$INSTALL_DIR"/backups/sentinya-*.tar.gz 2>/dev/null | head -1 || true)
  echo "  Dernière sauvegarde : ${last:-aucune}"
}

cmd_schedule() {
  need_root
  step "Tâches automatiques"
  local script="$INSTALL_DIR/deploy/sentinya.sh" log="/var/log/sentinya.log"
  {
    echo "# Sentinya : tâches automatiques (générées par sentinya.sh schedule)"
    echo "SHELL=/bin/bash"
    echo "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    echo "17 3 * * * root SENTINYA_DIR=$INSTALL_DIR $script backup -y >> $log 2>&1"
    if [[ $AUTO_UPDATE -eq 1 ]]; then echo "43 4 * * 0 root SENTINYA_DIR=$INSTALL_DIR $script update -y >> $log 2>&1"; fi
  } > /etc/cron.d/sentinya
  chmod 644 /etc/cron.d/sentinya
  ok "Sauvegarde quotidienne à 03:17 (journal : $log)"
  if [[ $AUTO_UPDATE -eq 1 ]]; then ok "Mise à jour automatique le dimanche à 04:43, avec retour arrière en cas d'échec"; fi
  command -v cron >/dev/null 2>&1 || command -v crond >/dev/null 2>&1 || warn "cron n'est pas installé : installez le paquet cron (ou cronie) pour activer ces tâches."
}

cmd_doctor() {
  echo "${CB}Sentinya · diagnostic${C0}"
  local p
  for p in git curl openssl docker; do command -v "$p" >/dev/null 2>&1 && ok "$p" || warn "$p manquant"; done
  docker compose version >/dev/null 2>&1 && ok "docker compose $(docker compose version --short)" || warn "docker compose manquant"
  docker info >/dev/null 2>&1 && ok "service Docker actif" || warn "service Docker inactif"
  if [[ -f "$INSTALL_DIR/.env" ]]; then
    ok "configuration $INSTALL_DIR/.env ($(stat -c %a "$INSTALL_DIR/.env" 2>/dev/null))"
    DOMAIN=$(env_get SENTINYA_DOMAIN); check_dns
    for p in SENTINYA_SECRET_KEY POSTGRES_PASSWORD SENTINYA_BOOTSTRAP_ADMIN_PASSWORD; do
      [[ -n "$(env_get "$p")" ]] && ok "$p défini" || warn "$p vide"
    done
  else warn "pas de configuration dans $INSTALL_DIR"; fi
  for p in 80 443; do
    if command -v ss >/dev/null 2>&1 && ss -ltn "( sport = :$p )" 2>/dev/null | grep -q LISTEN; then
      ss -ltnp "( sport = :$p )" 2>/dev/null | grep -q -E 'docker|caddy' && ok "port $p : Sentinya" || warn "port $p déjà utilisé par un autre programme"
    else ok "port $p libre"; fi
  done
  local free; free=$(df -Pk "${INSTALL_DIR%/*}" 2>/dev/null | awk 'NR==2{print int($4/1048576)}')
  [[ -n "$free" ]] && { ((free >= 5)) && ok "espace disque libre : ${free} Go" || warn "espace disque faible : ${free} Go (5 Go conseillés)"; }
  local mem; mem=$(awk '/MemTotal/{print int($2/1048576)}' /proc/meminfo 2>/dev/null || echo "")
  [[ -n "$mem" ]] && { ((mem >= 2)) && ok "mémoire : ${mem} Go" || warn "mémoire : ${mem} Go (2 Go conseillés pour construire l'interface)"; }
  return 0
}

cmd_uninstall() {
  need_root
  confirm "Arrêter et supprimer Sentinya ?$([[ $PURGE -eq 1 ]] && echo ' Les DONNÉES seront supprimées.')" || exit 0
  step "Désinstallation"
  if [[ $PURGE -eq 1 ]]; then
    dc down -v --remove-orphans || true
    docker images --format '{{.Repository}}:{{.Tag}}' | grep -E '^sentinya-(api|web):' | xargs -r docker rmi >/dev/null 2>&1 || true
    rm -f /etc/cron.d/sentinya /usr/local/bin/sentinya
    rm -rf "$INSTALL_DIR"
    ok "Conteneurs, volumes, images et dossier supprimés"
  else
    dc down --remove-orphans || true
    rm -f /etc/cron.d/sentinya
    ok "Conteneurs arrêtés ; données et sauvegardes conservées dans $INSTALL_DIR"
  fi
}

# --------------------------------------------------------------- arguments --
main() {
  ORIG_ARGS=("$@")
  local cmd=${1:-help}; shift || true
  local rest=()
  while (($#)); do
    case "$1" in
      --domain) DOMAIN=${2:?}; shift 2 ;;
      --email) EMAIL=${2:?}; shift 2 ;;
      --dir) INSTALL_DIR=${2:?}; shift 2 ;;
      --branch) BRANCH=${2:?}; shift 2 ;;
      --repo) REPO_URL=${2:?}; shift 2 ;;
      --anthropic-key) LLM_KEY=${2:?}; shift 2 ;;
      --demo) WITH_DEMO=1; shift ;;
      --force) FORCE=1; shift ;;
      --auto-update) AUTO_UPDATE=1; shift ;;
      --purge) PURGE=1; shift ;;
      -y|--yes) ASSUME_YES=1; shift ;;
      -h|--help) usage; exit 0 ;;
      *) rest+=("$1"); shift ;;
    esac
  done
  # Exécuté depuis un dépôt cloné : on travaille dans ce dépôt.
  local here; here=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." 2>/dev/null && pwd || true)
  if [[ -z "${SENTINYA_DIR:-}" && "$INSTALL_DIR" == "$DEFAULT_DIR" && -n "$here" && -f "$here/docker-compose.yml" && -d "$here/.git" ]]; then
    INSTALL_DIR="$here"
  fi
  INSTALL_DIR=$(realpath -m "$INSTALL_DIR")
  export SENTINYA_DIR="$INSTALL_DIR"

  case "$cmd" in
    install) cmd_install ;;
    update|upgrade) cmd_update ;;
    rollback) cmd_rollback ;;
    status) cmd_status ;;
    logs) dc logs -f --tail=200 "${rest[@]}" ;;
    start) SENTINYA_TAG=$(deployed_release) dc up -d --no-build; wait_healthy ;;
    stop) dc stop; ok "Arrêté" ;;
    restart) dc restart "${rest[@]}"; wait_healthy ;;
    backup) cmd_backup ;;
    restore) cmd_restore "${rest[0]:-}" ;;
    demo) cmd_demo ;;
    schedule) cmd_schedule ;;
    doctor) cmd_doctor ;;
    uninstall) cmd_uninstall ;;
    version) echo "sentinya.sh $VERSION_SCRIPT" ;;
    help) usage ;;
    *) usage; die "Commande inconnue : $cmd" ;;
  esac
}

main "$@"
