#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ -z "${PREFIX:-}" || ! -d "$PREFIX/var" ]]; then echo "Run in Termux."; exit 1; fi
if [[ -e .env ]]; then echo "Existing .env found. See README for resume steps."; exit 1; fi
if ! mariadb-admin -u root ping >/dev/null 2>&1; then
  echo "Start MariaDB with mariadbd-safe & and retry when ready."
  exit 1
fi
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pytest
secret=$(python -c 'import secrets; print(secrets.token_hex(32))')
password=$(python -c 'import secrets; print(secrets.token_hex(24))')
socket=$(mariadb -u root -Nse 'SELECT @@socket')
[[ "$socket" == /* ]] || { echo "Expected an absolute socket path"; exit 1; }
# Refuse to reuse an existing database or change credentials for an existing user.
mariadb -u root <<SQL
CREATE DATABASE grocery_dev CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'grocery_local'@'localhost' IDENTIFIED BY '$password';
GRANT ALL PRIVILEGES ON \`grocery\_dev\`.* TO 'grocery_local'@'localhost';
SQL
cat > .env <<ENV
APP_ENV=development
SECRET_KEY=$secret
DATABASE_URL=mysql+pymysql://grocery_local:$password@localhost/grocery_dev?charset=utf8mb4&unix_socket=$socket
ENV
python -m flask --app wsgi db upgrade
python -m flask --app wsgi db check
python -m pytest -q
echo "Ready. Run bash start.sh"
