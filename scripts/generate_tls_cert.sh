#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERT_DIR="$ROOT_DIR/nginx/certs"
mkdir -p "$CERT_DIR"

HOSTS=("localhost" "127.0.0.1" "::1")
for arg in "$@"; do
  if [[ ! "$arg" =~ ^[a-zA-Z0-9:][a-zA-Z0-9.:-]*$ ]]; then
    echo "Nom ou adresse invalide." >&2
    exit 1
  fi
  HOSTS+=("$arg")
done

if command -v mkcert >/dev/null 2>&1; then
  mkcert -cert-file "$CERT_DIR/server.crt" -key-file "$CERT_DIR/server.key" "${HOSTS[@]}"
  chmod 600 "$CERT_DIR/server.key"
  echo "Certificat mkcert généré dans $CERT_DIR (CA locale : $(mkcert -CAROOT)/rootCA.pem)."
  exit 0
fi

SANS=""
for h in "${HOSTS[@]}"; do
  if [[ "$h" == *:* || "$h" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    entry="IP:$h"
  else
    entry="DNS:$h"
  fi
  SANS="${SANS:+$SANS,}$entry"
done

openssl req -x509 -nodes -newkey rsa:2048 -days 30 \
  -keyout "$CERT_DIR/server.key" \
  -out "$CERT_DIR/server.crt" \
  -subj "/CN=secours-ia.local" \
  -addext "subjectAltName=$SANS"
chmod 600 "$CERT_DIR/server.key"
echo "Certificat auto-signé généré dans $CERT_DIR pour : ${HOSTS[*]}"
