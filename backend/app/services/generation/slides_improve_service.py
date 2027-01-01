import json
from collections.abc import Callable
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from ..json_utils import parse_json_with_formulas, to_json_lines
from ...core.exceptions import LLMJSONError, SlidesImproveValidationError
from ..validators.slides_improve_validator import validate_slides_improve
from .slides_content_service import apply_layouts
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE, FREETEXT_MAX_WORDS, FREETEXT_MIN_WORDS


# Steht im Code statt in der Vorlage, damit der Abgleich auch mit eigenen Prompts funktioniert.
EARLIER_SLIDES_NOTE = {
    "de": (
        "Frühere Folien derselben Einheit, nur zum Abgleich. Nicht ändern und nicht ausgeben. "
        "Wiederholt eine der Folien oben einen Punkt daraus, ersetze ihn durch einen neuen Aspekt. "
        "Widerspricht sie einer früheren Folie, löse den Widerspruch in der Folie oben auf. "
        "Die Zusammenfassung darf Früheres aufgreifen."
    ),
    "en": (
        "Earlier slides of the same unit, for comparison only. Do not change or return them. "
        "If one of the slides above repeats a point from them, replace it with a new aspect. "
        "If it contradicts an earlier slide, resolve the contradiction in the slide above. "
        "The summary may refer back to earlier points."
    ),
}


def _to_prompt_slides(content_slides: list[dict], earlier_slides: list[dict], language: str) -> str:
    slides_raw = json.dumps(content_slides, ensure_ascii=False, indent=2)
    if not earlier_slides:
        return slides_raw
    visible = [
        {key: value for key, value in slide.items() if key not in ("notes", "slide_type") and value}
        for slide in earlier_slides
    ]
    return f"{slides_raw}\n\n{EARLIER_SLIDES_NOTE[language]}\n{to_json_lines(visible)}"


def _drop_earlier_slides(improved: object, earlier_slides: list[dict]) -> object:
    """Manche Modelle geben die Folien zum Abgleich trotzdem mit aus."""
    if not isinstance(improved, list):
        return improved
    earlier_positions = [slide["position"] for slide in earlier_slides]
    return [
        slide for slide in improved
        if not isinstance(slide, dict) or slide.get("position") not in earlier_positions
    ]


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
    *,
    earlier_slides: list[dict] | None = None,
    on_prompt_used: Callable[[UUID], None] | None = None,
) -> list[dict]:
    runner = run_stage if stage_runner is None else stage_runner
    earlier_slides = earlier_slides or []
    context = {
        "language": language,
        "slides_raw": _to_prompt_slides(content_slides, earlier_slides, language),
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
            improved_slides = _drop_earlier_slides(parse_json_with_formulas(llm_response), earlier_slides)
            improved_slides = _keep_chapter_names(improved_slides, content_slides)
            validate_slides_improve(improved_slides, content_slides, content_mode)
            apply_layouts(improved_slides, content_slides, language)
            if on_prompt_used is not None:
                on_prompt_used(llm_response.prompt_id)
            return improved_slides
        except (LLMJSONError, SlidesImproveValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
