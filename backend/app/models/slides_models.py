from uuid import UUID
from pydantic import BaseModel, Field
from typing import Optional, Literal

from .generate_models import CustomPrompts, Language


ContentMode = Literal["bullets", "freetext"]
DEFAULT_CONTENT_MODE: ContentMode = "bullets"

MIN_SLIDE_COUNT = 5
MAX_SLIDE_COUNT = 50

# Darstellung einer Inhaltsfolie. Ohne Layout (Freitext, ältere Decks) stehen dort Stichpunkte oder Fließtext.
SlideLayout = Literal[
    "objectives", "agenda", "section", "bullets", "definition", "comparison", "process", "example", "question",
    "discussion", "code",
]

# Regeln des Freitext-Modus: gemeinsame Quelle fuer Prompts und Validatoren.
FREETEXT_MIN_WORDS = 40
FREETEXT_MAX_WORDS = 120


class SlidesGenerateRequest(BaseModel):
    # KI-Anbieter und Modell wie bei der Fragengenerierung (SCRUM-70).
    # Ohne Angabe bleibt alles wie bisher: OpenAI mit dem Standardmodell des Servers.
    provider: str = "openai"
    model: Optional[str] = None
    content_mode: ContentMode = Field(DEFAULT_CONTENT_MODE, description="Inhaltsmodus: 'bullets' (Standard) oder 'freetext'")
    topic: str = Field(..., min_length=3, max_length=200, description="Thema der Folien")
    slide_count: int = Field(10, ge=MIN_SLIDE_COUNT, le=MAX_SLIDE_COUNT, description="Anzahl der Folien")
    language: Language = Field(Language.de, description="Sprache (ISO-Code), z.B. 'de' oder 'en'")
    context_text: Optional[str] = None
    upload_context: Optional[str] = None
    upload_document_id: UUID | None = None
    custom_prompts: Optional[CustomPrompts] = None

class SlideOutlineItem(BaseModel):
    position: int
    slide_type: Literal["title", "content", "closing"]
    title: str

class SlideColumn(BaseModel):
    heading: str
    points: list[str] = Field(default_factory=list)

class SlideDraft(BaseModel):
    position: int
    slide_type: Literal["title", "content", "closing"]
    title: str
    bullets: list[str]
    body_text: str | None = None
    examples: list[str] = Field(default_factory=list)
    layout: SlideLayout | None = None
    columns: list[SlideColumn] = Field(default_factory=list)
    notes: str | None = None

class SlidesGenerateResponse(BaseModel):
    status: str
    request_id: UUID
    slides: list[SlideDraft] = Field(default_factory=list)