from typing import get_args

from ...core.exceptions import SlideOutlineValidationError
from ...models.slides_models import DEFAULT_CONTENT_MODE, SlideLayout

# Ab so vielen Folien verlangt die Vorlage SLIDES_OUTLINE diese Folienarten.
MIN_SLIDES_FOR_DISCUSSION = 10
MIN_SLIDES_FOR_AGENDA = 12
MIN_SLIDES_FOR_SECTIONS = 17


def validate_slide_outline(data, expected_count: int, content_mode: str = DEFAULT_CONTENT_MODE) -> None:
    if not isinstance(data, list):
        raise SlideOutlineValidationError("Outline must be a JSON array.")

    if len(data) != expected_count:
        raise SlideOutlineValidationError(
            f"Expected {expected_count} slides, got {len(data)}."
        )

    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise SlideOutlineValidationError(f"Item {i} is not an object.")

        for key in ("position", "slide_type", "title"):
            if key not in item:
                raise SlideOutlineValidationError(
                    f"Item {i} missing field '{key}'."
                )

        if not isinstance(item["title"], str) or not item["title"].strip():
            raise SlideOutlineValidationError(
                f"Item {i} has an empty or invalid title."
            )

    # erste Folie muss title sein
    if data[0]["slide_type"] != "title":
        raise SlideOutlineValidationError(
            f"First slide must have slide_type 'title', got '{data[0]['slide_type']}'."
        )

    # Letzte Folie muss closing sein
    if data[-1]["slide_type"] != "closing":
        raise SlideOutlineValidationError(
            f"Last slide must have slide_type 'closing', got '{data[-1]['slide_type']}'."
        )

    # Mittlere Folien müssen content sein
    for i, item in enumerate(data[1:-1], start=1):
        if item["slide_type"] != "content":
            raise SlideOutlineValidationError(
                f"Slide at position {i + 1} must have slide_type 'content', "
                f"got '{item['slide_type']}'."
            )

    # Eigene Prompts dürfen das Layout weglassen, Freitextfolien haben keines.
    allowed_layouts = () if content_mode == "freetext" else get_args(SlideLayout)
    for i, item in enumerate(data):
        layout = item.get("layout")
        if layout in (None, "null"):
            continue
        if item["slide_type"] != "content" or layout not in allowed_layouts:
            raise SlideOutlineValidationError(
                f"Slide at position {i + 1} has invalid layout '{layout}'. "
                f"Use null or, for content slides only, one of: {list(allowed_layouts)}."
            )

    # Positionen müssen aufsteigend und lückenlos sein
    for i, item in enumerate(data):
        expected_pos = i + 1
        if item["position"] != expected_pos:
            raise SlideOutlineValidationError(
                f"Slide {i} has position {item['position']}, expected {expected_pos}."
            )


def _find_fixed_slide_problems(layouts: list[str | None]) -> list[str]:
    count = len(layouts)
    has_agenda = count >= MIN_SLIDES_FOR_AGENDA
    case = 4 if has_agenda else 3
    expected_positions = {
        "objectives": [2],
        "agenda": [3] if has_agenda else [],
        "example": [case],
        "discussion": [count - 1] if count >= MIN_SLIDES_FOR_DISCUSSION else [],
    }
    problems = []
    for layout, expected in expected_positions.items():
        positions = [i for i, value in enumerate(layouts, start=1) if value == layout]
        if positions != expected:
            rule = f"exactly once, at position {expected[0]}" if expected else f"not at all for {count} slides"
            problems.append(f"Use layout '{layout}' {rule}; found at positions {positions}.")
    if layouts[case] != "definition":
        problems.append(
            f"Slide {case + 1} must have layout 'definition' and present the solution to the case study, "
            f"got '{layouts[case]}'."
        )
    return problems


def _find_section_problems(layouts: list[str | None]) -> list[str]:
    sections = [i for i, layout in enumerate(layouts, start=1) if layout == "section"]
    if len(layouts) < MIN_SLIDES_FOR_SECTIONS:
        return [f"Do not use layout 'section' for {len(layouts)} slides; found at positions {sections}."] if sections else []
    if len(sections) < 2:
        return [f"Put a 'section' slide before every chapter, at least 2; found {len(sections)}."]
    # layouts zählt ab 0, layouts[position] ist also die Folie nach der Kapitelfolie.
    return [
        f"The chapter at position {position} has no slides of its own."
        for position in sections if layouts[position] in ("section", "discussion", None)
    ]


def find_structure_problems(outline: list[dict], content_mode: str = DEFAULT_CONTENT_MODE) -> list[str]:
    """Prüft den Aufbau aus der Vorlage SLIDES_OUTLINE. validate_slide_outline muss schon bestanden sein."""
    titles = [slide["title"].strip().casefold() for slide in outline]
    problems = [
        f"Title '{slide['title']}' at position {i + 1} is already used by another slide."
        for i, slide in enumerate(outline) if titles[i] in titles[:i]
    ]
    if content_mode == "freetext":
        return problems
    layouts = [slide.get("layout") for slide in outline]
    # Eine angepasste Vorlage ohne Folienarten legt auch ihren Aufbau selbst fest.
    if not any(layouts):
        return problems
    return problems + _find_fixed_slide_problems(layouts) + _find_section_problems(layouts)
