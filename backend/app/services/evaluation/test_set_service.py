# backend/app/services/evaluation/test_set_service.py
# Test-Sets und Testfragen verwalten (SCRUM-19, Epic SCRUM-72).
# Nur eigene Daten: unbekannte und fremde IDs ergeben einheitlich 404.

from typing import List
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ...models.evaluation_models import (
    MAX_ITEMS_PER_TEST_SET,
    EvaluationItemCreate,
    EvaluationItemDeleteResponse,
    EvaluationItemResponse,
    EvaluationItemUpdate,
    EvaluationTestSetCreate,
    EvaluationTestSetDeleteResponse,
    EvaluationTestSetDetail,
    EvaluationTestSetImport,
    EvaluationTestSetListItem,
    EvaluationTestSetUpdate,
)
from ...models.sql_models import EvaluationItem, EvaluationTestSet
from ...persistence import evaluation_repo

TEST_SET_NOT_FOUND = "Test set not found"
ITEM_NOT_FOUND = "Evaluation item not found"


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def _to_item(item: EvaluationItem) -> EvaluationItemResponse:
    return EvaluationItemResponse(
        id=item.id,
        test_set_id=item.test_set_id,
        position=item.position,
        question=item.question,
        expected_answer=item.expected_answer,
        context=item.context,
        created_at=item.created_at,
    )


def _to_list_item(test_set: EvaluationTestSet, item_count: int) -> EvaluationTestSetListItem:
    return EvaluationTestSetListItem(
        id=test_set.id,
        name=test_set.name,
        language=test_set.language,
        description=test_set.description,
        item_count=item_count,
        created_at=test_set.created_at,
        updated_at=test_set.updated_at,
    )


def _to_detail(db: Session, test_set: EvaluationTestSet) -> EvaluationTestSetDetail:
    items = evaluation_repo.get_items(db, test_set.id)
    return EvaluationTestSetDetail(
        **_to_list_item(test_set, len(items)).model_dump(),
        items=[_to_item(item) for item in items],
    )


def _get_own_test_set(
    db: Session, user_id: UUID, test_set_id: UUID, *, for_update: bool = False
) -> EvaluationTestSet:
    test_set = evaluation_repo.get_test_set_by_id_and_user(
        db, test_set_id, user_id, for_update=for_update
    )
    if not test_set:
        raise _not_found(TEST_SET_NOT_FOUND)
    return test_set


def _get_own_item(db: Session, user_id: UUID, item_id: UUID) -> EvaluationItem:
    item = evaluation_repo.get_item_by_id_and_user(db, item_id, user_id)
    if not item:
        raise _not_found(ITEM_NOT_FOUND)
    return item


# ---------------------------------------------------------------------------
# Test-Sets
# ---------------------------------------------------------------------------

def list_test_sets(db: Session, user_id: UUID) -> List[EvaluationTestSetListItem]:
    test_sets = evaluation_repo.get_test_sets_by_user(db, user_id)
    counts = evaluation_repo.get_item_counts(db, [ts.id for ts in test_sets])
    return [_to_list_item(ts, counts.get(ts.id, 0)) for ts in test_sets]


def create_test_set(
    db: Session, user_id: UUID, payload: EvaluationTestSetCreate
) -> EvaluationTestSetDetail:
    test_set = evaluation_repo.create_test_set(
        db, user_id, payload.name, payload.language, payload.description
    )
    return _to_detail(db, test_set)


def import_test_set(
    db: Session, user_id: UUID, payload: EvaluationTestSetImport
) -> EvaluationTestSetDetail:
    """Legt ein Test-Set samt Fragen an (Format SCRUM-74). Alles oder nichts."""
    test_set = evaluation_repo.create_test_set(
        db,
        user_id,
        payload.name,
        payload.language,
        payload.description,
        items=[item.model_dump() for item in payload.items],
    )
    return _to_detail(db, test_set)


def get_test_set(db: Session, user_id: UUID, test_set_id: UUID) -> EvaluationTestSetDetail:
    return _to_detail(db, _get_own_test_set(db, user_id, test_set_id))


def update_test_set(
    db: Session, user_id: UUID, test_set_id: UUID, payload: EvaluationTestSetUpdate
) -> EvaluationTestSetDetail:
    test_set = _get_own_test_set(db, user_id, test_set_id)
    test_set = evaluation_repo.update_test_set(
        db,
        test_set,
        payload.name,
        language=payload.language,
        description=payload.description,
        # Nur ändern, wenn das Feld mitgeschickt wurde (auch null = Beschreibung entfernen).
        update_description="description" in payload.model_fields_set,
    )
    return _to_detail(db, test_set)


def delete_test_set(
    db: Session, user_id: UUID, test_set_id: UUID
) -> EvaluationTestSetDeleteResponse:
    test_set = _get_own_test_set(db, user_id, test_set_id)
    removed_items, removed_runs = evaluation_repo.delete_test_set(db, test_set)
    return EvaluationTestSetDeleteResponse(
        success=True,
        test_set_id=test_set_id,
        removed_items=removed_items,
        removed_runs=removed_runs,
    )


# ---------------------------------------------------------------------------
# Testfragen
# ---------------------------------------------------------------------------

def add_item(
    db: Session, user_id: UUID, test_set_id: UUID, payload: EvaluationItemCreate
) -> EvaluationItemResponse:
    test_set = _get_own_test_set(db, user_id, test_set_id, for_update=True)
    if evaluation_repo.count_items(db, test_set.id) >= MAX_ITEMS_PER_TEST_SET:
        db.rollback()  # Sperre sofort freigeben
        raise HTTPException(
            status_code=422,  # Grenze überschritten (wie ungültige Eingabe)
            detail=f"A test set can contain at most {MAX_ITEMS_PER_TEST_SET} items",
        )
    item = evaluation_repo.add_item(
        db, test_set, payload.question, payload.expected_answer, payload.context
    )
    return _to_item(item)


def update_item(
    db: Session, user_id: UUID, item_id: UUID, payload: EvaluationItemUpdate
) -> EvaluationItemResponse:
    item = _get_own_item(db, user_id, item_id)
    item = evaluation_repo.update_item(
        db, item, payload.question, payload.expected_answer, payload.context
    )
    return _to_item(item)


def delete_item(db: Session, user_id: UUID, item_id: UUID) -> EvaluationItemDeleteResponse:
    item = _get_own_item(db, user_id, item_id)
    test_set_id = evaluation_repo.delete_item(db, item)
    return EvaluationItemDeleteResponse(success=True, item_id=item_id, test_set_id=test_set_id)
