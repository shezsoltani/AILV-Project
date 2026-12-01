"""Stufe FACT_CHECK: prüft die fertigen Fragen gegen die Unterlagen (SCRUM-15, Epic SCRUM-62).

Ablauf und Regeln stehen in docs/InnoLab1/fact-checking.md.
"""
import json
import logging
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from ...core.exceptions import FactCheckValidationError, LLMJSONError
from ..json_utils import safe_parse_json
from ..llm_provider import LLMProvider
from ..validators.fact_check_validator import validate_fact_check
from .stage_runner import StageRunner, run_stage

logger = logging.getLogger(__name__)

NOT_CHECKED_NOTE = "Quellenprüfung konnte nicht erfolgreich durchgeführt werden."
# Für einzelne Fragen, wenn andere Fragen desselben Batches belegt werden konnten.
NOT_CONFIRMED_NOTE = "Für diese Frage konnte kein wörtlicher Beleg aus den Unterlagen bestätigt werden."

# Diese Felder bekommt das Modell zu sehen. Alles andere (z. B. fact_check) bleibt weg.
_QUESTION_FIELDS = (
    "type", "difficulty", "stem", "choices",
    "correct_index", "correct_indices", "answer", "rationale",
)


def has_fact_check_context(context_text: Optional[str], upload_context: Optional[str]) -> bool:
    """True, wenn Unterlagen mitgegeben wurden (nur Leerzeichen zählen nicht)."""
    return any(isinstance(c, str) and c.strip() for c in (context_text, upload_context))


def not_checked_result(note: str = NOT_CHECKED_NOTE) -> dict:
    return {"status": "not_checked", "evidence": [], "note": note}


class FactCheckFailedError(Exception):
    """Alle Versuche waren als Ganzes ungültig.

    partial_results enthält pro Frage (gleiche Reihenfolge) das zuletzt gültige
    Einzelergebnis oder None, wenn es für diese Frage keines gab.
    """

    def __init__(self, cause: Exception, partial_results: list[Optional[dict]]):
        super().__init__(str(cause))
        self.cause = cause
        self.partial_results = partial_results


def _clean(item: dict) -> dict:
    return {"status": item["status"], "evidence": list(item["evidence"]), "note": item["note"]}


def _valid_single_results(results, questions_for_check, sources) -> dict[str, dict]:
    """Einzelergebnisse, die für sich allein gültig sind (Zitat wörtlich, Status passt)."""
    valid: dict[str, dict] = {}
    if not isinstance(results, list):
        return valid
    known_ids = {q["id"] for q in questions_for_check}
    for item in results:
        if not isinstance(item, dict):
            continue
        qid = item.get("id")
        if qid not in known_ids or qid in valid:
            continue
        try:
            validate_fact_check([item], [{"id": qid}], sources)
        except FactCheckValidationError:
            continue
        valid[qid] = _clean(item)
    return valid


def _check_ids(questions: list[dict]) -> list[str]:
    """Ids, unter denen das Modell die Fragen sieht.

    Normalerweise die id der Frage (UUID aus SKELETON). Fehlt eine id oder kommt
    sie doppelt vor, werden stattdessen die Nummern 1, 2, 3, ... verwendet,
    damit jedes Ergebnis eindeutig einer Frage zugeordnet werden kann.
    """
    ids = [str(q.get("id")) if q.get("id") not in (None, "") else None for q in questions]
    if None in ids or len(set(ids)) != len(ids):
        return [str(i) for i in range(1, len(questions) + 1)]
    return ids


async def generate_valid_fact_check(
    db: Session,
    request_id: UUID,
    language: str,
    questions: list[dict],
    context_text: Optional[str] = None,
    upload_context: Optional[str] = None,
    max_attempts: int = 3,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
) -> list[dict]:
    """Führt FACT_CHECK aus und gibt pro Frage ein fact_check-Objekt zurück (gleiche Reihenfolge).

    Sind alle Versuche als Ganzes ungültig, wird FactCheckFailedError geworfen.
    Er enthält die Einzelergebnisse, die für sich gültig waren (aus dem letzten
    Versuch, in dem die Frage gültig war). Das Abfangen übernimmt apply_fact_check.
    """
    runner = run_stage if stage_runner is None else stage_runner
    ids = _check_ids(questions)
    questions_for_check = [
        {"id": qid, **{k: q[k] for k in _QUESTION_FIELDS if k in q}}
        for qid, q in zip(ids, questions)
    ]
    context = {
        "questions_raw": json.dumps(questions_for_check, ensure_ascii=False, indent=2),
        "context_text": context_text,
        "upload_context": upload_context,
    }
    sources = [c for c in (context_text, upload_context) if c]

    last_error: Exception | None = None
    salvaged: dict[str, dict] = {}

    for attempt in range(1, max_attempts + 1):
        llm_response = await runner(
            db=db,
            request_id=request_id,
            stage="FACT_CHECK",
            language=language,
            context=context,
            llm_provider=llm_provider,
        )

        results = None
        try:
            results = safe_parse_json(llm_response)
            # Manche Modelle schreiben Zahlen-ids ohne Anführungszeichen.
            if isinstance(results, list):
                for item in results:
                    if isinstance(item, dict) and isinstance(item.get("id"), int):
                        item["id"] = str(item["id"])
            validate_fact_check(results, questions_for_check, sources)
            by_id = {item["id"]: item for item in results}
            return [_clean(by_id[qid]) for qid in ids]

        except (LLMJSONError, FactCheckValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt
            salvaged.update(_valid_single_results(results, questions_for_check, sources))
            logger.info(
                "FACT_CHECK Versuch %s von %s ungültig (request %s): %s",
                attempt, max_attempts, request_id, e,
            )

    raise FactCheckFailedError(last_error, [salvaged.get(qid) for qid in ids])


async def apply_fact_check(
    db: Session,
    request_id: UUID,
    language: str,
    questions: list[dict],
    context_text: Optional[str] = None,
    upload_context: Optional[str] = None,
    max_attempts: int = 3,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
) -> list[dict]:
    """Hängt an jede Frage ein fact_check-Objekt und gibt neue Frage-Dicts zurück.

    Scheitert die Prüfung, bricht der Auftrag nicht ab, und der Fehler wird ins Log geschrieben:
    - Alle Versuche ungültig: Fragen mit einem für sich gültigen Ergebnis behalten es,
      die übrigen bekommen not_checked (nicht not_supported: ein falsches Zitat heißt nur,
      dass der Beleg nicht bestätigt werden konnte, nicht dass er fehlt).
    - Anbieter nicht erreichbar, Vorlage fehlt, ...: alle Fragen bekommen not_checked.
    """
    try:
        results = await generate_valid_fact_check(
            db=db,
            request_id=request_id,
            language=language,
            questions=questions,
            context_text=context_text,
            upload_context=upload_context,
            max_attempts=max_attempts,
            stage_runner=stage_runner,
            llm_provider=llm_provider,
        )
    except FactCheckFailedError as e:
        partial = e.partial_results
        kept = sum(r is not None for r in partial)
        logger.warning(
            "FACT_CHECK nach allen Versuchen ungültig (request %s): %s von %s Fragen mit gültigem "
            "Einzelergebnis, Rest 'not_checked'. Letzter Fehler: %s",
            request_id, kept, len(partial), e.cause,
        )
        note = NOT_CONFIRMED_NOTE if kept else NOT_CHECKED_NOTE
        results = [r if r is not None else not_checked_result(note) for r in partial]
    except Exception as e:  # bewusst breit: das Fact-Checking darf den Auftrag nie abbrechen
        logger.warning(
            "FACT_CHECK fehlgeschlagen (request %s), Fragen bekommen 'not_checked': %s: %s",
            request_id, type(e).__name__, e,
        )
        results = [not_checked_result() for _ in questions]

    return [{**q, "fact_check": fc} for q, fc in zip(questions, results)]
