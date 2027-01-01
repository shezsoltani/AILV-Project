import json
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session

from ..json_utils import parse_json_with_formulas
from ...core.exceptions import LLMJSONError, SlidesContentValidationError
from ..slide_text import split_sub_point
from ..validators.slides_content_validator import LAYOUT_RULES, validate_slides_content
from .stage_runner import StageRunner, run_stage
from ..llm_provider import LLMProvider
from ...models.slides_models import DEFAULT_CONTENT_MODE


# Bei Fragen und Diskussionen würde ein Beispiel die Lösung verraten, die übrigen haben keinen Platz dafür oder sind selbst eines.
LAYOUTS_WITHOUT_EXAMPLES = ("objectives", "agenda", "section", "example", "question", "discussion", "code")

TITLE_LABELS = {
    "de": {"example": "Fallbeispiel", "discussion": "Teamdiskussion"},
    "en": {"example": "Case Study", "discussion": "Team Discussion"},
}


def _has_planned_example(source_slide: dict) -> bool:
    # Gliederungen nennen "example", fertige Folien "examples". Eigene Prompts dürfen beides weglassen.
    planned = source_slide.get("example", source_slide.get("examples", True))
    return bool(planned) and planned != "null"


def apply_layouts(slides: list[dict], source: list[dict], language: str) -> None:
    """Das Layout steht seit der Gliederung fest; Felder, die es nicht anzeigt, fallen weg."""
    for slide, source_slide in zip(slides, source):
        slide.setdefault("bullets", [])
        slide.pop("layout", None)
        layout = source_slide.get("layout")
        if layout is not None:
            slide["layout"] = layout
        label = TITLE_LABELS[language].get(layout)
        if label and not slide["title"].startswith(label):
            slide["title"] = f"{label}: {slide['title']}"
        if layout != "comparison":
            slide.pop("columns", None)
        if layout in LAYOUTS_WITHOUT_EXAMPLES or not _has_planned_example(source_slide):
            slide["examples"] = []
        elif len(slide.get("examples") or []) > 1:
            # Kleine Modelle verteilen die Sätze eines Beispiels auf mehrere Einträge.
            slide["examples"] = [" ".join(slide["examples"])]
        shows_text = layout is None or LAYOUT_RULES[layout].has_text
        if not shows_text or not slide.get("body_text"):
            slide.pop("body_text", None)


def remove_list_markers(slide: dict) -> dict:
    """Steht "- " vor jedem Punkt, meint die KI eine normale Aufzählung und keine Unterpunkte."""
    bullets = slide.get("bullets")
    if not isinstance(bullets, list) or not all(isinstance(bullet, str) for bullet in bullets):
        return slide
    points = [split_sub_point(bullet) for bullet in bullets]
    if not all(is_sub_point for _, is_sub_point in points):
        return slide
    return {**slide, "bullets": [text for text, _ in points]}


def _align_with_outline(content: object, outline: list[dict]) -> object:
    """Modelle liefern manchmal auch Folien anderer Batches oder formulieren Titel um. Die Gliederung gilt."""
    if not isinstance(content, list) or not all(isinstance(slide, dict) for slide in content):
        return content
    titles = [(item["position"], item["title"]) for item in outline]
    return [
        remove_list_markers({**slide, "title": title})
        for slide in content for position, title in titles
        if slide.get("position") == position
    ]


def _fill_agenda(content: object, outline: list[dict]) -> object:
    """Gibt es Kapitelfolien, nennt die Agenda genau deren Titel."""
    chapters = [slide["title"] for slide in outline if slide.get("layout") == "section"]
    agenda_positions = [slide["position"] for slide in outline if slide.get("layout") == "agenda"]
    rule = LAYOUT_RULES["agenda"]
    is_slide_list = isinstance(content, list) and all(isinstance(slide, dict) for slide in content)
    if not is_slide_list or not rule.min_bullets <= len(chapters) <= rule.max_bullets:
        return content
    return [
        {**slide, "bullets": chapters} if slide.get("position") in agenda_positions else slide
        for slide in content
    ]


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
            content = _align_with_outline(parse_json_with_formulas(llm_response), outline)
            content = _fill_agenda(content, full_outline or outline)
            validate_slides_content(content, outline, content_mode)
            apply_layouts(content, outline, language)
            return content

        except (LLMJSONError, SlidesContentValidationError) as e:
            last_error = e
            context["previous_error"] = str(e)
            context["attempt"] = attempt

    raise last_error
