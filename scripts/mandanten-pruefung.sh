#!/bin/sh
# Mandantentrennung im Verhalten pruefen (tests/test_mandantentrennung_live.py).
#
# Baut eine Wegwerf-Testinstanz NEBEN der Produktion und raeumt sie danach ab:
#   - Docker-Netz "mandanten-pruef" mit --internal (kein Weg ins Internet, keine Mails,
#     keine Fremdabrufe, kein Zugriff auf das Produktionsnetz),
#   - Postgres mit dem SCHEMA der Produktion (pg_dump --schema-only), ohne Kundendaten;
#     dazu nur reine Katalogtabellen ohne Kontobezug (Dienstekatalog, Module, Tarife,
#     Pruefregeln),
#   - eigener Redis,
#   - pytest im Backend-Image (legal-backend:latest) mit dem Repo gemountet.
# Der Test legt zwei Konten an und ruft jede Route der gestarteten App als Konto B und
# anonym mit den Kennungen von Konto A auf.
#
# Aufruf auf dem Server (sudo): scripts/mandanten-pruefung.sh [REPO-PFAD]
# Ergebnis: /home/administrator/mandanten-pruef/mandanten.json und Exitcode von pytest.
set -u
REPO="${1:-/home/clawd/saas/legal}"
ARBEIT="${MANDANTEN_ARBEIT:-/home/administrator/mandanten-pruef}"
NETZ=mandanten-pruef
mkdir -p "$ARBEIT" && chmod 777 "$ARBEIT"  # Bericht schreibt der Container als appuser

aufraeumen() {
  docker rm -f mandanten-db mandanten-redis >/dev/null 2>&1 || true
  docker network rm "$NETZ" >/dev/null 2>&1 || true
}
aufraeumen
trap aufraeumen EXIT

docker network create --internal "$NETZ" >/dev/null
docker run -d --name mandanten-db --network "$NETZ" -e POSTGRES_PASSWORD=nurtest -e POSTGRES_DB=pruef \
  --memory 1g postgres:15-alpine >/dev/null
docker run -d --name mandanten-redis --network "$NETZ" --memory 256m redis:7-alpine >/dev/null
# Das Image startet beim ersten Mal zweimal (Init, dann echter Start): erst drei
# erfolgreiche Abfragen in Folge zaehlen.
ok=0
for i in $(seq 1 90); do
  if docker exec mandanten-db psql -U postgres -d pruef -Atc 'select 1' >/dev/null 2>&1; then ok=$((ok+1)); else ok=0; fi
  [ "$ok" -ge 3 ] && break
  sleep 1
done

docker exec complyo-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --schema-only --no-owner --no-privileges' \
  | docker exec -i mandanten-db psql -q -U postgres -d pruef >/dev/null 2>&1
docker exec complyo-postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only --no-owner \
  -t cookie_services -t modules -t subscription_plans -t compliance_checks -t compliance_risk_matrix -t alembic_version' \
  | docker exec -i mandanten-db psql -q -U postgres -d pruef >/dev/null 2>&1
TAB=$(docker exec mandanten-db psql -U postgres -d pruef -Atc "select count(*) from information_schema.tables where table_schema='public'")
[ "${TAB:-0}" -gt 50 ] || { echo "Schema nicht geladen ($TAB Tabellen), Abbruch"; exit 2; }
echo "Testinstanz: $(docker exec mandanten-db psql -U postgres -d pruef -Atc "select count(*) from information_schema.tables where table_schema='public'") Tabellen, $(docker exec mandanten-db psql -U postgres -d pruef -Atc 'select count(*) from users') Nutzer"

docker run --rm --network "$NETZ" \
  -v "$REPO:/repo" -v "$REPO/knowledge:/data/knowledge:ro" -v "$ARBEIT:/bericht" -w /repo/backend \
  -e DATABASE_URL=postgresql://postgres:nurtest@mandanten-db:5432/pruef \
  -e REDIS_URL=redis://mandanten-redis:6379/0 -e REDIS_HOST=mandanten-redis \
  -e JWT_SECRET="nur-test-$(date +%s)" -e ENVIRONMENT=test \
  -e COMPLYO_PRUEFSTUFE=0 -e COMPLYO_OHNE_BROWSER=1 -e MANDANTEN_PRUEF=1 \
  -e MANDANTEN_BERICHT=/bericht/mandanten.json \
  -e STRIPE_SECRET_KEY=sk_test_nur_fuer_tests -e STRIPE_WEBHOOK_SECRET=whsec_test \
  -e STRIPE_WEBHOOK_SECRET_ADDONS=whsec_test -e KNOWLEDGE_VAULT_PATH=/data/knowledge \
  legal-backend python -m pytest -p no:cacheprovider -q -s -W ignore tests/test_mandantentrennung_live.py
RC=$?
echo "pytest exit=$RC, Bericht $ARBEIT/mandanten.json"
exit $RC
