#!/bin/sh
set -eu
cd "$(dirname "$0")"
NEXT_TELEMETRY_DISABLED=1 npm run build

node offline-build.mjs
