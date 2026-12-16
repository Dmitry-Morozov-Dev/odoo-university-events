#!/bin/sh
# Запуск автотестов в отдельной базе univ_events_test (Linux / Git Bash)
set -e
cd "$(dirname "$0")/.."
docker compose exec -T db dropdb -U odoo --if-exists univ_events_test
docker compose run --rm odoo odoo -d univ_events_test \
  -i edu_helpdesk,univ_events --test-enable \
  --test-tags /edu_helpdesk,/univ_events \
  --stop-after-init --no-http --load-language=ru_RU 2>&1 | tee test_run.log
grep "tests.result" test_run.log
