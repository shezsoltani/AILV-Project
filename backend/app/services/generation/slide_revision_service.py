import json

from sqlalchemy.orm import Session

from ...core.exceptions import LLMAPIError, LLMJSONError, SlidesContentValidationError
from ...models.slides_models import FREETEXT_MAX_WORDS, FREETEXT_MIN_WORDS, SlideDraft
from ...models.sql_models import GenerationRequest
from ..json_utils import parse_json_with_formulas, to_json_lines
from ..llm_provider import LLMProvider
from ..validators.slides_content_validator import LAYOUT_RULES, validate_slide_fields
from .slides_content_service import apply_layouts, remove_list_markers
from .stage_runner import StageRunner, run_stage

MAX_ATTEMPTS = 3
SLIDES_REVISE_STAGE = "SLIDES_REVISE"


def _to_revision(answer: object, slide: SlideDraft, freetext: bool, keep_layout: bool, language: str) -> SlideDraft:
    # Kleine Modelle packen auch eine einzelne Folie oft in ein Array.
    if isinstance(answer, list) and len(answer) == 1:
        answer = answer[0]
    if not isinstance(answer, dict):
        raise SlidesContentValidationError("Response must be a single JSON object.")

    layout = None
    if slide.slide_type == "content" and not freetext:
        layout = slide.layout if keep_layout else answer.get("layout")
        if not isinstance(layout, str) or layout not in LAYOUT_RULES:
            raise SlidesContentValidationError(f"'layout' must be one of {list(LAYOUT_RULES)}, got '{layout}'.")

    title = answer.get("title")
    if not isinstance(title, str) or not title.strip():
        raise SlidesContentValidationError("'title' must be a non-empty string.")

    revision = remove_list_markers({**answer, "position": slide.position, "slide_type": slide.slide_type})
    validate_slide_fields(revision, layout, freetext, SlidesContentValidationError)
    apply_layouts([revision], [{"layout": layout}], language)
    return SlideDraft.model_validate(revision)


async def revise_slide(
    db: Session,
    request: GenerationRequest,
    slide: SlideDraft,
    other_slides: list[dict],
    instruction: str | None,
    stage_runner: StageRunner = run_stage,
    llm_provider: LLMProvider | None = None,
) -> SlideDraft:
    freetext = slide.slide_type == "content" and slide.layout is None and bool(slide.body_text)
    keep_layout = slide.layout is not None and instruction is None
    context = {
        "topic": request.topic,
        "language": request.language,
        "context_text": request.context_text,
        "upload_context": request.upload_context,
        "instruction": instruction,
        "other_slides": to_json_lines(other_slides),
        "slide_raw": json.dumps(slide.model_dump(exclude_none=True), ensure_ascii=False),
        "slide_type": slide.slide_type,
        "layout": slide.layout,
        "content_mode": "freetext" if freetext else "bullets",
        "freetext_min_words": FREETEXT_MIN_WORDS,
        "freetext_max_words": FREETEXT_MAX_WORDS,
    }
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = await stage_runner(
                db=db, request_id=request.id, stage=SLIDES_REVISE_STAGE, language=request.language,
                context=context, llm_provider=llm_provider,
            )
            return _to_revision(parse_json_with_formulas(response), slide, freetext, keep_layout, request.language)
        except LLMAPIError as e:
            # Ohne den Rohtext des Anbieters, denn dieser Fehler geht direkt an den Browser.
            raise LLMAPIError(e.message) from e
        except (LLMJSONError, SlidesContentValidationError) as e:
            last_error = e
            context.update(previous_error=str(e), attempt=attempt)

    raise last_error
