from sqlalchemy.orm import Session
from uuid import UUID
from typing import Awaitable, Callable, Optional

from ...models.slides_models import (
    FREETEXT_MAX_WORDS,
    FREETEXT_MIN_WORDS,
    SlidesGenerateRequest,
    SlidesGenerateResponse,
    SlideDraft,
)
from .slides_outline_service import generate_valid_slides_outline
from .slides_content_service import generate_valid_slides_content
from .slides_improve_service import generate_valid_improved_slides
from .persistence import SlidesGenerationPersistence, SqlSlidesGenerationPersistence
from .stage_runner import StageRunner
from ..llm_provider import LLMProvider
from ..llm_selection import create_provider
from ...models.generate_models import GenerateRequest
from ...core.exceptions import PromptStateError


def _slide_context(req: SlidesGenerateRequest) -> dict:
    return {
        "topic": req.topic,
        "slide_count": req.slide_count,
        "language": req.language.value,
        "context_text": req.context_text,
        "upload_context": req.upload_context,
        "content_mode": req.content_mode,
        "freetext_min_words": FREETEXT_MIN_WORDS,
        "freetext_max_words": FREETEXT_MAX_WORDS,
    }


async def generate_slides_outline(
    req: SlidesGenerateRequest,
    db: Session,
    request_id: UUID,
    *,
    custom_prompt: str | None,
    stage_runner: StageRunner | None = None,
    llm_provider: LLMProvider,
) -> list[dict]:
    return await generate_valid_slides_outline(
        db=db,
        request_id=request_id,
        language=req.language.value,
        base_context=_slide_context(req),
        expected_count=req.slide_count,
        content_mode=req.content_mode,
        custom_prompt=custom_prompt,
        stage_runner=stage_runner,
        llm_provider=llm_provider,
    )


async def generate_slides(
    req: SlidesGenerateRequest,
    db: Session,
    user_id: UUID,
    on_progress: Optional[Callable[[int, str], None]] = None,
    existing_request_id: Optional[UUID] = None,
    custom_prompts: Optional[dict[str, str]] = None,
    persistence: Optional[SlidesGenerationPersistence] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    *,
    outline: list[dict] | None = None,
    full_outline: list[dict] | None = None,
    get_earlier_slides: Callable[[list[dict]], Awaitable[list[dict]]] | None = None,
) -> SlidesGenerateResponse:
    """get_earlier_slides bekommt die Inhalte dieses Batches und liefert die Folien davor, zum Abgleich."""
    persistence = persistence or SqlSlidesGenerationPersistence()
    # Gewählter Anbieter (OpenAI oder Ollama) für alle drei Stufen.
    llm_provider = llm_provider or create_provider(req)

    base_req = GenerateRequest(
        topic=req.topic,
        language=req.language,
        count=1,
        context_text=req.context_text,
        upload_context=req.upload_context,
        upload_document_id=req.upload_document_id,
    )
    db_req = persistence.create_or_load_request(
        db,
        req=base_req,
        user_id=user_id,
        existing_request_id=existing_request_id,
        slide_count=req.slide_count,
    )

    cp = custom_prompts or {}

    if outline is None:
        outline = await generate_slides_outline(
            req, db, db_req.id,
            custom_prompt=cp.get("SLIDES_OUTLINE"),
            stage_runner=stage_runner,
            llm_provider=llm_provider,
        )
        if on_progress:
            on_progress(33, "Gliederung wird erstellt")

    content = await generate_valid_slides_content(
        db=db,
        request_id=db_req.id,
        language=req.language.value,
        outline=outline,
        full_outline=full_outline,
        base_context=_slide_context(req),
        content_mode=req.content_mode,
        max_attempts=3,
        custom_prompt=cp.get("SLIDES_CONTENT"),
        stage_runner=stage_runner,
        llm_provider=llm_provider,
    )
    if on_progress:
        on_progress(66, "Folieninhalte werden generiert")

    earlier_slides = await get_earlier_slides(content) if get_earlier_slides else []
    improve_prompt_id = None

    def record_improve_prompt(prompt_id: UUID) -> None:
        nonlocal improve_prompt_id
        improve_prompt_id = prompt_id

    improved = await generate_valid_improved_slides(
        db=db,
        request_id=db_req.id,
        language=req.language.value,
        content_slides=content,
        content_mode=req.content_mode,
        max_attempts=3,
        custom_prompt=cp.get("SLIDES_IMPROVE"),
        stage_runner=stage_runner,
        llm_provider=llm_provider,
        earlier_slides=earlier_slides,
        on_prompt_used=record_improve_prompt,
    )
    if on_progress:
        on_progress(100, "Folien werden optimiert")

    if improve_prompt_id is None:
        raise PromptStateError("No SLIDES_IMPROVE prompt ID returned for this batch")

    stored_slides = persistence.store_slides(
        db,
        request_id=db_req.id,
        prompt_id=improve_prompt_id,
        stage="SLIDES_IMPROVE",
        slides=improved,
    )

    slides = [
        SlideDraft(
            position=s.position,
            slide_type=s.slide_type,
            title=s.title,
            bullets=s.bullets or [],
            body_text=s.body_text,
            examples=s.examples or [],
            layout=s.layout,
            columns=s.columns or [],
            notes=s.notes,
        )
        for s in stored_slides
    ]

    return SlidesGenerateResponse(
        status="ok",
        request_id=db_req.id,
        slides=slides,
    )
