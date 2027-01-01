import json
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from ..json_utils import parse_json_with_formulas
from ...core.exceptions import LLMJSONError, SlidesImproveValidationError
from ..validators.slides_improve_validator import validate_slides_improve
from .slides_content_service import apply_layouts
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE, FREETEXT_MAX_WORDS, FREETEXT_MIN_WORDS


def _keep_chapter_names(improved: object, content_slides: list[dict]) -> object:
    """Agenda und Kapitelfolien nennen dieselben Namen, auch wenn die KI einen davon umformuliert."""
    if not isinstance(improved, list) or not all(isinstance(slide, dict) for slide in improved):
        return improved
    kept_fields = {"section": "title", "agenda": "bullets"}
    kept = {
        slide["position"]: {field: slide[field]}
        for slide in content_slides if (field := kept_fields.get(slide.get("layout")))
    }
    return [{**slide, **kept.get(slide.get("position"), {})} for slide in improved]


async def generate_valid_improved_slides(
    db: Session,
    request_id: UUID,
    language: str,
    content_slides: list[dict],
    max_attempts: int = 3,
    custom_prompt: Optional[str] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    content_mode: str = DEFAULT_CONTENT_MODE,
) -> list[dict]:
    runner = run_stage if stage_runner is None else stage_runner
    context = {
        "language": language,
        "slides_raw": json.dumps(content_slides, ensure_ascii=False, indent=2),
        "content_mode": content_mode,
        "freetext_min_words": FREETEXT_MIN_WORDS,
        "freetext_max_words": FREETEXT_MAX_WORDS,
    }

    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        llm_response = await runner(
            db=db,
            request_id=request_id,
            stage="SLIDES_IMPROVE",
            language=language,
            context=context,
            custom_prompt=custom_prompt,
            llm_provider=llm_provider,
        )

        try:
            improved_slides = _keep_chapter_names(parse_json_with_formulas(llm_response), content_slides)
            validate_slides_improve(improved_slides, content_slides, content_mode)
            apply_layouts(improved_slides, content_slides, language)
            return improved_slides
        except (LLMJSONError, SlidesImproveValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
