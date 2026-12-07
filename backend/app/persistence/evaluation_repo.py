# backend/app/persistence/evaluation_repo.py
# Datenbankzugriffe für Test-Sets und Testfragen (SCRUM-19).
# Eigentum wird hier immer über user_id geprüft; fremde Daten werden wie unbekannte behandelt.

from typing import Dict, List, Optional, Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models.sql_models import EvaluationItem, EvaluationRun, EvaluationTestSet


# ---------------------------------------------------------------------------
# Test-Sets
# ---------------------------------------------------------------------------

def get_test_sets_by_user(db: Session, user_id: UUID) -> List[EvaluationTestSet]:
    return list(db.scalars(
        select(EvaluationTestSet)
        .where(EvaluationTestSet.user_id == user_id)
        .order_by(EvaluationTestSet.created_at.desc(), EvaluationTestSet.id)
    ).all())


def get_item_counts(db: Session, test_set_ids: Sequence[UUID]) -> Dict[UUID, int]:
    if not test_set_ids:
        return {}
    rows = db.execute(
        select(EvaluationItem.test_set_id, func.count(EvaluationItem.id))
        .where(EvaluationItem.test_set_id.in_(list(test_set_ids)))
        .group_by(EvaluationItem.test_set_id)
    ).all()
    return {test_set_id: count for test_set_id, count in rows}


def get_test_set_by_id_and_user(
    db: Session, test_set_id: UUID, user_id: UUID, *, for_update: bool = False
) -> Optional[EvaluationTestSet]:
    query = select(EvaluationTestSet).where(
        EvaluationTestSet.id == test_set_id,
        EvaluationTestSet.user_id == user_id,
    )
    if for_update:
        # Sperrt das Test-Set, damit parallele Anfragen die Obergrenze nicht überschreiten.
        query = query.with_for_update()
    return db.scalars(query).first()


def create_test_set(
    db: Session,
    user_id: UUID,
    name: str,
    language: str,
    description: Optional[str],
    items: Optional[List[dict]] = None,
) -> EvaluationTestSet:
    """Legt ein Test-Set samt optionaler Fragen in einer Transaktion an."""
    test_set = EvaluationTestSet(
        user_id=user_id, name=name, language=language, description=description
    )
    db.add(test_set)
    db.flush()
    for position, item in enumerate(items or [], start=1):
        db.add(EvaluationItem(
            test_set_id=test_set.id,
            position=position,
            question=item["question"],
            expected_answer=item["expected_answer"],
            context=item.get("context"),
        ))
    db.commit()
    db.refresh(test_set)
    return test_set


def update_test_set(
    db: Session,
    test_set: EvaluationTestSet,
    name: str,
    language: Optional[str] = None,
    description: Optional[str] = None,
    update_description: bool = False,
) -> EvaluationTestSet:
    test_set.name = name
    if language is not None:
        test_set.language = language
    if update_description:
        test_set.description = description
    test_set.updated_at = func.now()
    db.commit()
    db.refresh(test_set)
    return test_set


def delete_test_set(db: Session, test_set: EvaluationTestSet) -> tuple[int, int]:
    """Löscht ein Test-Set. Fragen, Läufe und Ergebnisse löscht die Datenbank mit (CASCADE).

    Gibt (gelöschte Fragen, gelöschte Läufe) zurück.
    """
    removed_items = db.scalar(
        select(func.count(EvaluationItem.id)).where(EvaluationItem.test_set_id == test_set.id)
    ) or 0
    removed_runs = db.scalar(
        select(func.count(EvaluationRun.id)).where(EvaluationRun.test_set_id == test_set.id)
    ) or 0
    db.delete(test_set)
    db.commit()
    return removed_items, removed_runs


# ---------------------------------------------------------------------------
# Testfragen
# ---------------------------------------------------------------------------

def count_items(db: Session, test_set_id: UUID) -> int:
    return db.scalar(
        select(func.count(EvaluationItem.id)).where(EvaluationItem.test_set_id == test_set_id)
    ) or 0


def get_items(db: Session, test_set_id: UUID) -> List[EvaluationItem]:
    return list(db.scalars(
        select(EvaluationItem)
        .where(EvaluationItem.test_set_id == test_set_id)
        .order_by(EvaluationItem.position, EvaluationItem.created_at)
    ).all())


def get_item_by_id_and_user(
    db: Session, item_id: UUID, user_id: UUID
) -> Optional[EvaluationItem]:
    return db.scalars(
        select(EvaluationItem)
        .join(EvaluationTestSet, EvaluationTestSet.id == EvaluationItem.test_set_id)
        .where(EvaluationItem.id == item_id, EvaluationTestSet.user_id == user_id)
    ).first()


def add_item(
    db: Session,
    test_set: EvaluationTestSet,
    question: str,
    expected_answer: str,
    context: Optional[str],
) -> EvaluationItem:
    """Hängt eine Frage am Ende an (Position = höchste Position + 1)."""
    max_position = db.scalar(
        select(func.max(EvaluationItem.position)).where(EvaluationItem.test_set_id == test_set.id)
    ) or 0
    item = EvaluationItem(
        test_set_id=test_set.id,
        position=max_position + 1,
        question=question,
        expected_answer=expected_answer,
        context=context,
    )
    db.add(item)
    test_set.updated_at = func.now()
    db.commit()
    db.refresh(item)
    return item


def update_item(
    db: Session,
    item: EvaluationItem,
    question: str,
    expected_answer: str,
    context: Optional[str],
) -> EvaluationItem:
    item.question = question
    item.expected_answer = expected_answer
    item.context = context
    item.test_set.updated_at = func.now()
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item: EvaluationItem) -> UUID:
    """Löscht eine Frage (Ergebnisse dazu per CASCADE) und schließt die Lücke in den Positionen."""
    test_set = item.test_set
    test_set_id = item.test_set_id
    removed_position = item.position
    db.delete(item)
    db.flush()
    for later in db.scalars(
        select(EvaluationItem)
        .where(
            EvaluationItem.test_set_id == test_set_id,
            EvaluationItem.position > removed_position,
        )
        .order_by(EvaluationItem.position)
    ).all():
        later.position -= 1
    test_set.updated_at = func.now()
    db.commit()
    return test_set_id
