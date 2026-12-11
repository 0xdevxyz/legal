#!/bin/sh
# Wochenlauf des EUR-Lex-Crawlers (Gesetzestexte nach knowledge/laws/).
#
# Eigenes Skript seit 11.12.2026. Vorher stand der `docker run` direkt in der
# Crontab und lief mit der Kennung des Images (appuser, 995). Seit dem Umzug
# auf den neuen Server (11.11.2026) gehoert knowledge/ `administrator`; der Lauf
# brach am 30.11. und 07.12. mit PermissionError ab, und nichts hat es gemeldet.
# Jetzt: Kennung des Ordnerbesitzers, und der Aufruf ueber cron-lauf.sh, damit
# der Betriebswaechter einen gescheiterten oder ausgebliebenen Lauf meldet.
#
# Crontab (sudo):
#   0 4 * * 1 /home/clawd/saas/legal/scripts/cron-lauf.sh eurlex /home/clawd/saas/legal/scripts/eurlex-lauf.sh >> /var/log/complyo-eurlex.log 2>&1
set -u
BESITZER="$(stat -c %u:%g /home/clawd/saas/legal/knowledge)"

exec docker run --rm \
  --user "$BESITZER" \
  -e HOME=/tmp \
  -e KNOWLEDGE_VAULT_PATH=/data/knowledge \
  -e EURLEX_MAX_AGE_DAYS=30 \
  -v /home/clawd/saas/legal/knowledge:/data/knowledge \
  legal-backend python3 cronjobs/eurlex_crawler.py
