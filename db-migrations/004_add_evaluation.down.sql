-- ============================================================================
-- Migration 004 (DOWN): Ruecknahme von 004_add_evaluation.up.sql
-- Ticket:   SCRUM-19
--
-- ACHTUNG - DATENVERLUST:
--   Alle Test-Sets, Testfragen, Testlaeufe und Ergebnisse gehen verloren.
--   Fragen, Folien, LVs, Jobs und User bleiben unveraendert erhalten.
--
-- VORHER SICHERUNG ERSTELLEN (nur die Evaluierungs-Tabellen):
--   docker-compose exec -T db pg_dump -U postgres -d aildb \
--       -t evaluation_test_sets -t evaluation_items -t evaluation_runs \
--       -t evaluation_results --data-only --column-inserts \
--       > backup_evaluation_$(date +%Y%m%d_%H%M%S).sql
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/004_add_evaluation.down.sql
-- ============================================================================

BEGIN;

DROP TABLE IF EXISTS evaluation_results;
DROP TABLE IF EXISTS evaluation_runs;
DROP TABLE IF EXISTS evaluation_items;
DROP TABLE IF EXISTS evaluation_test_sets;

COMMIT;
