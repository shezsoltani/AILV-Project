from typing import List
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class FinalizeSlidesRequest(BaseModel):
    request_id: UUID
    name: str = Field(..., min_length=3, description="Name des Folien-Decks")
    # Optionale LV-Auswahl (SCRUM-85). Leere Liste = keine LV / allgemein.
    course_ids: List[UUID] = Field(
        default_factory=list,
        description="IDs eigener Lehrveranstaltungen; leer = keine LV / allgemein",
    )

    @field_validator("course_ids")
    @classmethod
    def _remove_duplicate_course_ids(cls, value: List[UUID]) -> List[UUID]:
        return list(dict.fromkeys(value))


class FinalizeSlidesResponse(BaseModel):
    deck_id: UUID
    saved_slides_count: int
    course_ids: List[UUID] = Field(default_factory=list)