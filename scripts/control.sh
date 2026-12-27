#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$HOME/grocery"
state="$HOME/.g6cart"
mkdir -p "$state"
pidfile="$state/server.pid"
running(){
  [[ -f "$pidfile" ]] || return 1
  pid=$(cat "$pidfile")
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null &&
    [[ "$(readlink "/proc/$pid/cwd")" == "$PWD" ]] &&
    grep -aFq 'scripts/devserver.py' "/proc/$pid/cmdline"
}
database(){
  if ! mariadb-admin -u root ping >/dev/null 2>&1; then
    nohup mariadbd-safe </dev/null >>"$state/mariadb.log" 2>&1 &
    for i in {1..25}; do
      if mariadb-admin -u root ping >/dev/null 2>&1; then return; fi
      sleep 1
    done
    echo "Check $state/mariadb.log"; exit 1
  fi
}
case "$1" in
  g6cart)
    if running; then echo "Already running at http://127.0.0.1:5002"; exit; fi
    database
    nohup .venv/bin/python scripts/devserver.py </dev/null >>"$state/server.log" 2>&1 &
    child=$!
    for i in {1..20}; do
      if running && [[ "$pid" == "$child" ]]; then
        echo "G6Cart started at http://127.0.0.1:5002"; exit
      fi
      kill -0 "$child" 2>/dev/null || break
      sleep 1
    done
    echo "Startup unconfirmed. Check $state/server.log"; exit 1;;
  g6cart-stop)
    if running; then
      kill -TERM "$pid"
      echo "Stop requested for G6Cart. MariaDB left running."
    else echo "No managed G6Cart process detected."; fi;;
  g6cart-status)
    if running; then echo "G6Cart running, PID $pid"; else echo "No managed G6Cart process detected."; fi
    mariadb-admin -u root ping;;
  g6cart-backup)
    database
    mkdir -p "$state/backups"
    file=$(mktemp "$state/backups/grocery_dev-$(date +%Y%m%d-%H%M%S)-XXXXXX")
    trap 'rm -f "$file"' EXIT
    mariadb-dump -u root --single-transaction --quick grocery_dev > "$file"
    test -s "$file"
    mv "$file" "$file.sql"
    echo "Private database backup: $file.sql";;
  *) exit 2;;
esac
