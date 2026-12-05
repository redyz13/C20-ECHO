#!/bin/sh
set -eu

secret=$(cat /run/secrets/turn_secret)
case "$secret" in
  ''|*[!0-9a-f]*) printf '%s\n' 'TURN secret must contain lowercase hexadecimal characters' >&2; exit 1 ;;
esac
if [ "${#secret}" -ne 64 ]; then
  printf '%s\n' 'TURN secret must contain 256 bits' >&2
  exit 1
fi

external_ip=${ECHO_TURN_EXTERNAL_IP:-127.0.0.1}
case "$external_ip" in
  *[!0-9a-fA-F.:]*) printf '%s\n' 'TURN external address must be an IP literal' >&2; exit 1 ;;
esac

umask 077
config=$(mktemp /tmp/echo-turn.XXXXXX)
cat > "$config" <<EOF
listening-port=3478
min-port=49160
max-port=49179
realm=echo.local
server-name=echo.local
external-ip=$external_ip
use-auth-secret
static-auth-secret=$secret
no-tls
no-multicast-peers
log-file=stdout
simple-log
pidfile=/tmp/echo-turn.pid
EOF
unset secret
exec turnserver -c "$config"
