from typing import NamedTuple

from ...core.exceptions import SlidesContentValidationError
from ...models.slides_models import (
    DEFAULT_CONTENT_MODE,
    FREETEXT_MAX_WORDS,
    FREETEXT_MIN_WORDS,
)
from ..slide_text import count_characters, count_words, split_sub_point

PLACEHOLDER_STRINGS = {"...", "placeholder", "tbd", "todo", "lorem ipsum"}

MIN_BULLET_WORDS = 3
MAX_BULLET_WORDS = 18
MAX_SUB_POINTS = 8
MAX_TEXT_WORDS = 60
MIN_OPEN_CASE_WORDS = 20
MIN_NOTES_WORDS = 20
MAX_NOTES_WORDS = 250
MAX_CODE_LINES = 15
MAX_CODE_LINE_LENGTH = 80
MAX_EXAMPLE_WORDS = 60
# Mehr passt auch in der kleinsten Schrift des PowerPoint-Exports nicht sicher über die Fußzeile.
MAX_SLIDE_CHARACTERS = 1000


class LayoutRule(NamedTuple):
    min_bullets: int
    max_bullets: int
    has_text: bool = False
    max_words: int = MAX_TEXT_WORDS


BULLET_RULES = {
    "title":   LayoutRule(1, 2),
    "content": LayoutRule(3, 7),
    "closing": LayoutRule(2, 5),
}

LAYOUT_RULES = {
    "objectives": LayoutRule(2, 5),
    "agenda":     LayoutRule(2, 8),
    "section":    LayoutRule(0, 0),
    "bullets":    LayoutRule(3, 6),
    "definition": LayoutRule(2, 4, has_text=True),
    "comparison": LayoutRule(0, 2),
    "process":    LayoutRule(3, 6),
    "example":    LayoutRule(0, 5, has_text=True, max_words=70),
    "question":   LayoutRule(0, 5, has_text=True),
    "discussion": LayoutRule(0, 0, has_text=True, max_words=120),
    "code":       LayoutRule(1, 4, has_text=True),
}


def validate_freetext_body(
    body_text: object,
    position: object,
    error_cls: type[Exception] = SlidesContentValidationError,
) -> int:
    """Prüft body_text einer Inhaltsfolie und gibt die Wortanzahl zurück."""
    if not isinstance(body_text, str) or not body_text.strip():
        raise error_cls(
            f"Content slide at position {position} needs a non-empty 'body_text' "
            f"(continuous text of {FREETEXT_MIN_WORDS}-{FREETEXT_MAX_WORDS} words) in freetext mode."
        )
    if body_text.strip().lower() in PLACEHOLDER_STRINGS:
        raise error_cls(
            f"Slide at position {position}: 'body_text' looks like a placeholder: '{body_text}'."
        )
    words = count_words(body_text)
    if words < FREETEXT_MIN_WORDS:
        raise error_cls(
            f"Slide at position {position}: 'body_text' has only {words} word(s) "
            f"(min. {FREETEXT_MIN_WORDS}). Write continuous text of "
            f"{FREETEXT_MIN_WORDS}-{FREETEXT_MAX_WORDS} words."
        )
    if words > FREETEXT_MAX_WORDS:
        raise error_cls(
            f"Slide at position {position}: 'body_text' has {words} words "
            f"(max. {FREETEXT_MAX_WORDS}). Shorten it to {FREETEXT_MIN_WORDS}-{FREETEXT_MAX_WORDS} words."
        )
    return words


def _validate_text_list(
    values: object, name: str, position: int, error_cls: type[Exception],
) -> None:
    if not isinstance(values, list):
        raise error_cls(f"Slide at position {position} has invalid '{name}' (must be array).")
    for i, value in enumerate(values):
        if not isinstance(value, str) or not value.strip():
            raise error_cls(f"Slide at position {position}: entry {i} in '{name}' is empty or invalid.")
        if value.strip().lower() in PLACEHOLDER_STRINGS:
            raise error_cls(
                f"Slide at position {position}: entry {i} in '{name}' looks like a placeholder: '{value}'."
            )


def _validate_sub_points(bullets: list[str], position: int, error_cls: type[Exception]) -> None:
    points = [split_sub_point(bullet) for bullet in bullets]
    if points and points[0][1]:
        raise error_cls(f"Slide at position {position}: the first bullet must be a main point without leading '- '.")
    if any(not text for text, _ in points):
        raise error_cls(f"Slide at position {position}: a sub-point is empty.")
    sub_points = sum(is_sub_point for _, is_sub_point in points)
    if sub_points > MAX_SUB_POINTS:
        raise error_cls(f"Slide at position {position} has {sub_points} sub-points (max. {MAX_SUB_POINTS}).")


def _validate_bullet_lengths(bullets: list[str], layout: str | None, position: int, error_cls: type[Exception]) -> None:
    points = [split_sub_point(bullet) for bullet in bullets]
    for i, (text, is_sub_point) in enumerate(points):
        introduces_sub_points = i + 1 < len(points) and points[i + 1][1]
        # Kapitelnamen, Antworten und Oberbegriffe dürfen einzelne Wörter sein.
        may_be_short = layout in ("agenda", "question") or is_sub_point or introduces_sub_points
        min_words = 1 if may_be_short else MIN_BULLET_WORDS
        words = count_words(text)
        if not min_words <= words <= MAX_BULLET_WORDS:
            raise error_cls(
                f"Slide at position {position}: bullet has {words} word(s), allowed are "
                f"{min_words}-{MAX_BULLET_WORDS}. State one point briefly and move details "
                f"into 'notes'. Got: '{text}'."
            )


def _validate_columns(columns: object, position: int, error_cls: type[Exception]) -> None:
    if not isinstance(columns, list) or not 2 <= len(columns) <= 3:
        raise error_cls(f"Comparison slide at position {position} needs 2 or 3 entries in 'columns'.")
    for column in columns:
        if not isinstance(column, dict):
            raise error_cls(f"Slide at position {position}: every entry in 'columns' must be an object.")
        _validate_text_list([column.get("heading")], "heading", position, error_cls)
        points = column.get("points")
        _validate_text_list(points, "points", position, error_cls)
        if not 2 <= len(points) <= 5:
            raise error_cls(
                f"Slide at position {position}: column '{column['heading']}' needs 2 to 5 points, got {len(points)}."
            )


def _validate_code(code: str, position: int, error_cls: type[Exception]) -> None:
    lines = code.strip("\n").split("\n")
    if "```" in code or len(lines) > MAX_CODE_LINES or max(map(len, lines)) > MAX_CODE_LINE_LENGTH:
        raise error_cls(
            f"Slide at position {position}: 'body_text' must be plain source code without ``` and with at most "
            f"{MAX_CODE_LINES} lines of {MAX_CODE_LINE_LENGTH} characters."
        )


def _validate_total_text(texts: list[str], position: int, error_cls: type[Exception]) -> None:
    characters = sum(count_characters(text) for text in texts)
    if characters > MAX_SLIDE_CHARACTERS:
        raise error_cls(
            f"Slide at position {position} has {characters} characters of text (max. {MAX_SLIDE_CHARACTERS}). "
            f"Shorten the points or move details into 'notes'."
        )


def _validate_notes(notes: object, position: int, required: bool, error_cls: type[Exception]) -> None:
    if notes is None and not required:
        return
    words = count_words(notes) if isinstance(notes, str) else 0
    if not MIN_NOTES_WORDS <= words <= MAX_NOTES_WORDS:
        raise error_cls(
            f"Slide at position {position}: 'notes' must contain speaker notes of "
            f"{MIN_NOTES_WORDS}-{MAX_NOTES_WORDS} words, got {words}."
        )


def validate_slide_fields(
    item: dict, layout: str | None, freetext: bool, error_cls: type[Exception],
) -> None:
    """Regeln für den Inhalt einer Folie, gleich für SLIDES_CONTENT und SLIDES_IMPROVE."""
    position = item["position"]
    slide_type = item["slide_type"]
    bullets = item.get("bullets", [])
    is_freetext = freetext and slide_type == "content"

    _validate_text_list(bullets, "bullets", position, error_cls)
    _validate_sub_points(bullets, position, error_cls)
    if is_freetext:
        if bullets:
            raise error_cls(
                f"Content slide at position {position} must have an empty 'bullets' "
                f"array in freetext mode; put the text into 'body_text'."
            )
        validate_freetext_body(item.get("body_text"), position, error_cls)
    else:
        rule = LAYOUT_RULES[layout] if layout else BULLET_RULES[slide_type]
        # Unterpunkte zählen für das Minimum mit, für das Maximum gilt MAX_SUB_POINTS.
        main_points = sum(not split_sub_point(bullet)[1] for bullet in bullets)
        if len(bullets) < rule.min_bullets or main_points > rule.max_bullets:
            raise error_cls(
                f"Slide at position {position} ('{layout or slide_type}') must have "
                f"{rule.min_bullets}–{rule.max_bullets} bullets, got {main_points}."
            )
        if rule.has_text:
            _validate_text_list([item.get("body_text")], "body_text", position, error_cls)
            words = count_words(item["body_text"])
            if layout == "code":
                _validate_code(item["body_text"], position, error_cls)
            elif words > rule.max_words:
                raise error_cls(
                    f"Slide at position {position}: 'body_text' has {words} words "
                    f"(max. {rule.max_words}). Move details into 'notes'."
                )

    if layout == "example" and not bullets:
        words = count_words(item["body_text"])
        if words < MIN_OPEN_CASE_WORDS:
            raise error_cls(
                f"Slide at position {position}: a case study without 'bullets' must tell the case in at least "
                f"{MIN_OPEN_CASE_WORDS} words in 'body_text', got {words}."
            )

    if layout == "comparison":
        _validate_columns(item.get("columns"), position, error_cls)

    if slide_type == "content":
        _validate_bullet_lengths(bullets, layout, position, error_cls)

    examples = item.get("examples", [])
    _validate_text_list(examples, "examples", position, error_cls)
    if slide_type != "content" and examples:
        raise error_cls(
            f"Slide at position {position} ('{slide_type}') must not contain examples. "
            f"Set 'examples' to an empty array []."
        )
    for example in examples:
        words = count_words(example)
        if words > MAX_EXAMPLE_WORDS:
            raise error_cls(f"Slide at position {position}: example has {words} words (max. {MAX_EXAMPLE_WORDS}).")

    if slide_type == "content" and not is_freetext:
        shows_body_text = layout not in (None, "code") and LAYOUT_RULES[layout].has_text
        body_texts = [item["body_text"]] if shows_body_text else []
        _validate_total_text([*body_texts, *bullets, *examples], position, error_cls)

    _validate_notes(item.get("notes"), position, layout is not None, error_cls)


def validate_slides_content(
    data: list,
    outline: list,
    content_mode: str = DEFAULT_CONTENT_MODE,
) -> None:
    freetext = content_mode == "freetext"
    if not isinstance(data, list):
        raise SlidesContentValidationError("Content must be a JSON array.")

    if len(data) != len(outline):
        raise SlidesContentValidationError(
            f"Expected {len(outline)} slides, got {len(data)}."
        )

    for i, (item, outline_item) in enumerate(zip(data, outline)):
        if not isinstance(item, dict):
            raise SlidesContentValidationError(f"Item {i} is not an object.")

        for key in ("position", "slide_type", "title"):
            if key not in item:
                raise SlidesContentValidationError(
                    f"Item {i} missing field '{key}'."
                )

        position = item["position"]
        expected_position = outline_item["position"]
        if type(position) is not int or position != expected_position:
            raise SlidesContentValidationError(
                f"Item {i} has position {position}, expected {expected_position} from outline."
            )

        if not isinstance(item["title"], str) or item["title"].strip() != outline_item["title"].strip():
            raise SlidesContentValidationError(
                f"Item at position {position} has title '{item['title']}', "
                f"expected '{outline_item['title']}' from outline."
            )

        if item["slide_type"] != outline_item["slide_type"]:
            raise SlidesContentValidationError(
                f"Item at position {position} has slide_type '{item['slide_type']}', "
                f"expected '{outline_item['slide_type']}' from outline."
            )

        layout = outline_item.get("layout")
        validate_slide_fields(item, layout, freetext, SlidesContentValidationError)
