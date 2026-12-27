#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
exec .venv/bin/python -m flask --app wsgi run --host 127.0.0.1 --port 5002
