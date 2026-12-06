#!/bin/sh
set -eu
export XDG_RUNTIME_DIR=$(mktemp -d)
pulseaudio -nF /lab/pulse.pa --daemonize=yes --exit-idle-time=-1 --log-target=stderr
exec "$@"
