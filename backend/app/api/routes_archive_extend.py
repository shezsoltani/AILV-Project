from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from ..core.auth_utils import get_current_user
from ..db import get_db
from ..models.archive_models import (
    AcceptArchiveDraftsRequest, AcceptArchiveDraftsResponse, ArchiveDraftSelection,
    ArchiveDraftsResponse, DiscardArchiveDraftsResponse,
    ReplaceArchiveQuestionRequest, ReplaceArchiveQuestionResponse,
)
from ..models.generate_models import GenerateRequest, Language
from ..models.job_models import JOB_TYPE_EXTEND_QUESTIONS, JobCreateResponse
from ..models.sql_models import GenerationRequest, Question, User
from ..persistence.archive_repo import get_question_by_id, get_questions_by_request_id
from ..persistence.course_repo import get_course_ids_for_questions
from ..persistence.job_repository import create_job, expire_extension_jobs, find_active_extension_job
from ..persistence.question_repo import delete_generated_questions_by_request
from ..services.archive.draft_service import (
    accept_archive_drafts, discard_archive_drafts, list_archive_drafts_with_target,
    load_question_collection as _load_collection, replace_archive_question,
)
from ..services.archive.collection_request_builder import build_collection_request
from ..services.job_runner import run_questions_job
from ..services.llm_selection import resolve_selection

router = APIRouter(prefix="/archive")


class GenerateMoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int = Field(ge=1, le=50, strict=True)


class GenerateMoreParameters(BaseModel):
    request_id: UUID
    topic: str
    language: Language
    count: int
    types: list[str]
    difficulty_distribution: dict[str, int]
    has_context: bool
    has_upload_context: bool
    course_ids: list[UUID]


def _build_request(
    collection: GenerationRequest,
    count: int,
    questions: list[Question],
    *,
    fixed_type: str | None = None,
    fixed_difficulty: str | None = None,
) -> GenerateRequest:
    try:
        return build_collection_request(
            collection, count, questions=questions,
            fixed_type=fixed_type, fixed_difficulty=fixed_difficulty,
        )
    except ValidationError as exc:
        raise HTTPException(422, "Invalid stored collection parameters.") from exc


@router.get("/{request_id}/generate-more/parameters", response_model=GenerateMoreParameters)
def get_generate_more_parameters(
    request_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GenerateMoreParameters:
    collection = _load_collection(db, request_id, current_user.id)
    questions = get_questions_by_request_id(db, request_id)
    req = _build_request(collection, 10, questions)
    assignments = get_course_ids_for_questions(db, [question.id for question in questions])
    course_sets = [set(assignments.get(question.id, [])) for question in questions]
    common_courses = set.intersection(*course_sets) if course_sets else set()
    return GenerateMoreParameters(
        request_id=request_id,
        topic=req.topic,
        language=req.language,
        count=req.count,
        types=req.types,
        difficulty_distribution=req.difficulty_distribution,
        has_context=bool(req.context_text),
        has_upload_context=bool(req.upload_context),
        course_ids=sorted(common_courses),
    )


@router.post("/{request_id}/generate-more", response_model=JobCreateResponse, status_code=202)
def generate_more(
    request_id: UUID,
    payload: GenerateMoreRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JobCreateResponse:
    user_id = current_user.id
    try:
        response, request_data = _create_extension_job(db, request_id, user_id, payload.count)
    except Exception:
        # Release the row lock here, before the event loop schedules a worker.
        db.rollback()
        raise
    background_tasks.add_task(run_questions_job, response.job_id, request_data, user_id)
    return response


@router.post("/questions/{question_id}/regenerate", response_model=JobCreateResponse, status_code=202)
def regenerate_question(
    question_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JobCreateResponse:
    user_id = current_user.id
    try:
        question = get_question_by_id(db, question_id)
        if question is None:
            raise HTTPException(404, "Question not found.")
        response, request_data = _create_extension_job(
            db,
            question.request_id,
            user_id,
            1,
            fixed_type=question.type,
            fixed_difficulty=question.difficulty,
            target_question_id=question.id,
        )
    except Exception:
        db.rollback()
        raise
    background_tasks.add_task(run_questions_job, response.job_id, request_data, user_id)
    return response


def _create_extension_job(
    db: Session,
    request_id: UUID,
    user_id: UUID,
    count: int,
    *,
    fixed_type: str | None = None,
    fixed_difficulty: str | None = None,
    target_question_id: UUID | None = None,
) -> tuple[JobCreateResponse, dict]:
    collection = _load_collection(db, request_id, user_id, lock=True)
    expire_extension_jobs(db, request_id, user_id)
    active_job = find_active_extension_job(db, request_id, user_id, include_expired=True)
    if active_job is not None:
        raise HTTPException(409, {
            "code": "job_active",
            "message": "Question collection already has an active extension job.",
            "job_id": str(active_job.id),
        })

    questions = get_questions_by_request_id(db, request_id)
    req = resolve_selection(
        _build_request(
            collection,
            count,
            questions,
            fixed_type=fixed_type,
            fixed_difficulty=fixed_difficulty,
        )
    )
    request_data: dict = {
        "existing_request_id": str(request_id),
        "generation_request": req.model_dump(mode="json"),
    }
    if target_question_id is not None:
        request_data["target_question_id"] = str(target_question_id)
    delete_generated_questions_by_request(db, request_id)
    # create_job commits while the collection row is still locked.
    job = create_job(db, user_id, JOB_TYPE_EXTEND_QUESTIONS, request_data)
    return JobCreateResponse(job_id=job.id, status=job.status), request_data


@router.get("/{request_id}/drafts", response_model=ArchiveDraftsResponse)
def get_drafts(
    request_id: UUID, db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ArchiveDraftsResponse:
    drafts, target_question_id = list_archive_drafts_with_target(db, request_id, current_user.id)
    return ArchiveDraftsResponse(
        request_id=request_id, drafts=drafts, target_question_id=target_question_id,
    )


@router.post("/{request_id}/drafts/accept", response_model=AcceptArchiveDraftsResponse)
def accept_drafts(
    request_id: UUID, payload: AcceptArchiveDraftsRequest, db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AcceptArchiveDraftsResponse:
    count = accept_archive_drafts(db, request_id, current_user.id, payload)
    return AcceptArchiveDraftsResponse(request_id=request_id, accepted_count=count)


@router.post("/{request_id}/drafts/discard", response_model=DiscardArchiveDraftsResponse)
def discard_drafts(
    request_id: UUID, payload: ArchiveDraftSelection, db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DiscardArchiveDraftsResponse:
    count = discard_archive_drafts(db, request_id, current_user.id, payload.generated_question_ids)
    return DiscardArchiveDraftsResponse(request_id=request_id, discarded_count=count)


@router.post("/questions/{question_id}/replace", response_model=ReplaceArchiveQuestionResponse)
def replace_question(
    question_id: UUID,
    payload: ReplaceArchiveQuestionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReplaceArchiveQuestionResponse:
    request_id, updated = replace_archive_question(
        db, question_id, current_user.id, payload.generated_question_id,
    )
    return ReplaceArchiveQuestionResponse(
        request_id=request_id, question_id=question_id, question=updated,
    )
