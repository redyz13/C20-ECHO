#!/usr/bin/env bash
# Run from this checkout. `ECHO_EVIDENCE` may point to a fresh external directory.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
case "$(uname -s)" in
  MINGW*|MSYS*)
    # Git Bash otherwise treats /<project> as a Windows filesystem path.
    export MSYS2_ENV_CONV_EXCL="${MSYS2_ENV_CONV_EXCL:+$MSYS2_ENV_CONV_EXCL;}EXPO_PUBLIC_BASE_PATH;EXPO_PUBLIC_API_URL;EXPO_PUBLIC_WS_URL"
    ;;
esac
evidence="${ECHO_EVIDENCE:-$PWD/.echo-evidence}"
mkdir -p "$evidence/checks" "$evidence/junit/"{frontend,frontend-browser,frontend-media,backend-unit,backend-integration}
rm -f -- "$evidence/junit/"{frontend,frontend-browser,frontend-media,backend-unit,backend-integration}/*.xml \
  "$evidence/checks/"{eslint,jest}.json \
  frontend/reports/jest.xml backend/target/{surefire-reports,failsafe-reports}/TEST-*.xml
: > "$evidence/checks.tsv"
run() {
  local name="$1" code=0
  shift
  echo ">>> $name"
  "$@" > "$evidence/checks/$name.log" 2>&1 || code=$?
  cat "$evidence/checks/$name.log"
  printf '%s\t%s\n' "$name" "$code" >> "$evidence/checks.tsv"
}
front() { (cd frontend && npm "$@"); }
expo_check() { front run check:expo && (cd frontend && node --experimental-strip-types scripts/check-pages-loopback.mjs); }
java_check() { (cd backend && bash ./mvnw -B clean verify -Dmaven.test.failure.ignore=true); }
migrations() {
  local base
  base="$(python tools/harness/ci_evidence.py "$evidence" --migration-base "$@")" || return 1
  local scratch
  scratch="$(mktemp -d "$evidence/migrations.XXXXXX")" || return 1
  local previous="$scratch/previous"
  if python infra/prepare_previous_migrations.py --base "$base" --output "$previous"; then
    export ECHO_PREVIOUS_MIGRATIONS="$previous"
  else
    unset ECHO_PREVIOUS_MIGRATIONS
    return 1
  fi
}
run install front ci
run lint front run lint -- --format json --output-file "$evidence/checks/eslint.json"
run format front run format:check
run types front run typecheck -- --pretty false
run expo expo_check
run contract front run check:api
run branding front run check:branding
run jest front run test:ci -- --json --outputFile="$evidence/checks/jest.json"
run web front run build:web
if compgen -G 'frontend/tests/independent/fixtures/*.browser.json' > /dev/null; then
  run browser python tools/harness/browser_check.py "$evidence/junit/frontend-browser/layout.xml"
fi
if compgen -G 'frontend/tests/independent/media/*.media.mjs' > /dev/null; then
  run media python tools/harness/media_check.py "$evidence/junit/frontend-media/media.xml"
fi
run migration-history migrations "$@"
run java java_check
run compose docker compose --env-file infra/compose.check.env config --quiet
run harness python -m unittest discover -s tests/harness
run infra python -m unittest discover -s infra -p 'test_*.py'
copy_xml() {
  local target="$1"
  shift
  for report in "$@"; do
    if [ -f "$report" ]; then cp "$report" "$target/"; fi
  done
  return 0
}
copy_xml "$evidence/junit/frontend" frontend/reports/*.xml
copy_xml "$evidence/junit/backend-unit" backend/target/surefire-reports/TEST-*.xml
copy_xml "$evidence/junit/backend-integration" backend/target/failsafe-reports/TEST-*.xml
python tools/harness/ci_evidence.py "$evidence" "$@"
