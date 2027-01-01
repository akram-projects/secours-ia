#!/bin/sh
set -eu

CERT_DIR="/etc/nginx/certs"
CERT_FILE="$CERT_DIR/server.crt"
KEY_FILE="$CERT_DIR/server.key"

if [ ! -f "$CERT_FILE" ] || [ ! -f "$KEY_FILE" ]; then
    mkdir -p "$CERT_DIR"
    SANS="DNS:localhost,IP:127.0.0.1,IP:::1"
    if [ -n "${TLS_SANS:-}" ]; then
        OLD_IFS="$IFS"
        IFS=","
        for entry in $TLS_SANS; do
            entry=$(echo "$entry" | tr -d '[:space:]')
            [ -z "$entry" ] && continue
            case "$entry" in
                *:*|*.*.*.*) SANS="$SANS,IP:$entry" ;;
                *) SANS="$SANS,DNS:$entry" ;;
            esac
        done
        IFS="$OLD_IFS"
    fi
    openssl req -x509 -nodes -newkey rsa:2048 -days 30 \
        -keyout "$KEY_FILE" \
        -out "$CERT_FILE" \
        -subj "/CN=secours-ia.local" \
        -addext "subjectAltName=$SANS" >/dev/null 2>&1
    chmod 600 "$KEY_FILE"
fi

exec nginx -g "daemon off;"
