from collections.abc import Callable
from ..llm_provider import LLMProvider
from typing import Optional
from sqlalchemy.orm import Session
from uuid import UUID
import json
from ..json_utils import safe_parse_json
from ...core.exceptions import LLMJSONError, ImproveValidationError
from ..validators.improve_validator import validate_improve
from .stage_runner import StageResponse, StageRunner, run_stage

async def generate_valid_improved_content(
    db: Session,
    request_id: UUID,
    language: str,
    original_questions: list[dict],
    max_attempts: int = 3,
    custom_prompt: Optional[str] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    *,
    on_prompt_used: Callable[[UUID], None] | None = None,
) -> list[dict]:
    runner = run_stage if stage_runner is None else stage_runner
    context = {
        "questions_raw": json.dumps(original_questions, ensure_ascii=False, indent=2)
    }

    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        llm_response = await runner(
            db=db,
            request_id=request_id,
            stage="IMPROVE",
            language=language,
            context=context,
            custom_prompt=custom_prompt,
            llm_provider=llm_provider,
        )

        try:
            improved = safe_parse_json(llm_response)
            validate_improve(improved, original_questions)
            if on_prompt_used is not None and isinstance(llm_response, StageResponse):
                on_prompt_used(llm_response.prompt_id)
            return improved

        except (LLMJSONError, ImproveValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
