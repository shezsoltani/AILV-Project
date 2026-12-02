import copy
from typing import Any, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.sql_models import GeneratedQuestion as ORMGeneratedQuestion


def _serialize_fact_check(value: Any) -> Optional[dict]:
    """Normalisiert fact_check (dict, Pydantic-Modell oder None) für JSONB."""
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return copy.deepcopy(value)


def store_generated_questions(
    db: Session,
    *,
    request_id: UUID,
    prompt_id: UUID,
    stage: str,
    questions: list[dict],
) -> List[ORMGeneratedQuestion]:
    objs: List[ORMGeneratedQuestion] = []

    for q in questions:
        obj = ORMGeneratedQuestion(
            request_id=request_id,
            prompt_id=prompt_id,
            stage=stage,
            type=q.get("type"),
            difficulty=q.get("difficulty"),
            stem=q.get("stem"),
            choices=q.get("choices"),
            correct_index=q.get("correct_index"),
            correct_indices=q.get("correct_indices"),
            answer=q.get("answer"),
            rationale=q.get("rationale"),
            fact_check=_serialize_fact_check(q.get("fact_check")),
        )
        objs.append(obj)

    db.add_all(objs)
    db.commit()

    # IDs & Defaults nach dem Commit verfügbar machen
    for obj in objs:
        db.refresh(obj)

    return objs
