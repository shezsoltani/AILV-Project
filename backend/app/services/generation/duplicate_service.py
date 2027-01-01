import logging
import math
import random
from collections.abc import Callable
from functools import partial
from typing import TypeVar
from uuid import UUID

from sqlalchemy.orm import Session

from ...config import settings
from ...core.exceptions import AppError, ContentValidationError, LLMJSONError
from ...models.generate_models import GenerateRequest
from ..json_utils import parse_json_array, to_json_lines
from ..llm_provider import LLMProvider
from ..validators.duplicate_validator import validate_replacement
from .choice_shuffler import shuffle_choices
from .fact_check_service import apply_fact_check, has_fact_check_context
from .stage_runner import StageRunner, run_stage

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
MAX_REPLACEMENT_ROUNDS = 2
STAGE_LABEL = "Doppelte Fragen werden ersetzt"
_CONTENT_FIELDS = ("stem", "choices", "correct_index", "correct_indices", "answer", "rationale")

Parsed = TypeVar("Parsed")


def _correct_answer(question: dict) -> str | list[str]:
    if question["type"] == "SHORT_ANSWER":
        return question["answer"]
    if question["type"] == "MCQ":
        return [question["choices"][index] for index in question["correct_indices"]]
    return question["choices"][question["correct_index"]]


def _normalize(knowledge: str) -> str:
    return " ".join(knowledge.split()).casefold()


def _parse_notes(llm_response: str) -> dict[int, dict]:
    notes = {
        item["number"]: item
        for item in parse_json_array(llm_response)
        if isinstance(item, dict)
        and type(item.get("number")) is int
        and isinstance(item.get("knowledge"), str)
        and item["knowledge"].strip()
    }
    if not notes:
        raise ContentValidationError("Response contains no item with 'number' and 'knowledge'")
    return notes


def _split_by_knowledge(questions: list[dict], notes: dict[int, dict]) -> tuple[list[dict], list[str]]:
    """Trennt die doppelten Fragen ab und nennt das Wissen, das die Sammlung schon abfragt."""
    covered: dict[str, str] = {}
    duplicates = []
    for number, question in enumerate(questions, start=1):
        # Ohne Notiz ist nicht bekannt, ob die Frage doppelt ist: Sie bleibt.
        if number not in notes:
            continue
        knowledge, duplicate_of = notes[number]["knowledge"], notes[number].get("duplicate_of")
        # So bleibt von mehreren gleichen Fragen immer die erste erhalten.
        refers_to_earlier = type(duplicate_of) is int and 1 <= duplicate_of < number
        if refers_to_earlier or _normalize(knowledge) in covered:
            duplicates.append(question)
        else:
            covered[_normalize(knowledge)] = knowledge
    return duplicates, list(covered.values())


def _parse_replacements(
    llm_response: str, originals: list[dict], covered: list[str], request_id: UUID
) -> tuple[dict[str, dict], list[str]]:
    known = {_normalize(knowledge) for knowledge in covered}
    replacements = {}
    new_knowledge = []
    items = parse_json_array(llm_response)
    for item in items:
        try:
            validate_replacement(item, originals)
            key = _normalize(item["knowledge"])
            if key in known:
                raise ContentValidationError(f"Replacement tests covered knowledge '{item['knowledge']}'")
        except ContentValidationError as e:
            # Eine unbrauchbare Ersatzfrage soll die brauchbaren nicht verwerfen.
            logger.info("REPLACE_DUPLICATES: replacement skipped (request %s): %s", request_id, e)
            continue
        known.add(key)
        new_knowledge.append(item["knowledge"])
        original = originals[item["number"] - 1]
        replacements[original["id"]] = shuffle_choices({
            "type": original["type"],
            "difficulty": original["difficulty"],
            **{field: item.get(field) for field in _CONTENT_FIELDS},
        })
    if items and not replacements:
        raise ContentValidationError("No replacement is usable. Choose knowledge that is not listed as covered yet.")
    return replacements, new_knowledge


async def _request(run: Callable, stage: str, context: dict, parse: Callable[[str], Parsed]) -> Parsed:
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        llm_response = await run(stage=stage, context=context)
        try:
            return parse(llm_response)
        except (LLMJSONError, ContentValidationError) as e:
            last_error = e
            context = {**context, "previous_error": str(e), "attempt": attempt}
    raise last_error


async def _find_duplicates(run: Callable, topic: str, questions: list[dict]) -> tuple[list[dict], list[str]]:
    # Jeder Batch hat dieselbe Abfolge von Fragetypen. Ungemischt paart die KI die Fragen
    # nach ihrer Position (11 mit 1, 12 mit 2, ...) statt nach ihrem Inhalt.
    questions = random.sample(questions, len(questions))
    lines = to_json_lines([
        {
            "number": number,
            "type": question["type"],
            "difficulty": question["difficulty"],
            "question": question["question"],
            "correct_answer": _correct_answer(question),
        }
        for number, question in enumerate(questions, start=1)
    ])
    notes = await _request(run, "DEDUPLICATE", {"topic": topic, "questions_raw": lines}, _parse_notes)
    return _split_by_knowledge(questions, notes)


async def _replace(
    run: Callable, request_id: UUID, req: GenerateRequest, originals: list[dict], covered: list[str]
) -> tuple[dict[str, dict], list[str]]:
    context = {
        "topic": req.topic,
        "language": req.language.value,
        # Sortiert, weil die KI sonst die zuletzt ergänzten Einträge der Reihe nach übernimmt.
        "covered_knowledge": "\n".join(f"- {knowledge}" for knowledge in sorted(covered)),
        "questions_raw": to_json_lines([
            {"number": number, "type": question["type"], "difficulty": question["difficulty"]}
            for number, question in enumerate(originals, start=1)
        ]),
        "context_text": req.context_text,
        "upload_context": req.upload_context,
    }
    return await _request(
        run, "REPLACE_DUPLICATES", context,
        lambda response: _parse_replacements(response, originals, covered, request_id),
    )


async def generate_duplicate_replacements(
    db: Session,
    request_id: UUID,
    req: GenerateRequest,
    questions: list[dict],
    on_progress: Callable[[int, str], None],
    stage_runner: StageRunner = run_stage,
    llm_provider: LLMProvider | None = None,
) -> dict[str, dict]:
    """Neue Inhalte für inhaltlich doppelte Fragen, zugeordnet über die ID der ersetzten Frage."""
    call = {"db": db, "request_id": request_id, "language": req.language.value, "llm_provider": llm_provider}
    run = partial(stage_runner, **call)
    try:
        duplicates, covered = await _find_duplicates(run, req.topic, questions)
    except AppError:
        # Die Fragen sind schon fertig: lieber doppelte darunter als ein gescheiterter Auftrag.
        logger.warning("DEDUPLICATE failed (request %s), keeping all questions", request_id, exc_info=True)
        return {}

    # In einer einzigen Antwort schreibt die KI nur wenige Ersatzfragen, egal wie viele fehlen.
    size = settings.question_batch_size
    pending = duplicates
    replacements: dict[str, dict] = {}
    for _ in range(MAX_REPLACEMENT_ROUNDS * math.ceil(len(duplicates) / size)):
        if not pending:
            break
        package, pending = pending[:size], pending[size:]
        on_progress(100 * len(replacements) // len(duplicates), STAGE_LABEL)
        try:
            new, new_knowledge = await _replace(run, request_id, req, package, covered)
        except AppError:
            logger.warning("REPLACE_DUPLICATES failed (request %s), keeping duplicates", request_id, exc_info=True)
            continue
        if not new:
            continue
        covered += new_knowledge
        # Manchmal lässt die KI einen Teil des Pakets aus.
        pending = pending + [question for question in package if question["id"] not in new]
        if has_fact_check_context(req.context_text, req.upload_context):
            checked = await apply_fact_check(
                questions=list(new.values()),
                context_text=req.context_text,
                upload_context=req.upload_context,
                stage_runner=stage_runner,
                **call,
            )
            new = dict(zip(new, checked))
        replacements.update(new)

    on_progress(100, STAGE_LABEL)
    return replacements
