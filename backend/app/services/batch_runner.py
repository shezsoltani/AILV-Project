import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import TypeVar
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..config import settings
from .llm_selection import create_provider
from ..persistence.job_repository import update_job
from ..persistence.archive_repo import get_questions_by_request_id
from ..persistence.generated_questions_repo import store_generated_questions, update_generated_questions
from ..persistence.generation_repo import create_generation_request_db
from ..models.archive_models import RegenerateQuestionsRequest
from ..models.generate_models import GenerateRequest, GenerateResponse
from ..models.slides_models import SlidesGenerateRequest, SlidesGenerateResponse
from .generation.duplicate_service import STAGE_LABEL as DUPLICATE_STAGE_LABEL, generate_duplicate_replacements
from .generation.orchestrator import generate_questions
from .generation.revision_service import REVISE_STAGE, STAGE_LABEL as REVISE_STAGE_LABEL, revise_questions
from .finalization.finalize_service import QUESTION_FIELDS
from .generation.slides_orchestrator import generate_slides, generate_slides_outline

logger = logging.getLogger(__name__)

BATCH_RETRY_MAX = 3

T = TypeVar("T")


class JobCancelledError(Exception):
    pass


class BatchFailedError(Exception):
    """Ein Batch ist in allen Versuchen gescheitert; der letzte Fehler steht in __cause__."""


# Verhindert, dass ein Custom Prompt mit fest eingebautem count bei Mehrfach-Batches falsche Mengen vorgibt.
def _custom_prompts_for_batch(
    custom_prompts: dict[str, str] | None,
    *,
    batch_total: int,
    stage: str,
    count_placeholder: str,
) -> dict[str, str] | None:
    """Entfernt count-gebundene Custom Prompts ohne Platzhalter bei Mehrfach-Batches."""
    if not custom_prompts or batch_total <= 1:
        return custom_prompts

    prompt = custom_prompts.get(stage)
    if prompt is None or count_placeholder in prompt:
        return custom_prompts

    resolved = dict(custom_prompts)
    del resolved[stage]
    return resolved


def _compute_batches(total: int, batch_size: int) -> list[int]:
    full, remainder = divmod(total, batch_size)
    batches = [batch_size] * full
    if remainder:
        batches.append(remainder)
    return batches


def _apply_replacement(question: dict, replacement: dict | None) -> dict:
    if replacement is None:
        return question
    # Der Fragetext heißt im Job-Ergebnis "question", in der Datenbank "stem".
    content = {field: value for field, value in replacement.items() if field != "stem"}
    return {**question, **content, "question": replacement["stem"]}


def _get_concurrency(provider: str, limit: int) -> int:
    # Lokale Modelle rechnen auf einer GPU. Gleichzeitige Anfragen würden dort nur warten und ins Zeitlimit laufen.
    return 1 if provider == "ollama" else limit


async def _run_all_or_cancel(coroutines: list[Coroutine[None, None, None]]) -> None:
    """Bricht beim ersten Fehler die übrigen ab und wartet auf ihr Ende, bevor der Fehler weitergeht."""
    tasks = [asyncio.create_task(coroutine) for coroutine in coroutines]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class _BatchRun:
    """Startet die Batches eines Auftrags gleichzeitig, wiederholt gescheiterte und meldet den Fortschritt."""

    def __init__(
        self,
        job_id: UUID,
        db: Session,
        on_progress: Callable[[int, str], None],
        write_status: Callable[..., None],
        *,
        batch_total: int,
        part_total: int,
        concurrency: int,
        start_batch: int = 1,
        finished_parts: int = 0,
        start_progress: int = 0,
        always_rollback: bool = False,
    ) -> None:
        self._job_id = job_id
        self._db = db
        self._on_progress = on_progress
        self._write_status = write_status
        self._batch_total = batch_total
        self._part_total = part_total
        self._start_batch = start_batch
        # Teile vor den Batches, zum Beispiel die Gliederung
        self._finished_parts = finished_parts
        self._start_progress = start_progress
        self._always_rollback = always_rollback
        self._slots = asyncio.Semaphore(concurrency)
        self._progress = {
            i: 100 if i < start_batch else start_progress for i in range(1, batch_total + 1)
        }
        self._retrying: set[int] = set()

    # Die Anzeige kennt nur einen laufenden Teil. Der Fortschritt aller Batches wird deshalb zusammengezählt.
    def _overall_progress(self) -> tuple[int, int]:
        done = sum(self._progress.values())
        current = min(done // 100 + 1, self._batch_total)
        return self._finished_parts + current, done - (current - 1) * 100

    def _write_overall_status(self, **fields) -> None:
        current, progress = self._overall_progress()
        self._write_status(
            batch_current=current,
            batch_total=self._part_total,
            progress=progress,
            batch_retrying=bool(self._retrying),
            **fields,
        )

    async def run(
        self,
        generate: Callable[[int, Callable[[int, str], None]], Awaitable[T]],
        collect: Callable[[T], dict],
        start_label: str,
    ) -> None:
        """generate erzeugt einen Batch, collect übernimmt ihn und liefert den neuen Zwischenstand."""
        await _run_all_or_cancel([
            self._run_batch(i, generate, collect, start_label)
            for i in range(self._start_batch, self._batch_total + 1)
        ])

    # Alle Batches nutzen dieselbe Session. Das geht, weil sie nur beim Warten wechseln
    # und bis dahin jede Änderung gespeichert ist.
    async def _run_batch(self, i: int, generate, collect, start_label: str) -> None:
        last_stage_label = "Initialisierung"

        def on_batch_progress(progress: int, stage_label: str) -> None:
            nonlocal last_stage_label
            last_stage_label = stage_label
            self._progress[i] = progress
            self._write_overall_status()
            # Prüft auch, ob der Nutzer abgebrochen hat.
            self._on_progress(self._overall_progress()[1], stage_label)

        async with self._slots:
            self._write_overall_status(stage_label=start_label)

            for attempt in range(1, BATCH_RETRY_MAX + 1):
                try:
                    response = await generate(i, on_batch_progress)
                    break
                # Abbruch durch den Nutzer sofort nach oben durchreichen, kein Retry.
                except JobCancelledError:
                    raise
                except Exception as e:
                    if self._always_rollback or isinstance(e, SQLAlchemyError):
                        self._db.rollback()
                    logger.warning("Job %s: batch %s, attempt %s failed", self._job_id, i, attempt, exc_info=True)

                    if attempt == BATCH_RETRY_MAX:
                        raise BatchFailedError(
                            f"Batch {i} von {self._batch_total} konnte nach {BATCH_RETRY_MAX} Versuchen nicht "
                            f"abgeschlossen werden (Schritt '{last_stage_label}'): {str(e)}"
                        ) from e

                    self._progress[i] = self._start_progress
                    self._retrying.add(i)
                    self._write_overall_status(
                        stage_label=(
                            f"Teil {self._finished_parts + i} von {self._part_total} fehlgeschlagen – "
                            f"wird erneut generiert (Versuch {attempt} von {BATCH_RETRY_MAX})"
                        ),
                    )

            self._progress[i] = 100
            self._retrying.discard(i)
            self._write_overall_status(result_data=collect(response))


async def run_question_batches(
    job_id: UUID,
    req: GenerateRequest,
    user_id: UUID,
    db: Session,
    on_progress,
    start_batch: int = 1,
    accumulated_questions: list | None = None,
    existing_request_id: UUID | None = None,
    *,
    before_write: Callable[[], None] | None = None,
) -> tuple[list, UUID]:
    llm_provider = create_provider(req)
    if accumulated_questions is None:
        accumulated_questions = []

    batches = _compute_batches(req.count, settings.question_batch_size)
    n = len(batches)
    # Die Batches kennen einander nicht. Ab zwei folgt deshalb als letzter Teil die Suche nach doppelten Fragen.
    part_total = n + 1 if n > 1 else n
    # Einmalig vor der Batch-Schleife berechnen, damit alle Batches dieselbe bereinigte Prompt-Map nutzen.
    batch_custom_prompts = _custom_prompts_for_batch(
        req.custom_prompts,
        batch_total=n,
        stage="SKELETON",
        count_placeholder="{{count}}",
    )

    if existing_request_id is None:
        db_req = create_generation_request_db(db, req, user_id)
        shared_request_id = db_req.id
    else:
        shared_request_id = existing_request_id

    def write_batch_status(**fields) -> None:
        if before_write is not None:
            before_write()
        update_job(db, job_id, **fields)

    store_options = {"before_store": before_write} if before_write is not None else {}

    batch_run = _BatchRun(
        job_id, db, on_progress, write_batch_status,
        batch_total=n,
        part_total=part_total,
        concurrency=_get_concurrency(req.provider, settings.question_batch_concurrency),
        start_batch=start_batch,
        always_rollback=before_write is not None,
    )

    async def generate_batch(i: int, on_batch_progress: Callable[[int, str], None]) -> GenerateResponse:
        return await generate_questions(
            req.model_copy(update={"count": batches[i - 1]}),
            db,
            user_id=user_id,
            on_progress=on_batch_progress,
            existing_request_id=shared_request_id,
            custom_prompts=batch_custom_prompts,
            llm_provider=llm_provider,
            **store_options,
        )

    def collect_questions(response: GenerateResponse) -> dict:
        # In der Reihenfolge der Fertigstellung, damit sich in der Vorschau nichts verschiebt.
        accumulated_questions.extend(q.model_dump(mode="json") for q in response.questions)
        return {"request_id": str(shared_request_id), "questions": accumulated_questions}

    await batch_run.run(generate_batch, collect_questions, "Grundstruktur wird erstellt")

    if n > 1:
        write_batch_status(
            batch_current=part_total,
            batch_total=part_total,
            progress=0,
            stage_label=DUPLICATE_STAGE_LABEL,
        )
        replacements = await generate_duplicate_replacements(
            db, shared_request_id, req, accumulated_questions, on_progress, llm_provider=llm_provider,
        )
        if replacements:
            if before_write is not None:
                before_write()
            update_generated_questions(db, shared_request_id, replacements)
            accumulated_questions = [
                _apply_replacement(question, replacements.get(question["id"]))
                for question in accumulated_questions
            ]
            write_batch_status(
                result_data={
                    "request_id": str(shared_request_id),
                    "questions": accumulated_questions,
                },
            )

    return accumulated_questions, shared_request_id


async def run_question_revision(
    job_id: UUID,
    req: GenerateRequest,
    user_id: UUID,
    db: Session,
    on_progress: Callable[[int, str], None],
    existing_request_id: UUID,
    *,
    before_write: Callable[[], None],
    revision: RegenerateQuestionsRequest,
) -> tuple[list[dict], UUID]:
    llm_provider = create_provider(req)
    stored = get_questions_by_request_id(db, existing_request_id)
    stems = {question.id: question.stem for question in stored}
    originals = [
        {"id": question.id, **{field: getattr(question, field) for field in QUESTION_FIELDS}}
        for question in stored if question.id in set(revision.question_ids)
    ]
    size = settings.question_batch_size
    packages = [originals[start:start + size] for start in range(0, len(originals), size)]
    drafts = []

    for i, package in enumerate(packages, start=1):
        before_write()
        update_job(
            db, job_id, batch_current=i, batch_total=len(packages), progress=0, stage_label=REVISE_STAGE_LABEL,
        )
        package_ids = {question["id"] for question in package}
        revisions, prompt_id = await revise_questions(
            db, existing_request_id, req, package,
            other_stems=[stem for question_id, stem in stems.items() if question_id not in package_ids],
            instruction=revision.instruction,
            llm_provider=llm_provider,
        )
        # Das nächste Paket soll die neuen Fassungen kennen, nicht die abgelösten.
        stems.update({question_id: question["stem"] for question_id, question in revisions.items()})
        before_write()
        stored_drafts = store_generated_questions(
            db, request_id=existing_request_id, prompt_id=prompt_id, stage=REVISE_STAGE,
            questions=list(revisions.values()),
        )
        drafts += [
            {"id": str(draft.id), "target_question_id": str(question_id)}
            for question_id, draft in zip(revisions, stored_drafts)
        ]
        on_progress(100, REVISE_STAGE_LABEL)

    return drafts, existing_request_id


async def run_slide_batches(
    job_id: UUID,
    req: SlidesGenerateRequest,
    user_id: UUID,
    db: Session,
    on_progress,
    start_batch: int = 1,
    accumulated_slides: list | None = None,
    existing_request_id: UUID | None = None,
) -> tuple[list, UUID]:
    if accumulated_slides is None:
        accumulated_slides = []

    slide_batch_size = settings.slide_batch_size
    batches = _compute_batches(req.slide_count, slide_batch_size)
    n = len(batches)
    # Einmal pro Auftrag: alle Batches und Wiederholungen nutzen denselben Anbieter.
    llm_provider = create_provider(req)
    custom_prompts = req.custom_prompts or {}

    if existing_request_id is None:
        base_req = GenerateRequest(
            topic=req.topic,
            language=req.language,
            count=1,
            context_text=req.context_text,
            upload_context=req.upload_context,
            upload_document_id=req.upload_document_id,
        )
        db_req = create_generation_request_db(
            db, base_req, user_id=user_id,
            request_type="slides",
            slide_count=req.slide_count,
        )
        shared_request_id = db_req.id
    else:
        shared_request_id = existing_request_id

    first_batch = max(1, start_batch)
    if first_batch > n:
        return accumulated_slides, shared_request_id

    # Bei mehreren Batches ist die Gliederung ein eigener Teil, sonst das erste Drittel des einzigen.
    finished_parts = 1 if n > 1 else 0
    part_total = n + finished_parts
    update_job(
        db, job_id, batch_current=1, batch_total=part_total, progress=0,
        stage_label="Gliederung wird erstellt",
    )
    outline = await generate_slides_outline(
        req, db, shared_request_id,
        custom_prompt=custom_prompts.get("SLIDES_OUTLINE"),
        llm_provider=llm_provider,
    )
    on_progress(100 if finished_parts else 33, "Gliederung wird erstellt")

    written_slides: dict[int, list[dict]] = {}
    is_written = {i: asyncio.Event() for i in range(first_batch, n + 1)}

    batch_run = _BatchRun(
        job_id, db, on_progress, lambda **fields: update_job(db, job_id, **fields),
        batch_total=n,
        part_total=part_total,
        concurrency=_get_concurrency(req.provider, settings.slide_batch_concurrency),
        start_batch=first_batch,
        finished_parts=finished_parts,
        start_progress=0 if finished_parts else 33,
    )

    async def generate_batch(i: int, on_batch_progress: Callable[[int, str], None]) -> SlidesGenerateResponse:
        # Jeder Batch wartet nur auf frühere. Die starten immer zuerst, deshalb blockieren sie sich nie gegenseitig.
        async def share_with_later_batches(slides: list[dict]) -> list[dict]:
            written_slides[i] = slides
            is_written[i].set()
            for earlier in range(first_batch, i):
                await is_written[earlier].wait()
            return [slide for earlier in range(first_batch, i) for slide in written_slides[earlier]]

        offset = (i - 1) * slide_batch_size
        return await generate_slides(
            req.model_copy(update={"slide_count": batches[i - 1]}),
            db,
            user_id=user_id,
            on_progress=on_batch_progress,
            existing_request_id=shared_request_id,
            custom_prompts=custom_prompts,
            llm_provider=llm_provider,
            outline=outline[offset:offset + batches[i - 1]],
            full_outline=outline,
            get_earlier_slides=share_with_later_batches,
        )

    def collect_slides(response: SlidesGenerateResponse) -> dict:
        accumulated_slides.extend(slide.model_dump(mode="json") for slide in response.slides)
        accumulated_slides.sort(key=lambda slide: slide["position"])
        return {"request_id": str(shared_request_id), "slides": accumulated_slides.copy()}

    await batch_run.run(generate_batch, collect_slides, "Folieninhalte werden generiert")

    return accumulated_slides, shared_request_id
