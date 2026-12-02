#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

(cd backend && flyctl deploy --config fly.toml --remote-only)
(cd frontend && flyctl deploy --config fly.toml --remote-only)
