# backend\app\services\persistence\archive_repo.py
# Datenbank-Zugriff für archivierte Fragen

from sqlalchemy.orm import Session
from uuid import UUID
from typing import List, Optional

from ..models.sql_models import GenerationRequest, Question, QuestionCourse

# Holt ein Thema und alle zugehörigen finalisierten Fragen aus der Datenbank
def get_archive_questions(
    db: Session,
    request_id: UUID,
    course_ids: Optional[List[UUID]] = None,
    unassigned: bool = False,
) -> tuple[GenerationRequest | None, List[Question]]:
    generation_request = (
        db.query(GenerationRequest)
        .filter(GenerationRequest.id == request_id)
        .first()
    )
    
    # Gibt None zurück, falls das Thema nicht gefunden wurde
    if not generation_request:
        return None, []
    
    query = (
        db.query(Question)
        .filter(Question.request_id == request_id)
    )

    if course_ids:
        query = query.filter(
            Question.id.in_(
                db.query(QuestionCourse.question_id).filter(
                    QuestionCourse.course_id.in_(course_ids)
                )
            )
        )
    elif unassigned:
        query = query.filter(
            ~Question.id.in_(db.query(QuestionCourse.question_id))
        )

    questions = (
        query
        .order_by(Question.created_at.asc())
        .all()
    )
    
    return generation_request, questions


def get_question_by_id(
    db: Session, question_id: UUID, *, lock: bool = False
) -> Question | None:
    query = db.query(Question).filter(Question.id == question_id)
    if lock:
        query = query.with_for_update()
    return query.first()


def get_questions_by_request_id(db: Session, request_id: UUID) -> List[Question]:
    return (
        db.query(Question)
        .filter(Question.request_id == request_id)
        .order_by(Question.created_at.asc())
        .all()
    )


def update_archive_questions(
    db: Session, questions_to_update: list[tuple[Question, dict]]
) -> None:
    for q, update_dict in questions_to_update:
        if "stem" in update_dict:
            q.stem = update_dict["stem"]
        if "difficulty" in update_dict:
            q.difficulty = update_dict["difficulty"]
        if "choices" in update_dict:
            q.choices = update_dict["choices"]
        if "correct_index" in update_dict:
            q.correct_index = update_dict["correct_index"]
        if "correct_indices" in update_dict:
            q.correct_indices = update_dict["correct_indices"]
        if "answer" in update_dict:
            q.answer = update_dict["answer"]
        if "rationale" in update_dict:
            q.rationale = update_dict["rationale"]
        if "fact_check" in update_dict:
            q.fact_check = update_dict["fact_check"]

def get_generation_request_by_id(db: Session, request_id: UUID) -> GenerationRequest | None:
    return (
        db.query(GenerationRequest)
        .filter(GenerationRequest.id == request_id)
        .first()
    )
def delete_generation_request(db: Session, generation_request: GenerationRequest) -> None:
    db.delete(generation_request)
    db.commit()
