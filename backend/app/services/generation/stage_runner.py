from typing import Optional, Protocol
from sqlalchemy.orm import Session
from uuid import UUID
from ...core.exceptions import LLMAPIError
from ..templateService import get_template_by_stage, render_template
from ..llm_provider import LLMProvider
from ...persistence.prompt_repo import insert_prompt_entry
from ..validators.custom_prompt_validator import validate_custom_prompt


class StageResponse(str):
    """Raw LLM text with the ID of the prompt that produced it."""

    prompt_id: UUID

    def __new__(cls, text: str, prompt_id: UUID) -> "StageResponse":
        response = super().__new__(cls, text)
        response.prompt_id = prompt_id
        return response


class StageRunner(Protocol):
    """Async boundary shared by production generation and test doubles."""

    async def __call__(
        self,
        db: Session,
        request_id: UUID,
        stage: str,
        language: str,
        context: dict,
        custom_prompt: Optional[str] = None,
        llm_provider: Optional[LLMProvider] = None,
    ) -> str: ...


async def run_stage(
    db: Session,
    request_id: UUID,
    stage: str,
    language: str,
    context: dict,
    custom_prompt: Optional[str] = None,
    llm_provider: Optional[LLMProvider] = None,
) -> StageResponse:
    if custom_prompt is not None:
        validate_custom_prompt(stage, custom_prompt)
        template_text = custom_prompt
    else:
        template_text = get_template_by_stage(db, stage, language)
    prompt = render_template(template_text, context)

    prompt_entry = insert_prompt_entry(
        db=db,
        request_id=request_id,
        stage=stage,
        prompt_text=prompt,
    )
    prompt_id = prompt_entry.id

    try:
        # Load production settings only when the real runner is used.
        from ..llm_client import get_default_llm_provider

        provider = llm_provider or get_default_llm_provider()
        response = await provider.complete(prompt)
    except LLMAPIError:
        prompt_entry.response_text = "ERROR during LLM call"
        db.commit()
        raise

    prompt_entry.response_text = response
    db.commit()

    return StageResponse(response, prompt_id)
