from typing import Optional
from sqlalchemy.orm import Session
from uuid import UUID

from ..json_utils import safe_parse_json
from ...core.exceptions import LLMJSONError, SlideOutlineValidationError
from ..validators.slides_outline_validator import validate_slide_outline
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE

# Steht auch in der Vorlage SLIDES_OUTLINE, bei langen Decks hält sich die KI aber nicht daran.
SLIDES_PER_EXAMPLE = 7


def _limit_examples(outline: list[dict]) -> None:
    planned = [slide for slide in outline if slide.get("example") not in (None, "", "null")]
    for slide in planned[max(1, len(outline) // SLIDES_PER_EXAMPLE):]:
        slide["example"] = None


async def generate_valid_slides_outline(
    db: Session,
    request_id: UUID,
    language: str,
    base_context: dict,
    expected_count: int,
    max_attempts: int = 3,
    custom_prompt: Optional[str] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    content_mode: str = DEFAULT_CONTENT_MODE,
) -> list[dict]:
    runner = run_stage if stage_runner is None else stage_runner
    context = dict(base_context)
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        llm_response = await runner(
            db=db,
            request_id=request_id,
            stage="SLIDES_OUTLINE",
            language=language,
            context=context,
            custom_prompt=custom_prompt,
            llm_provider=llm_provider,
        )

        try:
            outline = safe_parse_json(llm_response)
            validate_slide_outline(outline, expected_count, content_mode)
            # Die KI schreibt null gelegentlich als Text.
            for slide in outline:
                if slide.get("layout") == "null":
                    slide["layout"] = None
            if custom_prompt is None:
                _limit_examples(outline)
            return outline

        except (LLMJSONError, SlideOutlineValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
