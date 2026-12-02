# backend\app\models\archive_models.py
# Pydantic-Modelle für das Archiv finalisierter Fragen

from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import List, Literal, Optional
from datetime import datetime

from .finalization_models import FinalQuestion
from .generate_models import FactCheckResult, GeneratedQuestion


class DuplicateOf(BaseModel):
    """Verweis auf die Quelle eines Duplikats in der Entwurfsvorschau."""
    kind: Literal["existing", "draft", "original"]
    id: UUID


# Einzelnes Archiv-Thema mit Metadaten
class ArchiveTopicResponse(BaseModel):
    request_id: UUID
    topic: str
    language: str
    question_count: int
    types: List[str] = Field(default_factory=list)  # Fragetypen (MCQ, SHORT_ANSWER, TRUE_FALSE)
    created_at: datetime
    finalized_at: datetime


# Liste aller Archiv-Themen
class ArchiveTopicsResponse(BaseModel):
    topics: List[ArchiveTopicResponse] = Field(default_factory=list)


# Alle finalisierten Fragen zu einem Archiv-Thema
class ArchiveQuestionsResponse(BaseModel):
    request_id: UUID
    topic: str
    language: str
    questions: List[GeneratedQuestion] = Field(default_factory=list)


# Models für Update-Request zum Bearbeiten archivierter Fragen
class ArchiveQuestionUpdate(BaseModel):
    id: UUID
    question: str
    difficulty: str
    choices: Optional[List[str]] = None
    correct_index: Optional[int] = None
    correct_indices: Optional[List[int]] = None
    answer: Optional[str] = None
    rationale: Optional[str] = None


class UpdateArchiveQuestionsRequest(BaseModel):
    questions: List[ArchiveQuestionUpdate] = Field(default_factory=list)

class ArchiveDeleteResponse(BaseModel):
    success: bool
    request_id: UUID
    message: str

class ArchiveDraft(GeneratedQuestion):
    """Entwurf inkl. optionaler Duplikatsmarkierung."""
    duplicate_of: Optional[DuplicateOf] = None


class ArchiveDraftsResponse(BaseModel):
    request_id: UUID
    drafts: list[ArchiveDraft]
    target_question_id: Optional[UUID] = None


class ReplaceArchiveQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generated_question_id: UUID


class ReplaceArchiveQuestionResponse(BaseModel):
    request_id: UUID
    question_id: UUID
    question: GeneratedQuestion


class ArchiveDraftSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generated_question_ids: list[UUID] = Field(min_length=1)

    @field_validator("generated_question_ids")
    @classmethod
    def unique_ids(cls, ids: list[UUID]) -> list[UUID]:
        if len(set(ids)) != len(ids):
            raise ValueError("Draft IDs must be unique.")
        return ids


class AcceptArchiveDraftsRequest(ArchiveDraftSelection):
    changes: list[FinalQuestion] = Field(default_factory=list)
    course_ids: list[UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_changes(self):
        edited_ids = {change.generated_question_id for change in self.changes}
        if len(edited_ids) != len(self.changes) or not edited_ids <= set(self.generated_question_ids):
            raise ValueError("Each change must refer to a distinct selected draft.")
        return self


class AcceptArchiveDraftsResponse(BaseModel):
    request_id: UUID
    accepted_count: int


class DiscardArchiveDraftsResponse(BaseModel):
    request_id: UUID
    discarded_count: int
