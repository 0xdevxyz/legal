#!/bin/sh
# Cron-Lauf mit Marke: fuehrt einen Befehl aus und schreibt danach, IMMER, eine
# Marke nach data/waechter/cron-<name>.json (Exitcode, Start, Ende). Der
# Betriebswaechter (cronjobs/betriebswaechter.py, pruefe_cronlaeufe) liest sie
# stuendlich und meldet ueber Telegram und Mail, wenn ein Lauf scheiterte oder
# zu lange keiner kam. So reicht der bewaehrte Alarmweg (SMTP aus dem Container),
# und ein Cron, der still nicht laeuft, faellt trotzdem auf.
#
# Aufruf: cron-lauf.sh <name> <befehl> [argumente...]
# Crontab (sudo), eingetragen 01.12.2026 (Entscheidung Daniel 30.11.2026, Punkt 22):
#   20 5 * * 1 /home/clawd/saas/legal/scripts/cron-lauf.sh farben docker exec complyo-backend python tools/farben_nachziehen.py --anwenden --nur-automatisch >> /var/log/complyo-farben.log 2>&1
#   30 3 * * 0 /home/clawd/saas/legal/scripts/cron-lauf.sh pruefstand /home/clawd/saas/legal/scripts/pruefstand-lauf.sh >> /var/log/complyo-pruefstand.log 2>&1
set -u
NAME="$1"; shift
DIR="${CRON_MARKEN_DIR:-/home/clawd/saas/legal/data/waechter}"
START="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "== $NAME Start $START"
"$@"
RC=$?
ENDE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '{"name": "%s", "exit": %d, "start": "%s", "ende": "%s"}\n' "$NAME" "$RC" "$START" "$ENDE" \
  > "$DIR/cron-$NAME.json.neu" && mv "$DIR/cron-$NAME.json.neu" "$DIR/cron-$NAME.json"
chmod 664 "$DIR/cron-$NAME.json" 2>/dev/null || true
echo "== $NAME Ende $ENDE exit=$RC"
exit "$RC"
