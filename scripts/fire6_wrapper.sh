#!/bin/sh
set -eu

FIRE6_PREFIX=${FIRE6_PREFIX:-"$HOME/.local/opt/fire-6.5.2"}
exec "$FIRE6_PREFIX/bin/FIRE6" "$@"
