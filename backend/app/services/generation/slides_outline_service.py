import logging
from typing import Optional
from sqlalchemy.orm import Session
from uuid import UUID

from ..json_utils import safe_parse_json
from ...core.exceptions import LLMJSONError, SlideOutlineValidationError
from ..validators.slides_outline_validator import find_structure_problems, validate_slide_outline
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE

logger = logging.getLogger(__name__)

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
    usable_outlines: list[tuple[int, list[dict]]] = []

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
            # Eigene Prompts dürfen den Aufbau frei wählen.
            if custom_prompt is not None:
                return outline
            _limit_examples(outline)
            problems = find_structure_problems(outline, content_mode)
            if not problems:
                return outline
            usable_outlines.append((len(problems), outline))
            raise SlideOutlineValidationError(" ".join(problems))

        except (LLMJSONError, SlideOutlineValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    # Am Aufbau allein soll kein Auftrag scheitern. Dann gilt die Gliederung mit den wenigsten Fehlern.
    if usable_outlines:
        problem_count, outline = min(usable_outlines, key=lambda usable: usable[0])
        logger.warning("Request %s: outline used with %s structure problem(s)", request_id, problem_count)
        return outline

    raise last_error
