from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..models.finalization_models import (
    FinalizeQuestionsRequest,
    FinalizeQuestionsResponse,
)
from ..services.finalization.finalize_service import finalize_questions
from ..db import get_db
from ..core.auth_utils import get_current_user
from ..models.sql_models import User, GenerationRequest
from ..persistence.job_repository import find_active_extension_job

router = APIRouter()

@router.post("/finalize", response_model=FinalizeQuestionsResponse)
def finalize_questions_endpoint(
    req: FinalizeQuestionsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return _finalize_questions_endpoint(req, db, current_user.id)
    except Exception:
        db.rollback()
        raise


def _finalize_questions_endpoint(
    req: FinalizeQuestionsRequest, db: Session, user_id: UUID,
) -> FinalizeQuestionsResponse:
    generation_request = (
        db.query(GenerationRequest)
        .filter(GenerationRequest.id == req.request_id)
        .with_for_update()
        .first()
    )

    if not generation_request:
        raise HTTPException(
            status_code=404,
            detail="Generation request not found",
        )

    if generation_request.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not allowed to finalize this request",
        )

    if generation_request.request_type != "questions":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"This endpoint only finalizes question requests, not '{generation_request.request_type}' requests.",
        )

    if find_active_extension_job(db, req.request_id, user_id, include_expired=True):
        raise HTTPException(409, "Question collection has an unfinished extension job.")
    count = finalize_questions(db=db, req=req, user_id=user_id)

    return FinalizeQuestionsResponse(
        success=True,
        request_id=req.request_id,
        finalized_count=count,
        message="Questions finalized successfully",
    )
