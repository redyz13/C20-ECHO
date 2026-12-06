#!/bin/sh
set -eu
secret=$(cat /run/secrets/lab_turn)
case "$secret" in ''|*[!0-9a-f]*) exit 2 ;; esac
test "${#secret}" -eq 64
config=$(mktemp /tmp/echo349-turn.XXXXXX)
chmod 0600 "$config"
printf '%s\n' 'listening-port=3478' 'realm=echo.test' 'min-port=49200' 'max-port=49239' 'no-tls' 'no-dtls' 'no-tcp-relay' 'no-multicast-peers' 'no-cli' 'use-auth-secret' "static-auth-secret=$secret" 'log-file=stdout' 'simple-log' > "$config"
unset secret
exec turnserver -c "$config"
