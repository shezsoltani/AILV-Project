#!/usr/bin/env bash
# Test der Migration 002 (body_text TEXT) auf einer WEGWERF-Datenbank.
# Legt eigene Test-Datenbanken an und loescht sie am Ende wieder.
# Verbindung ueber PGHOST, PGPORT, PGUSER, PGPASSWORD.
# NIEMALS gegen eine gemeinsame oder produktive Datenbank ausfuehren.
#
# Beispiel:
#   PGHOST=localhost PGUSER=postgres PGPASSWORD=postgres bash db-migrations/test_002_slides_body_text.sh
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

# Altes Schema = db-init/01_tables.sql ohne die body_text-Spalten
tr -d '\r' < db-init/01_tables.sql | grep -v 'body_text TEXT' > /tmp/mig002_legacy.sql
grep -q "body_text" /tmp/mig002_legacy.sql && fail "Altes Schema enthaelt noch body_text"

echo "== 1. Alte Datenbank mit Testdaten anlegen =="
psql -X -q -d postgres -c "CREATE DATABASE $OLD" -c "CREATE DATABASE $NEW" -c "CREATE DATABASE $CMP"
$P -d "$OLD" -f /tmp/mig002_legacy.sql >/dev/null
$P -d "$OLD" <<'SQL'
INSERT INTO users (username,email,password_hash) VALUES ('u1','u1@test.at','x');
INSERT INTO generation_requests (user_id,request_type,topic,language,slide_count)
SELECT id,'slides','Thema','de',5 FROM users;
INSERT INTO prompts (request_id,stage,prompt_text) SELECT id,'CONTENT','p' FROM generation_requests;
INSERT INTO generated_slides (request_id,prompt_id,stage,position,slide_type,title,bullets)
SELECT gr.id,p.id,'CONTENT',1,'content','Folie','["a","b"]'::jsonb
FROM generation_requests gr JOIN prompts p ON p.request_id=gr.id;
INSERT INTO slide_decks (request_id,user_id,name) SELECT id,user_id,'Deck' FROM generation_requests;
INSERT INTO slides (deck_id,position,slide_type,title,bullets)
SELECT id,1,'content','Folie','["a","b"]'::jsonb FROM slide_decks;
INSERT INTO prompt_templates (stage, language, template)
SELECT s, l, 'alte Vorlage' FROM (VALUES ('SLIDES_CONTENT'),('SLIDES_IMPROVE')) a(s), (VALUES ('de'),('en')) b(l);
SQL

snapshot() {
  $P -d "$1" -c "SELECT 'g', count(*), md5(string_agg(id::text||title||bullets::text, ',' ORDER BY id)) FROM generated_slides UNION ALL SELECT 's', count(*), md5(string_agg(id::text||title||bullets::text, ',' ORDER BY id)) FROM slides ORDER BY 1"
}
BEFORE=$(snapshot "$OLD")

echo "== 2. Migration (UP) =="
$P -d "$OLD" -f db-migrations/002_slides_body_text.up.sql >/dev/null
[ "$BEFORE" = "$(snapshot "$OLD")" ] || fail "Bestandsdaten haben sich geaendert"
ok "Bestandsdaten unveraendert"
[ "$($P -d "$OLD" -c 'SELECT count(*) FROM slides WHERE body_text IS NOT NULL')" = 0 ] || fail "slides.body_text nicht NULL"
[ "$($P -d "$OLD" -c 'SELECT count(*) FROM generated_slides WHERE body_text IS NOT NULL')" = 0 ] || fail "generated_slides.body_text nicht NULL"
ok "body_text bei bestehenden Folien = NULL"

echo "== 3. Idempotenz =="
$P -d "$OLD" -f db-migrations/002_slides_body_text.up.sql >/dev/null
$P -d "$OLD" -f db-migrations/002_slides_body_text.up.sql >/dev/null
ok "wiederholte Laeufe ohne Fehler"

echo "== 3b. Prompt-Vorlagen =="
[ "$($P -d "$OLD" -c "SELECT count(*) FROM prompt_templates WHERE template LIKE '%content_mode%'")" = 4 ] || fail "Vorlagen nicht aktualisiert"
[ "$($P -d "$OLD" -c "SELECT count(*) FROM prompt_templates")" = 4 ] || fail "UPDATE hat Anzahl der Vorlagen veraendert"
ok "SLIDES_CONTENT und SLIDES_IMPROVE (de/en) verwenden die neuen Vorlagen"

echo "== 4. Speichern und Lesen =="
$P -d "$OLD" -c "UPDATE slides SET body_text='Fliesstext'; UPDATE generated_slides SET body_text='Fliesstext'" >/dev/null
[ "$($P -d "$OLD" -c "SELECT body_text FROM slides LIMIT 1")" = "Fliesstext" ] || fail "body_text nicht gespeichert"
ok "body_text gespeichert und gelesen"

echo "== 5. Neuinstallation vs. Migration =="
tr -d '\r' < db-init/01_tables.sql | $P -d "$NEW" -f - >/dev/null
$P -d "$CMP" -f /tmp/mig002_legacy.sql >/dev/null
$P -d "$CMP" -f db-migrations/002_slides_body_text.up.sql >/dev/null
cols() {
  $P -d "$1" -c "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema='public' AND table_name IN ('generated_slides','slides') ORDER BY 1,2"
}
[ "$(cols "$NEW")" = "$(cols "$CMP")" ] || fail "Spaltenstruktur unterschiedlich"
ok "Spaltenstruktur identisch"
tr -d '\r' < db-init/03_slides_templates.sql | $P -d "$NEW" -f - >/dev/null
tpl() {
  $P -d "$1" -c "SELECT stage, language, md5(btrim(replace(template, E'\r', ''), E' \n')) FROM prompt_templates WHERE stage IN ('SLIDES_CONTENT','SLIDES_IMPROVE') ORDER BY 1,2"
}
[ "$(tpl "$NEW")" = "$(tpl "$OLD")" ] || fail "Vorlagen der Migration weichen von db-init ab"
ok "Vorlagen identisch zu db-init/03_slides_templates.sql"

echo "== 6. Ruecknahme (DOWN) =="
$P -d "$OLD" -f db-migrations/002_slides_body_text.down.sql >/dev/null
[ "$($P -d "$OLD" -c "SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND column_name='body_text'")" = 0 ] || fail "body_text nach DOWN noch vorhanden"
[ "$BEFORE" = "$(snapshot "$OLD")" ] || fail "Bestandsdaten nach DOWN veraendert"
$P -d "$OLD" -f db-migrations/002_slides_body_text.down.sql >/dev/null
ok "DOWN entfernt Spalten, idempotent, Daten unveraendert"

echo
echo "ALLE TESTS BESTANDEN"