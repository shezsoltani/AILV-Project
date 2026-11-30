from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from ..core.auth_utils import get_current_user
from ..db import get_db
from ..models.generate_models import GenerateRequest, Language
from ..models.job_models import JOB_TYPE_EXTEND_QUESTIONS, JobCreateResponse
from ..models.sql_models import GenerationRequest, Question, User
from ..persistence.archive_repo import get_questions_by_request_id
from ..persistence.course_repo import get_course_ids_for_questions
from ..persistence.job_repository import create_job, find_active_extension_job
from ..services.archive.collection_request_builder import build_collection_request
from ..services.job_runner import run_questions_job
from ..services.llm_selection import resolve_selection

router = APIRouter(prefix="/archive/{request_id}/generate-more")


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


def _load_collection(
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


def _build_request(
    collection: GenerationRequest, count: int, questions: list[Question]
) -> GenerateRequest:
    try:
        return build_collection_request(collection, count, questions=questions)
    except ValidationError as exc:
        raise HTTPException(422, "Invalid stored collection parameters.") from exc


@router.get("/parameters", response_model=GenerateMoreParameters)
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


@router.post("", response_model=JobCreateResponse, status_code=202)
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


def _create_extension_job(
    db: Session, request_id: UUID, user_id: UUID, count: int
) -> tuple[JobCreateResponse, dict]:
    collection = _load_collection(db, request_id, user_id, lock=True)
    active_job = find_active_extension_job(db, request_id, user_id)
    if active_job is not None:
        raise HTTPException(409, {
            "code": "job_active",
            "message": "Question collection already has an active extension job.",
            "job_id": str(active_job.id),
        })

    questions = get_questions_by_request_id(db, request_id)
    req = resolve_selection(_build_request(collection, count, questions))
    request_data = {
        "existing_request_id": str(request_id),
        "generation_request": req.model_dump(mode="json"),
    }
    # create_job commits while the collection row is still locked.
    job = create_job(db, user_id, JOB_TYPE_EXTEND_QUESTIONS, request_data)
    return JobCreateResponse(job_id=job.id, status=job.status), request_data
