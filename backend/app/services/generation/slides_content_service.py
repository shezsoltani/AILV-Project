import json
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from ..json_utils import safe_parse_json
from ...core.exceptions import LLMJSONError, SlidesContentValidationError
from ..validators.slides_content_validator import validate_slides_content
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE


async def generate_valid_slides_content(
    db: Session,
    request_id: UUID,
    language: str,
    outline: list[dict],
    base_context: dict,
    max_attempts: int = 3,
    custom_prompt: Optional[str] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    content_mode: str = DEFAULT_CONTENT_MODE,
    *,
    full_outline: list[dict] | None = None,
) -> list[dict]:
    runner = run_stage if stage_runner is None else stage_runner
    context = dict(base_context)
    context["content_mode"] = content_mode
    context["outline_data"] = json.dumps(outline, ensure_ascii=False, indent=2)
    context["full_outline_data"] = (
        context["outline_data"] if full_outline is None
        else json.dumps(full_outline, ensure_ascii=False, indent=2)
    )

    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        llm_response = await runner(
            db=db,
            request_id=request_id,
            stage="SLIDES_CONTENT",
            language=language,
            context=context,
            custom_prompt=custom_prompt,
            llm_provider=llm_provider,
        )

        try:
            content = safe_parse_json(llm_response)
            validate_slides_content(content, outline, content_mode)
            return content

        except (LLMJSONError, SlidesContentValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
