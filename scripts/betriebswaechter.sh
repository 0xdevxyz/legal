#!/bin/sh
# Betriebswächter-Wrapper: sammelt die Host-Signale (docker ps / docker logs),
# die im Container nicht erreichbar sind, und startet den eigentlichen
# Wächter im Backend-Image (DB + SMTP kommen aus der .env).
# Crontab (sudo): 12 * * * * /home/clawd/saas/legal/scripts/betriebswaechter.sh >> /var/log/complyo-waechter.log 2>&1
set -u
cd /home/clawd/saas/legal

CONTAINER_STATUS="$(docker ps --filter name=complyo --format '{{.Names}}: {{.Status}}')"
FEHLER_1H="$(docker logs complyo-backend --since 1h 2>&1 | grep -c 'ERROR' || true)"
FEHLER_BEISPIELE="$(docker logs complyo-backend --since 1h 2>&1 | grep 'ERROR' | head -3)"

# SMTP-Werte aus dem LAUFENDEN Backend-Container übernehmen, nicht aus der
# .env-Datei: das Passwort steht dort wegen $/# in einfachen Quotes, die
# docker-compose entfernt — `docker run --env-file` aber nicht (bekannte
# Falle vom SMTP-Livegang 11.08.). Der Container trägt die korrekten Werte.
SMTP_HOST_C="$(docker exec complyo-backend printenv SMTP_HOST 2>/dev/null || true)"
SMTP_PORT_C="$(docker exec complyo-backend printenv SMTP_PORT 2>/dev/null || true)"
SMTP_USER_C="$(docker exec complyo-backend printenv SMTP_USERNAME 2>/dev/null || true)"
SMTP_PASS_C="$(docker exec complyo-backend printenv SMTP_PASSWORD 2>/dev/null || true)"
# Der Pruef-Token muss denselben Aussteller tragen wie die Token des Backends.
# Der Aussteller ist FRONTEND_URL, und die stand seit dem 10.09.2026 in der .env
# auf app.complyo.de (Kontomails), waehrend der Backend-Container ueber compose
# weiter complyo.de sieht. Der Waechter las nur die .env, praegte Token mit dem
# falschen Aussteller und meldete elf Stunden lang fuenf "kaputte" Kernrouten,
# die alle gesund waren. Deshalb wie bei SMTP: den Wert aus dem Container.
FRONTEND_URL_C="$(docker exec complyo-backend printenv FRONTEND_URL 2>/dev/null || true)"
# Seit 11.12.2026 probt der Waechter einmal taeglich die KI-Modelle. Jeder
# KI-Aufruf haengt am Budget in Redis; ohne REDIS_URL sperrt das Budget
# fail-closed und die Probe saehe nie ein Modell. Wert wie oben aus dem Container.
REDIS_URL_C="$(docker exec complyo-backend printenv REDIS_URL 2>/dev/null || true)"

# Backend read-only gemountet: der Wächter läuft immer mit dem aktuellen
# Code-Stand, unabhängig davon, wann das Image zuletzt gebaut wurde.
exec docker run --rm \
  --network legal_complyo-network \
  --env-file /home/clawd/saas/legal/.env \
  -v /home/clawd/saas/legal/backend:/app:ro \
  -w /app \
  -v /home/clawd/saas/legal/data/waechter:/data/waechter \
  -e SMTP_HOST="$SMTP_HOST_C" \
  -e SMTP_PORT="$SMTP_PORT_C" \
  -e SMTP_USERNAME="$SMTP_USER_C" \
  -e SMTP_PASSWORD="$SMTP_PASS_C" \
  -e FRONTEND_URL="$FRONTEND_URL_C" \
  -e REDIS_URL="$REDIS_URL_C" \
  -e WAECHTER_CONTAINER_STATUS="$CONTAINER_STATUS" \
  -e WAECHTER_FEHLER_1H="$FEHLER_1H" \
  -e WAECHTER_FEHLER_BEISPIELE="$FEHLER_BEISPIELE" \
  legal-backend python3 cronjobs/betriebswaechter.py
