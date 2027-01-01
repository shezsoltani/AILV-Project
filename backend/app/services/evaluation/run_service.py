# backend/app/services/evaluation/run_service.py
# Testläufe der Evaluierung (SCRUM-73, Epic SCRUM-72).
#
# Ein Testlauf lässt ein gewähltes Modell (OpenAI oder Ollama) alle Fragen eines Test-Sets
# beantworten, misst die Antwortzeit und bewertet jede Antwort mit einem Übereinstimmungs-Score.
# Der Lauf läuft als Hintergrund-Job (job_type "evaluation") mit Fortschritt pro Frage und
# lässt sich über DELETE /api/jobs/{job_id} abbrechen.
#
# Fehler bei einer einzelnen Frage werden im Ergebnis gespeichert, der Lauf geht weiter.
# "failed" wird ein Lauf nur bei Fehlern, die ihn als Ganzes betreffen (z. B. Vorlage fehlt).

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...config import settings
from ...core.exceptions import AppError, LLMAPIError
from ...db import JobSessionLocal
from ...models.evaluation_models import (
    EvaluationResultItem,
    EvaluationRunCreate,
    EvaluationRunCreateResponse,
    EvaluationRunDetail,
    EvaluationRunListItem,
)
from ...models.job_models import JOB_TYPE_EVALUATION
from ...models.sql_models import EvaluationRun
from ...persistence import evaluation_repo
from ...persistence.evaluation_repo import RunStats
from ...persistence.job_lock import with_job_lock
from ...persistence.job_repository import create_job, get_job, update_job
from ..batch_runner import JobCancelledError
from ..job_runner import ensure_job_not_cancelled
from ..llm_provider import LLMProvider
from ..llm_selection import create_provider, resolve_selection
from ..templateService import get_template_by_stage, render_template
from .scoring import AnswerScorer, Embedder, OllamaEmbedder
from .test_set_service import TEST_SET_NOT_FOUND

logger = logging.getLogger(__name__)

EVAL_ANSWER_STAGE = "EVAL_ANSWER"
RUN_NOT_FOUND = "Evaluation run not found"
TEST_SET_DELETED = "Das Test-Set wurde während des Testlaufs gelöscht."

# qwen3 und ähnliche Modelle können trotz think=false einen Denkblock voranstellen.
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.S | re.I)


class _RunDeletedError(Exception):
    """Lauf (und damit Test-Set) wurde während der Ausführung gelöscht."""


@dataclass(frozen=True)
class _ItemSnapshot:
    id: UUID
    position: int
    question: str
    expected_answer: str
    context: Optional[str]


def _clean_answer(raw: str) -> str:
    return _THINK_BLOCK.sub("", raw or "").strip()


def _error_text(exc: Exception) -> str:
    if isinstance(exc, LLMAPIError):
        return exc.message
    text = exc.detail if isinstance(exc, AppError) else str(exc)
    return (text or exc.__class__.__name__).strip()[:1000]


# ---------------------------------------------------------------------------
# Starten (läuft im Request)
# ---------------------------------------------------------------------------

def start_run(
    db: Session, user_id: UUID, test_set_id: UUID, payload: EvaluationRunCreate
) -> EvaluationRunCreateResponse:
    """Prüft alles, legt Job und Lauf an. Den Hintergrundlauf startet die Route."""
    test_set = evaluation_repo.get_test_set_by_id_and_user(db, test_set_id, user_id)
    if not test_set:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=TEST_SET_NOT_FOUND)

    # Nicht freigegebener Anbieter oder nicht freigegebenes Modell -> 422, kein Job.
    selection = resolve_selection(payload)
    if selection.provider == "openai" and not settings.openai_api_key:
        raise HTTPException(422, "Für OpenAI ist auf diesem Server kein API-Key hinterlegt.")

    item_count = evaluation_repo.count_items(db, test_set.id)
    if item_count == 0:
        raise HTTPException(422, "Das Test-Set enthält keine Fragen.")

    job = create_job(
        db,
        user_id=user_id,
        job_type=JOB_TYPE_EVALUATION,
        request_data={
            "test_set_id": str(test_set.id),
            "provider": selection.provider,
            "model": selection.model,
            # Bewertungseinstellungen zum Zeitpunkt des Starts, damit der Lauf nachvollziehbar bleibt.
            "match_threshold": settings.evaluation_match_threshold,
            "embedding_model": settings.evaluation_embedding_model,
        },
    )
    run = evaluation_repo.create_run(db, test_set.id, selection.provider, selection.model, job.id)
    update_job(db, job.id, batch_total=item_count, stage_label="Wartet auf Start")
    return EvaluationRunCreateResponse(
        run_id=run.id,
        job_id=job.id,
        status=run.status,
        provider=run.provider,
        model=run.model,
        item_count=item_count,
    )


# ---------------------------------------------------------------------------
# Hintergrundlauf
# ---------------------------------------------------------------------------

def _ensure_run_exists(db: Session, run_id: UUID) -> EvaluationRun:
    run = evaluation_repo.get_run(db, run_id)
    if run is None:
        raise _RunDeletedError()
    return run


@with_job_lock
async def run_evaluation_job(
    job_id: UUID,
    run_id: UUID,
    user_id: UUID,
    *,
    session_factory: Callable = JobSessionLocal,
    provider_factory: Callable[[EvaluationRunCreate], LLMProvider] = create_provider,
    embedder: Optional[Embedder] = None,
) -> None:
    db = session_factory()
    try:
        ensure_job_not_cancelled(db, job_id)
        run = _ensure_run_exists(db, run_id)
        test_set = run.test_set
        items = [
            _ItemSnapshot(i.id, i.position, i.question, i.expected_answer, i.context)
            for i in evaluation_repo.get_items(db, test_set.id)
        ]
        job = get_job(db, job_id)
        options = (job.request_data or {}) if job else {}
        threshold = float(options.get("match_threshold", settings.evaluation_match_threshold))
        embedding_model = options.get("embedding_model") or settings.evaluation_embedding_model

        if not items:
            raise ValueError("Das Test-Set enthält keine Fragen mehr.")
        template = get_template_by_stage(db, EVAL_ANSWER_STAGE, test_set.language)
        provider = provider_factory(EvaluationRunCreate(provider=run.provider, model=run.model))
        scorer = AnswerScorer(
            embedder or OllamaEmbedder(
                settings.ollama_base_url, embedding_model, settings.ollama_timeout_seconds,
            ),
            threshold,
        )

        total = len(items)
        evaluation_repo.set_run_status(db, run_id, "running")
        update_job(
            db, job_id, status="running", progress=0, batch_current=0, batch_total=total,
            stage_label=f"Frage 1 von {total} wird beantwortet",
        )

        for index, item in enumerate(items, start=1):
            ensure_job_not_cancelled(db, job_id)
            _ensure_run_exists(db, run_id)

            prompt = render_template(
                template, {"question": item.question, "context": item.context or ""},
            )
            answer: Optional[str] = None
            error: Optional[str] = None
            started = time.perf_counter()
            try:
                answer = _clean_answer(await provider.complete(prompt)) or None
                if answer is None:
                    error = "Das Modell hat eine leere Antwort geliefert."
            except Exception as exc:  # Fehler betrifft nur diese Frage
                logger.warning("Job %s: evaluation item %s failed", job_id, item.id, exc_info=True)
                error = _error_text(exc)
            duration_ms = max(0, round((time.perf_counter() - started) * 1000))

            score: Optional[float] = None
            matched = False
            if answer is not None:
                result = await scorer.score(answer, item.expected_answer)
                score, matched = result.score, result.matched
                if result.note:
                    error = result.note

            # Nach einem Abbruch während der Antwort nichts mehr speichern.
            ensure_job_not_cancelled(db, job_id)
            try:
                evaluation_repo.add_result(
                    db, run_id, item.id, answer=answer, score=score, matched=matched,
                    duration_ms=duration_ms, error=error,
                )
            except IntegrityError:
                db.rollback()
                _ensure_run_exists(db, run_id)
                # Nur die Frage wurde inzwischen gelöscht: überspringen, weiter mit der nächsten.
                logger.info("Job %s: evaluation item %s was deleted, skipped", job_id, item.id)

            update_job(
                db, job_id,
                progress=min(99, round(index * 100 / total)),
                batch_current=index,
                stage_label=f"Frage {index} von {total} beantwortet",
            )

        ensure_job_not_cancelled(db, job_id)
        stats = evaluation_repo.get_run_stats(db, [run_id]).get(run_id, RunStats())
        evaluation_repo.set_run_status(db, run_id, "completed", finished=True)
        update_job(
            db, job_id, status="completed", progress=100, stage_label="Abgeschlossen",
            result_data={
                "run_id": str(run_id),
                "test_set_id": str(test_set.id),
                "item_count": total,
                "answered_count": stats.answered_count,
                "error_count": stats.error_count,
                "scored_count": stats.scored_count,
                "matched_count": stats.matched_count,
                "average_score": stats.average_score,
                "scoring_note": scorer.unavailable_reason,
            },
        )

    except JobCancelledError:
        _cleanup(db, job_id, lambda: evaluation_repo.set_run_status(db, run_id, "failed", finished=True))
    except _RunDeletedError:
        _cleanup(db, job_id, lambda: update_job(
            db, job_id, status="failed", error_message=TEST_SET_DELETED,
        ))
    except Exception as exc:
        logger.exception("Job %s failed (evaluation run %s)", job_id, run_id)
        message = _error_text(exc)

        def mark_failed() -> None:
            evaluation_repo.set_run_status(db, run_id, "failed", finished=True)
            update_job(db, job_id, status="failed", error_message=message)

        _cleanup(db, job_id, mark_failed)
    finally:
        db.close()


def _cleanup(db: Session, job_id: UUID, action: Callable[[], None]) -> None:
    """Status nach einem Fehler setzen, ohne dass ein zweiter Fehler den Hintergrund-Task sprengt."""
    try:
        db.rollback()
        action()
    except Exception:
        logger.exception("Job %s: final state could not be saved", job_id)
        db.rollback()


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------

def _to_list_item(run: EvaluationRun, stats: RunStats, item_count: int) -> EvaluationRunListItem:
    return EvaluationRunListItem(
        id=run.id,
        test_set_id=run.test_set_id,
        provider=run.provider,
        model=run.model,
        status=run.status,
        job_id=run.job_id,
        created_at=run.created_at,
        finished_at=run.finished_at,
        item_count=item_count,
        answered_count=stats.answered_count,
        error_count=stats.error_count,
        scored_count=stats.scored_count,
        matched_count=stats.matched_count,
        average_score=stats.average_score,
        average_duration_ms=stats.average_duration_ms,
    )


def list_runs(db: Session, user_id: UUID, test_set_id: UUID) -> List[EvaluationRunListItem]:
    test_set = evaluation_repo.get_test_set_by_id_and_user(db, test_set_id, user_id)
    if not test_set:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=TEST_SET_NOT_FOUND)
    runs = evaluation_repo.get_runs_for_test_set(db, test_set.id)
    stats = evaluation_repo.get_run_stats(db, [run.id for run in runs])
    item_count = evaluation_repo.count_items(db, test_set.id)
    return [_to_list_item(run, stats.get(run.id, RunStats()), item_count) for run in runs]


def get_run(db: Session, user_id: UUID, run_id: UUID) -> EvaluationRunDetail:
    run = evaluation_repo.get_run_by_id_and_user(db, run_id, user_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=RUN_NOT_FOUND)
    stats = evaluation_repo.get_run_stats(db, [run.id]).get(run.id, RunStats())
    options = (run.job.request_data or {}) if run.job else {}
    rows = evaluation_repo.get_results_with_items(db, run.id)
    return EvaluationRunDetail(
        **_to_list_item(run, stats, evaluation_repo.count_items(db, run.test_set_id)).model_dump(),
        test_set_name=run.test_set.name,
        match_threshold=float(options.get("match_threshold", settings.evaluation_match_threshold)),
        embedding_model=options.get("embedding_model") or settings.evaluation_embedding_model,
        results=[
            EvaluationResultItem(
                id=result.id,
                item_id=item.id,
                position=item.position,
                question=item.question,
                expected_answer=item.expected_answer,
                answer=result.answer,
                score=result.score,
                matched=result.matched,
                duration_ms=result.duration_ms,
                error=result.error,
            )
            for result, item in rows
        ],
    )
