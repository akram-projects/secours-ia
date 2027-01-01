#!/bin/sh
set -eu
umask 077

# Use the host pair read-only. Never replace a missing half or persist a fallback key.
mkdir -p /tmp/tls
certs=/etc/nginx/certs
if [ -f "$certs/server.crt" ] || [ -f "$certs/server.key" ]; then
    if [ ! -r "$certs/server.crt" ] || [ ! -r "$certs/server.key" ]; then
        echo 'Both server.crt and server.key must be readable.' >&2
        exit 1
    fi
    ln -sf "$certs/server.crt" /tmp/tls/server.crt
    ln -sf "$certs/server.key" /tmp/tls/server.key
else
    sans="DNS:localhost,IP:127.0.0.1,IP:::1"
    case "${TLS_SANS:-}" in *[!a-zA-Z0-9.,:-]*) echo 'Invalid TLS_SANS' >&2; exit 1;; esac
    IFS=,
    for host in ${TLS_SANS:-}; do
        case "$host" in
            '') continue ;;
            *:*|[0-9]*.[0-9]*.[0-9]*.[0-9]*) sans="$sans,IP:$host" ;;
            *) sans="$sans,DNS:$host" ;;
        esac
    done
    unset IFS
    echo 'Using a temporary self-signed certificate for local testing.' >&2
    openssl req -x509 -nodes -newkey rsa:2048 -days 30 \
        -keyout /tmp/tls/server.key -out /tmp/tls/server.crt \
        -subj "/CN=localhost" -addext "subjectAltName=$sans" >/dev/null 2>&1
fi

# Substitute only the external HTTPS port, leaving Nginx variables intact.
port=${HTTPS_PORT:-443}
case "$port" in *[!0-9]*) exit 1;; esac
[ "$port" -ge 1 ] && [ "$port" -le 65535 ] || exit 1
suffix=":$port"
if [ "$port" = 443 ]; then suffix=""; fi
sed 's/${HTTPS_SUFFIX}/'"$suffix"'/g' /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf
exec nginx -g "daemon off;"
