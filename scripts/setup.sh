#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

source_dir="${1:-$HOME/Downloads/AdventureWorks-oltp-install-script}"
docker_context="${DOCKER_CONTEXT:-orbstack}"
python3 scripts/prepare.py "$source_dir"
if [[ ! -f .env ]]; then
  python3 - <<'PY'
from pathlib import Path
import secrets
path = Path('.env')
path.write_text('POSTGRES_PASSWORD=' + secrets.token_hex(16) + '\nPOSTGRES_PORT=5433\n')
path.chmod(0o600)
PY
fi
docker --context "$docker_context" compose up -d --wait
table_count="$(docker --context "$docker_context" compose exec -T postgres psql -X -U postgres -d adventureworks -Atc "SELECT count(*) FROM pg_tables WHERE schemaname IN ('person','humanresources','production','purchasing','sales','dbo')")"
if [[ "$table_count" == "0" ]]; then
  docker --context "$docker_context" compose exec -T -w /import postgres \
    psql -X -U postgres -d adventureworks -v ON_ERROR_STOP=1 --single-transaction -f install.sql > import.log 2>&1 || {
      tail -40 import.log
      exit 1
    }
else
  echo "Existing database detected; checking it against the supplied files."
fi
docker --context "$docker_context" compose exec -T -w /import postgres \
  psql -X -U postgres -d adventureworks -v ON_ERROR_STOP=1 -f verify.sql
echo "AdventureWorks is ready. See .env for the password and port."
