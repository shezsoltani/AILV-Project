# services/finalize_questions_service.py

import copy
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...models.finalization_models import FinalizeQuestionsRequest, FinalQuestion
from ...models.generate_models import manual_edit_fact_check
from ...models.sql_models import GeneratedQuestion, Question
from ...persistence import course_repo
from ...persistence.question_repo import (
    get_generated_questions_by_request,
    add_final_question,
    delete_generated_questions_by_request,
)
from ...core.exceptions import FinalizeStateError
from ..course_service import ensure_courses_belong_to_user


def persist_final_questions(
    db: Session,
    generated: list[GeneratedQuestion],
    selections: list[FinalQuestion],
    course_ids: list[UUID],
    user_id: UUID | None,
) -> list[Question]:
    """Stage final questions and course links in the caller transaction."""

    # LV-Auswahl erneut prüfen, bevor irgendetwas geschrieben wird: Eine LV kann
    # zwischen Generieren und Speichern gelöscht worden sein.
    if course_ids:
        if user_id is None:
            raise ValueError("user_id is required when course_ids are given")
        course_ids = ensure_courses_belong_to_user(db, user_id, course_ids)

    gq_map = {q.id: q for q in generated}
    new_questions: list[Question] = []

    for q in selections:
        gq = gq_map.get(q.generated_question_id)
        if not gq:
            continue

        new_stem = q.stem if q.stem is not None else gq.stem
        new_choices = q.choices if q.choices is not None else gq.choices
        new_correct_index = q.correct_index if q.correct_index is not None else gq.correct_index
        new_correct_indices = q.correct_indices if q.correct_indices is not None else gq.correct_indices
        new_answer = q.answer if q.answer is not None else gq.answer
        new_rationale = q.rationale if q.rationale is not None else gq.rationale

        existing_fact_check = getattr(gq, "fact_check", None)
        if existing_fact_check is None:
            final_fact_check = None
        else:
            content_changed = any(
                new_val != getattr(gq, field)
                for field, new_val in (
                    ("stem", new_stem),
                    ("choices", new_choices),
                    ("correct_index", new_correct_index),
                    ("correct_indices", new_correct_indices),
                    ("answer", new_answer),
                    ("rationale", new_rationale),
                )
            )
            final_fact_check = (
                manual_edit_fact_check()
                if content_changed
                else copy.deepcopy(existing_fact_check)
            )

        question = Question(
            request_id=gq.request_id,
            prompt_id=gq.prompt_id,
            type=q.type if q.type is not None else gq.type,
            difficulty=q.difficulty if q.difficulty is not None else gq.difficulty,
            stem=new_stem,
            choices=new_choices,
            correct_index=new_correct_index,
            correct_indices=new_correct_indices,
            answer=new_answer,
            rationale=new_rationale,
            fact_check=final_fact_check,
        )
        add_final_question(db, question)
        new_questions.append(question)

    if course_ids and new_questions:
        db.flush()
        course_repo.add_question_courses(db, [question.id for question in new_questions], course_ids)
    return new_questions


def finalize_questions(
    *, db: Session, req: FinalizeQuestionsRequest, user_id: UUID | None = None,
) -> int:
    generated = get_generated_questions_by_request(db, req.request_id)
    if not generated:
        raise FinalizeStateError("No generated questions found for this request")
    try:
        new_questions = persist_final_questions(db, generated, req.questions, req.course_ids, user_id)
        delete_generated_questions_by_request(db, req.request_id)
        db.commit()
    except IntegrityError:
        # Eine LV wurde genau zwischen Prüfung und Speichern gelöscht.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found",
        )

    return len(new_questions)
