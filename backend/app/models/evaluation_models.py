# backend/app/models/evaluation_models.py
# Pydantic-Modelle für die Evaluierung mit Test-Sets (SCRUM-19, Epic SCRUM-72).
# Die Grenzwerte gelten für Anlegen, Ändern und Import gleichermaßen.

from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

MAX_ITEMS_PER_TEST_SET = 100
MAX_CONTEXT_LENGTH = 5000
MAX_NAME_LENGTH = 255

TestSetLanguage = Literal["de", "en"]


def _required_text(value: str, field: str) -> str:
    trimmed = (value or "").strip()
    if not trimmed:
        raise ValueError(f"{field} must not be empty or whitespace only")
    return trimmed


def _validate_name(value: str) -> str:
    trimmed = _required_text(value, "Test set name")
    if len(trimmed) > MAX_NAME_LENGTH:
        raise ValueError(f"Test set name must not exceed {MAX_NAME_LENGTH} characters")
    return trimmed


def _optional_text(value: Optional[str]) -> Optional[str]:
    # Leerer oder nur aus Leerzeichen bestehender Text gilt als "nicht angegeben".
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


# ---------------------------------------------------------------------------
# Testfragen
# ---------------------------------------------------------------------------

class EvaluationItemInput(BaseModel):
    question: str = Field(..., description="Testfrage")
    expected_answer: str = Field(..., description="Erwartete Antwort (Referenz)")
    context: Optional[str] = Field(
        None, description=f"Optionaler Kontext, höchstens {MAX_CONTEXT_LENGTH} Zeichen"
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        return _required_text(v, "Question")

    @field_validator("expected_answer")
    @classmethod
    def validate_expected_answer(cls, v: str) -> str:
        return _required_text(v, "Expected answer")

    @field_validator("context")
    @classmethod
    def validate_context(cls, v: Optional[str]) -> Optional[str]:
        trimmed = _optional_text(v)
        if trimmed is not None and len(trimmed) > MAX_CONTEXT_LENGTH:
            raise ValueError(f"Context must not exceed {MAX_CONTEXT_LENGTH} characters")
        return trimmed


class EvaluationItemCreate(EvaluationItemInput):
    pass


class EvaluationItemUpdate(EvaluationItemInput):
    pass


class EvaluationItemResponse(BaseModel):
    id: UUID
    test_set_id: UUID
    position: int
    question: str
    expected_answer: str
    context: Optional[str] = None
    created_at: datetime


class EvaluationItemDeleteResponse(BaseModel):
    success: bool
    item_id: UUID
    test_set_id: UUID


# ---------------------------------------------------------------------------
# Test-Sets
# ---------------------------------------------------------------------------

class _TestSetFields(BaseModel):
    name: str = Field(..., description="Name des Test-Sets")
    language: TestSetLanguage = Field("de", description="Sprache der Fragen: de oder en")
    description: Optional[str] = Field(None, description="Optionale Beschreibung")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _validate_name(v)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: Optional[str]) -> Optional[str]:
        return _optional_text(v)


class EvaluationTestSetCreate(_TestSetFields):
    pass


class EvaluationTestSetUpdate(BaseModel):
    """Umbenennen. language und description sind optional; fehlen sie, bleiben sie unverändert."""
    name: str = Field(..., description="Neuer Name des Test-Sets")
    language: Optional[TestSetLanguage] = None
    description: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _validate_name(v)

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: Optional[str]) -> Optional[str]:
        return _optional_text(v)


class EvaluationTestSetImport(_TestSetFields):
    """JSON-Format wie in SCRUM-74: name, language, description, items."""
    items: List[EvaluationItemInput] = Field(
        ..., min_length=1, max_length=MAX_ITEMS_PER_TEST_SET,
        description=f"1 bis {MAX_ITEMS_PER_TEST_SET} Testfragen",
    )


class EvaluationTestSetListItem(BaseModel):
    id: UUID
    name: str
    language: str
    description: Optional[str] = None
    item_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None


class EvaluationTestSetDetail(EvaluationTestSetListItem):
    items: List[EvaluationItemResponse] = Field(default_factory=list)


class EvaluationTestSetDeleteResponse(BaseModel):
    success: bool
    test_set_id: UUID
    removed_items: int
    removed_runs: int


# ---------------------------------------------------------------------------
# Testläufe und Ergebnisse (SCRUM-73)
# ---------------------------------------------------------------------------

class EvaluationRunCreate(BaseModel):
    """Start eines Testlaufs. Anbieter und Modell prüft resolve_selection wie bei Fragen und Folien."""
    provider: str = Field("openai", description="KI-Anbieter: openai oder ollama")
    model: Optional[str] = Field(None, description="Freigegebenes Modell; leer = Standardmodell des Anbieters")


class EvaluationRunCreateResponse(BaseModel):
    run_id: UUID
    job_id: UUID
    status: str
    provider: str
    model: str
    item_count: int


class EvaluationRunListItem(BaseModel):
    id: UUID
    test_set_id: UUID
    provider: str
    model: str
    status: str
    job_id: Optional[UUID] = None
    created_at: datetime
    finished_at: Optional[datetime] = None
    item_count: int = 0          # Fragen im Test-Set
    answered_count: int = 0      # Ergebnisse mit Antwort
    error_count: int = 0         # Fragen mit Fehler (keine Antwort)
    scored_count: int = 0        # Ergebnisse mit Score
    matched_count: int = 0       # übereinstimmende Antworten
    average_score: Optional[float] = None
    average_duration_ms: Optional[int] = None


class EvaluationResultItem(BaseModel):
    id: UUID
    item_id: UUID
    position: int
    question: str
    expected_answer: str
    answer: Optional[str] = None
    score: Optional[float] = None
    matched: bool = False
    duration_ms: Optional[int] = None
    error: Optional[str] = None


class EvaluationRunDetail(EvaluationRunListItem):
    test_set_name: str
    match_threshold: float
    embedding_model: str
    results: List[EvaluationResultItem] = Field(default_factory=list)
