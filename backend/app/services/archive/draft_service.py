from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...models.archive_models import AcceptArchiveDraftsRequest, ArchiveDraft, DuplicateOf
from ...models.finalization_models import FinalQuestion
from ...models.sql_models import GeneratedQuestion, GenerationRequest, Job, Question
from ...persistence.archive_repo import get_question_by_id, get_questions_by_request_id
from ...persistence.job_repository import (
    ACTIVE_JOB_STATUSES, find_active_extension_job, find_latest_extension_job, get_job,
    lock_question_collection, update_job,
)
from ...persistence.question_repo import (
    delete_generated_questions_by_ids, delete_generated_questions_by_request,
    get_generated_questions_by_ids, get_generated_questions_by_request,
)
from ..finalization.finalize_service import persist_final_questions
from .duplicate_check import TextCandidate, annotate_drafts


def load_question_collection(
    db: Session, request_id: UUID, user_id: UUID, *, lock: bool = False
) -> GenerationRequest:
    query = db.query(GenerationRequest).filter(GenerationRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    collection = query.first()
    if collection is None or collection.request_type != "questions":
        raise HTTPException(404, "Question collection not found.")
    if collection.user_id != user_id:
        raise HTTPException(403, "Access denied.")
    return collection


def _to_draft_preview(
    item: GeneratedQuestion | Question, *, duplicate_of: DuplicateOf | None = None,
) -> ArchiveDraft:
    return ArchiveDraft(
        id=item.id, question=item.stem, type=item.type, difficulty=item.difficulty,
        choices=item.choices, correct_index=item.correct_index,
        correct_indices=item.correct_indices, answer=item.answer, rationale=item.rationale,
        duplicate_of=duplicate_of,
    )


def _candidate(item: GeneratedQuestion | Question) -> TextCandidate:
    return TextCandidate(id=item.id, text=item.stem, created_at=getattr(item, "created_at", None))


def _extract_target_question_id(job: Job | None) -> UUID | None:
    if job is None or not isinstance(job.request_data, dict):
        return None
    raw = job.request_data.get("target_question_id")
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        return None


def list_archive_drafts_with_target(
    db: Session, request_id: UUID, user_id: UUID,
) -> tuple[list[ArchiveDraft], UUID | None]:
    try:
        load_question_collection(db, request_id, user_id, lock=True)
        active_job = find_active_extension_job(db, request_id, user_id, include_expired=True)
        if active_job:
            return [], _extract_target_question_id(active_job)
        latest_job = find_latest_extension_job(db, request_id, user_id)
        target_question_id = _extract_target_question_id(latest_job)
        raw_drafts = get_generated_questions_by_request(db, request_id)
        existing = get_questions_by_request_id(db, request_id)
        duplicates = annotate_drafts(
            [_candidate(draft) for draft in raw_drafts],
            existing=[_candidate(question) for question in existing],
            original_id=target_question_id,
        )
        drafts = [
            _to_draft_preview(draft, duplicate_of=duplicates.get(draft.id))
            for draft in raw_drafts
        ]
        return drafts, target_question_id
    finally:
        db.rollback()


def list_archive_drafts(db: Session, request_id: UUID, user_id: UUID) -> list[ArchiveDraft]:
    drafts, _ = list_archive_drafts_with_target(db, request_id, user_id)
    return drafts


def _load_selected_drafts(
    db: Session, request_id: UUID, user_id: UUID, ids: list[UUID],
) -> list[GeneratedQuestion]:
    load_question_collection(db, request_id, user_id, lock=True)
    if find_active_extension_job(db, request_id, user_id, include_expired=True):
        raise HTTPException(409, "Question collection has an unfinished extension job.")

    generated = get_generated_questions_by_ids(db, ids)
    if any(draft.request_id != request_id for draft in generated):
        raise HTTPException(403, "A selected draft belongs to another collection.")
    if len(generated) != len(ids):
        raise HTTPException(409, "A selected draft is no longer available.")
    return generated


def _delete_selection(db: Session, request_id: UUID, ids: list[UUID]) -> int:
    deleted = delete_generated_questions_by_ids(db, request_id, ids)
    if deleted != len(ids):
        raise HTTPException(409, "A selected draft is no longer available.")
    return deleted


def accept_archive_drafts(
    db: Session, request_id: UUID, user_id: UUID, payload: AcceptArchiveDraftsRequest,
) -> int:
    try:
        ids = payload.generated_question_ids
        drafts = _load_selected_drafts(db, request_id, user_id, ids)
        edits = {change.generated_question_id: change for change in payload.changes}
        selections = [edits[draft_id] if draft_id in edits else FinalQuestion(
            generated_question_id=draft_id,
        ) for draft_id in ids]
        questions = persist_final_questions(db, drafts, selections, payload.course_ids, user_id)
        _delete_selection(db, request_id, ids)
        db.commit()
        return len(questions)
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "pgcode", None) == "23503" and payload.course_ids:
            raise HTTPException(404, "Course not found") from exc
        raise
    except Exception:
        db.rollback()
        raise


def replace_archive_question(
    db: Session, question_id: UUID, user_id: UUID, generated_question_id: UUID,
) -> tuple[UUID, ArchiveDraft]:
    try:
        question = get_question_by_id(db, question_id)
        if question is None:
            raise HTTPException(404, "Question not found.")

        drafts = _load_selected_drafts(db, question.request_id, user_id, [generated_question_id])
        draft = drafts[0]
        if draft.type != question.type:
            raise HTTPException(422, "Draft type does not match the target question type.")

        # ID, Typ, Schwierigkeit und LV-Zuordnung der bestehenden Frage bleiben erhalten.
        question.prompt_id = draft.prompt_id
        question.stem = draft.stem
        question.choices = draft.choices
        question.correct_index = draft.correct_index
        question.correct_indices = draft.correct_indices
        question.answer = draft.answer
        question.rationale = draft.rationale

        _delete_selection(db, question.request_id, [draft.id])
        db.commit()
        return question.request_id, _to_draft_preview(question)
    except Exception:
        db.rollback()
        raise


def discard_archive_drafts(
    db: Session, request_id: UUID, user_id: UUID, ids: list[UUID],
) -> int:
    try:
        _load_selected_drafts(db, request_id, user_id, ids)
        discarded = _delete_selection(db, request_id, ids)
        db.commit()
        return discarded
    except Exception:
        db.rollback()
        raise


def fail_extension_job(
    db: Session, request_id: UUID, user_id: UUID, job_id: UUID,
    *, error_message: str, stage_label: str | None = None,
) -> Job | None:
    """Clear drafts and fail the job atomically while it still owns the collection."""
    try:
        collection_exists = lock_question_collection(db, request_id, user_id)
        job = get_job(db, job_id, lock=True)
        if job is None or job.status not in ACTIVE_JOB_STATUSES:
            db.commit()
            return job
        if collection_exists:
            delete_generated_questions_by_request(db, request_id)
        return update_job(
            db, job_id, status="failed", stage_label=stage_label,
            error_message=error_message, result_data={},
        )
    except Exception:
        db.rollback()
        raise
