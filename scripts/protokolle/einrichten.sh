#!/usr/bin/env bash
# Richtet die dauerhaften complyo-Container-Logs auf dem Server ein.
# Wiederholbar. Aufruf im Repo auf dem Server:
#   sudo bash scripts/protokolle/einrichten.sh
# Danach die Container mit der neuen logging-Einstellung neu erzeugen:
#   docker compose up -d --no-deps backend landing dashboard
# Rueckbau: /etc/rsyslog.d/30-complyo.conf und /etc/logrotate.d/complyo
# entfernen, rsyslog neu starten, x-protokoll in docker-compose.yml entfernen.
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"

install -d -o syslog -g adm -m 0750 /var/log/complyo
install -o root -g root -m 0644 "$HIER/30-complyo.conf" /etc/rsyslog.d/30-complyo.conf
install -o root -g root -m 0644 "$HIER/logrotate-complyo" /etc/logrotate.d/complyo

rsyslogd -N1 >/dev/null
systemctl restart rsyslog

for _ in 1 2 3 4 5 6 7 8 9 10; do
  ss -lun | grep -q '127.0.0.1:5514' && break
  sleep 1
done
ss -lun | grep -q '127.0.0.1:5514' || { echo "FEHLER: rsyslog lauscht nicht auf 127.0.0.1:5514"; exit 1; }

if logrotate -d /etc/logrotate.conf 2>&1 | grep -A3 '/var/log/complyo' | grep -i -q 'error'; then
  logrotate -d /etc/logrotate.conf 2>&1 | grep -A3 '/var/log/complyo'
  echo "FEHLER: logrotate beanstandet /etc/logrotate.d/complyo"; exit 1
fi

marke="einrichtungsprobe-$(date +%s)"
logger --rfc5424 -n 127.0.0.1 -P 5514 -d -t complyo-backend "$marke"
for _ in 1 2 3 4 5 6 7 8 9 10; do
  grep -q "$marke" /var/log/complyo/complyo-backend.log 2>/dev/null && break
  sleep 1
done
grep -q "$marke" /var/log/complyo/complyo-backend.log \
  || { echo "FEHLER: Probezeile nicht in /var/log/complyo/complyo-backend.log"; exit 1; }
echo "OK: rsyslog auf 127.0.0.1:5514, Probezeile in /var/log/complyo/complyo-backend.log"
