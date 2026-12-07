# backend/app/api/routes_evaluation.py
# API-Endpunkte für Test-Sets und Testfragen der Evaluierung (SCRUM-19, Epic SCRUM-72).
# Testläufe und Ergebnisse: SCRUM-73.

from typing import List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from ..core.auth_utils import get_current_user
from ..db import get_db
from ..models.evaluation_models import (
    EvaluationItemCreate,
    EvaluationItemDeleteResponse,
    EvaluationItemResponse,
    EvaluationItemUpdate,
    EvaluationRunCreate,
    EvaluationRunCreateResponse,
    EvaluationRunDetail,
    EvaluationRunListItem,
    EvaluationTestSetCreate,
    EvaluationTestSetDeleteResponse,
    EvaluationTestSetDetail,
    EvaluationTestSetImport,
    EvaluationTestSetListItem,
    EvaluationTestSetUpdate,
)
from ..models.sql_models import User
from ..services.evaluation import run_service, test_set_service
from ..services.evaluation.run_service import run_evaluation_job

router = APIRouter(prefix="/evaluation", tags=["Evaluation"])


@router.get("/test-sets", response_model=List[EvaluationTestSetListItem])
def list_test_sets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[EvaluationTestSetListItem]:
    """Eigene Test-Sets mit Anzahl der Fragen, neueste zuerst."""
    return test_set_service.list_test_sets(db, current_user.id)


@router.post(
    "/test-sets", response_model=EvaluationTestSetDetail, status_code=status.HTTP_201_CREATED
)
def create_test_set(
    payload: EvaluationTestSetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationTestSetDetail:
    """Legt ein leeres Test-Set an."""
    return test_set_service.create_test_set(db, current_user.id, payload)


# Muss vor /test-sets/{test_set_id} stehen, damit "import" nicht als ID gelesen wird.
@router.post(
    "/test-sets/import",
    response_model=EvaluationTestSetDetail,
    status_code=status.HTTP_201_CREATED,
)
def import_test_set(
    payload: EvaluationTestSetImport,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationTestSetDetail:
    """Legt ein Test-Set samt Fragen aus einer JSON-Datei an (Format SCRUM-74)."""
    return test_set_service.import_test_set(db, current_user.id, payload)


@router.get("/test-sets/{test_set_id}", response_model=EvaluationTestSetDetail)
def get_test_set(
    test_set_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationTestSetDetail:
    """Ein eigenes Test-Set mit allen Fragen."""
    return test_set_service.get_test_set(db, current_user.id, test_set_id)


@router.put("/test-sets/{test_set_id}", response_model=EvaluationTestSetDetail)
def update_test_set(
    test_set_id: UUID,
    payload: EvaluationTestSetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationTestSetDetail:
    """Benennt ein Test-Set um (optional auch Sprache und Beschreibung)."""
    return test_set_service.update_test_set(db, current_user.id, test_set_id, payload)


@router.delete("/test-sets/{test_set_id}", response_model=EvaluationTestSetDeleteResponse)
def delete_test_set(
    test_set_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationTestSetDeleteResponse:
    """Löscht ein Test-Set samt Fragen, Testläufen und Ergebnissen."""
    return test_set_service.delete_test_set(db, current_user.id, test_set_id)


@router.post(
    "/test-sets/{test_set_id}/items",
    response_model=EvaluationItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_item(
    test_set_id: UUID,
    payload: EvaluationItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationItemResponse:
    """Hängt eine Testfrage an (höchstens 100 pro Test-Set)."""
    return test_set_service.add_item(db, current_user.id, test_set_id, payload)


@router.put("/items/{item_id}", response_model=EvaluationItemResponse)
def update_item(
    item_id: UUID,
    payload: EvaluationItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationItemResponse:
    """Ändert Frage, erwartete Antwort und Kontext einer eigenen Testfrage."""
    return test_set_service.update_item(db, current_user.id, item_id, payload)


@router.delete("/items/{item_id}", response_model=EvaluationItemDeleteResponse)
def delete_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationItemDeleteResponse:
    """Löscht eine Testfrage; die übrigen rücken in der Reihenfolge nach."""
    return test_set_service.delete_item(db, current_user.id, item_id)


# ---------------------------------------------------------------------------
# Testläufe (SCRUM-73)
# ---------------------------------------------------------------------------

@router.post(
    "/test-sets/{test_set_id}/runs",
    response_model=EvaluationRunCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_run(
    test_set_id: UUID,
    payload: EvaluationRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationRunCreateResponse:
    """Startet einen Testlauf im Hintergrund. Fortschritt und Abbruch über /api/jobs/{job_id}."""
    created = run_service.start_run(db, current_user.id, test_set_id, payload)
    background_tasks.add_task(run_evaluation_job, created.job_id, created.run_id, current_user.id)
    return created


@router.get("/test-sets/{test_set_id}/runs", response_model=List[EvaluationRunListItem])
def list_runs(
    test_set_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[EvaluationRunListItem]:
    """Testläufe eines Test-Sets mit Kennzahlen (übereinstimmend, Durchschnittsscore), neueste zuerst."""
    return run_service.list_runs(db, current_user.id, test_set_id)


@router.get("/runs/{run_id}", response_model=EvaluationRunDetail)
def get_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EvaluationRunDetail:
    """Ein Testlauf mit allen Ergebnissen (nach Position der Frage)."""
    return run_service.get_run(db, current_user.id, run_id)
