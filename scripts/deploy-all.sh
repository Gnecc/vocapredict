#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

flyctl deploy backend --config backend/fly.toml --remote-only
flyctl deploy frontend --config frontend/fly.toml --remote-only
