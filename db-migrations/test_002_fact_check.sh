#!/usr/bin/env bash
# Test der Migration 002 (fact_check JSONB) auf einer WEGWERF-Datenbank.
# Legt eigene Test-Datenbanken an (mig002_test_old, mig002_test_new) und loescht sie am Ende wieder.
# Verbindung ueber die ueblichen Variablen: PGHOST, PGPORT, PGUSER, PGPASSWORD.
# NIEMALS gegen eine gemeinsame oder produktive Datenbank ausfuehren.
#
# Beispiel (lokal, Docker-DB mit Port 5432):
#   PGHOST=localhost PGUSER=postgres PGPASSWORD=postgres bash db-migrations/test_002_fact_check.sh
set -euo pipefail
cd "$(dirname "$0")/.."

OLD=mig002_test_old
NEW=mig002_test_new
CMP=mig002_test_cmp
export PGOPTIONS="-c client_min_messages=warning"
P="psql -v ON_ERROR_STOP=1 -X -q -t -A"
fail() { echo "FEHLER: $*" >&2; exit 1; }
ok()   { echo "  OK  $*"; }

cleanup() {
  psql -X -q -d postgres \
    -c "DROP DATABASE IF EXISTS $OLD" \
    -c "DROP DATABASE IF EXISTS $NEW" \
    -c "DROP DATABASE IF EXISTS $CMP" >/dev/null 2>&1 || true
  rm -f /tmp/mig002_legacy.sql
}
trap cleanup EXIT
cleanup

# --- Altes Schema = db-init/01_tables.sql ohne die fact_check-Spalten --------
tr -d '\r' < db-init/01_tables.sql | grep -v 'fact_check JSONB' > /tmp/mig002_legacy.sql
grep -q "fact_check" /tmp/mig002_legacy.sql && fail "Altes Schema enthaelt noch fact_check"

echo "== 1. Alte Datenbank mit Testdaten anlegen =="
psql -X -q -d postgres -c "CREATE DATABASE $OLD" -c "CREATE DATABASE $NEW"
$P -d "$OLD" -f /tmp/mig002_legacy.sql >/dev/null
$P -d "$OLD" <<'SQL'
INSERT INTO users (username,email,password_hash)
SELECT 'user'||g, 'user'||g||'@test.at', 'x' FROM generate_series(1,2) g;
INSERT INTO generation_requests (user_id,topic,language,count,types)
SELECT u.id, 'Thema '||r, 'de', 2, '["SCQ"]'::jsonb FROM users u, generate_series(1,2) r;
INSERT INTO prompts (request_id,stage,prompt_text)
SELECT id,'IMPROVE','p' FROM generation_requests;
INSERT INTO generated_questions (request_id,prompt_id,stage,type,difficulty,stem,choices,correct_index,rationale)
SELECT gr.id, p.id, 'IMPROVE', 'SCQ', 'easy', 'Entwurf '||gr.topic, '["a","b"]'::jsonb, 0, 'Grund'
FROM generation_requests gr JOIN prompts p ON p.request_id=gr.id;
INSERT INTO questions (request_id,prompt_id,type,difficulty,stem,choices,correct_index,rationale)
SELECT gr.id, p.id, 'SCQ', 'easy', 'Frage '||gr.topic, '["a","b"]'::jsonb, 0, 'Grund'
FROM generation_requests gr JOIN prompts p ON p.request_id=gr.id;
SQL

snapshot_base() {
  $P -d "$1" <<'SQL'
SELECT 'generated_questions', count(*), md5(string_agg(id::text || '|' || coalesce(stem,'') || '|' || coalesce(rationale,''), ',' ORDER BY id)) FROM generated_questions
UNION ALL SELECT 'questions', count(*), md5(string_agg(id::text || '|' || coalesce(stem,'') || '|' || coalesce(rationale,''), ',' ORDER BY id)) FROM questions
ORDER BY 1;
SQL
}
BEFORE=$(snapshot_base "$OLD")
echo "$BEFORE" | sed 's/^/   vorher: /'

echo "== 2. Migration (UP) ausfuehren =="
$P -d "$OLD" -f db-migrations/002_add_fact_check.up.sql >/dev/null
AFTER=$(snapshot_base "$OLD")
echo "$AFTER" | sed 's/^/   nachher: /'
[ "$BEFORE" = "$AFTER" ] || fail "Bestandsdaten haben sich geaendert"
ok "Anzahl und Inhalt aller bisherigen Entwuerfe und Fragen unveraendert"

[ "$($P -d "$OLD" -c 'SELECT count(*) FROM generated_questions WHERE fact_check IS NOT NULL')" = 0 ] || fail "generated_questions.fact_check nicht NULL"
[ "$($P -d "$OLD" -c 'SELECT count(*) FROM questions WHERE fact_check IS NOT NULL')" = 0 ] || fail "questions.fact_check nicht NULL"
ok "Alle bestehenden Datensaetze haben fact_check = NULL"

echo "== 3. Migration ein zweites Mal (Idempotenz) =="
$P -d "$OLD" -f db-migrations/002_add_fact_check.up.sql >/dev/null
ok "zweiter Lauf ohne Fehler"

echo "== 4. JSONB-Speicherung und Lesen pruefen =="
$P -d "$OLD" <<'SQL'
UPDATE generated_questions
SET fact_check = '{"status":"supported","evidence":["Wörtliches Zitat aus den Unterlagen."],"note":"Belegt."}'::jsonb
WHERE id = (SELECT id FROM generated_questions ORDER BY id LIMIT 1);

UPDATE questions
SET fact_check = '{"status":"partially_supported","evidence":["Teilzitat aus dem Skript."],"note":"Teilweise belegt."}'::jsonb
WHERE id = (SELECT id FROM questions ORDER BY id LIMIT 1);
SQL
[ "$($P -d "$OLD" -c "SELECT fact_check->>'status' FROM generated_questions WHERE fact_check IS NOT NULL")" = "supported" ] || fail "generated_questions.fact_check nicht korrekt gespeichert"
[ "$($P -d "$OLD" -c "SELECT fact_check->>'status' FROM questions WHERE fact_check IS NOT NULL")" = "partially_supported" ] || fail "questions.fact_check nicht korrekt gespeichert"
ok "fact_check JSONB erfolgreich gespeichert und gelesen"

echo "== 5. Neue Installation (01_tables.sql) im Vergleich zur Migration =="
tr -d '\r' < db-init/01_tables.sql | $P -d "$NEW" -f - >/dev/null
psql -X -q -d postgres -c "CREATE DATABASE $CMP" >/dev/null
$P -d "$CMP" -f /tmp/mig002_legacy.sql >/dev/null
$P -d "$CMP" -f db-migrations/002_add_fact_check.up.sql >/dev/null
cols() {
  $P -d "$1" -c "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('generated_questions','questions') ORDER BY table_name, column_name;"
}
[ "$(cols "$NEW")" = "$(cols "$CMP")" ] || fail "Spaltenstruktur von Neuinstallation und migrierter DB unterscheidet sich"
ok "Spaltenstruktur von Neuinstallation und migrierter DB ist identisch"

echo "== 6. Ruecknahme (DOWN) pruefen =="
$P -d "$OLD" -f db-migrations/002_add_fact_check.down.sql >/dev/null
[ "$($P -d "$OLD" -c "SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('generated_questions','questions') AND column_name='fact_check'")" = 0 ] || fail "fact_check Spalte nach DOWN noch vorhanden"
[ "$(snapshot_base "$OLD")" = "$BEFORE" ] || fail "Bestandsdaten nach DOWN veraendert"
ok "DOWN: Spalten entfernt, alle Bestandsdaten unveraendert"

echo "== 7. Ruecknahme ein zweites Mal (Idempotenz) =="
$P -d "$OLD" -f db-migrations/002_add_fact_check.down.sql >/dev/null
ok "zweiter DOWN-Lauf ohne Fehler"

echo
echo "ALLE TESTS BESTANDEN"
