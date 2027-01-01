from ...core.exceptions import SlidesImproveValidationError
from ...models.slides_models import DEFAULT_CONTENT_MODE
from ..slide_text import count_words
from .slides_content_validator import validate_slide_fields

FREETEXT_MIN_LENGTH_RATIO = 0.6
FREETEXT_MAX_LENGTH_RATIO = 1.4


def validate_slides_improve(
    data: list,
    content_slides: list[dict],
    content_mode: str = DEFAULT_CONTENT_MODE,
) -> None:
    freetext = content_mode == "freetext"
    if not isinstance(data, list):
        raise SlidesImproveValidationError("Improved slides must be a JSON array.")

    if len(data) != len(content_slides):
        raise SlidesImproveValidationError(
            "Improved slides must have the same number of slides as original content."
        )

    for i, (new_item, old_item) in enumerate(zip(data, content_slides)):
        if not isinstance(new_item, dict):
            raise SlidesImproveValidationError(f"Item {i} is not an object.")

        for key in ("position", "slide_type", "title"):
            if key not in new_item:
                raise SlidesImproveValidationError(
                    f"Item {i} missing field '{key}'."
                )

        if type(new_item["position"]) is not int or new_item["position"] != old_item["position"]:
            raise SlidesImproveValidationError(
                f"Item {i} changed position from {old_item.get('position')} "
                f"to {new_item['position']}."
            )

        if new_item["slide_type"] != old_item.get("slide_type"):
            raise SlidesImproveValidationError(
                f"Item {i} changed slide_type from '{old_item.get('slide_type')}' "
                f"to '{new_item['slide_type']}'."
            )

        if not isinstance(new_item["title"], str) or not new_item["title"].strip():
            raise SlidesImproveValidationError(
                f"Item {i} has invalid title (must be non-empty string)."
            )

        old_bullets = old_item.get("bullets")
        new_bullets = new_item.get("bullets", [])

        if not isinstance(old_bullets, list):
            raise SlidesImproveValidationError(
                f"Original slide at item {i} has invalid bullets."
            )

        if not isinstance(new_bullets, list):
            raise SlidesImproveValidationError(
                f"Item {i} has invalid 'bullets' (must be array)."
            )

        if abs(len(new_bullets) - len(old_bullets)) > 1:
            raise SlidesImproveValidationError(
                f"Item {i} changed bullet count too much: "
                f"{len(old_bullets)} -> {len(new_bullets)}."
            )

        layout = old_item.get("layout")
        validate_slide_fields(new_item, layout, freetext, SlidesImproveValidationError)

        if layout == "comparison" and len(new_item["columns"]) != len(old_item["columns"]):
            raise SlidesImproveValidationError(f"Item {i} changed the number of 'columns'.")

        old_body = old_item.get("body_text")
        if freetext and new_item["slide_type"] == "content" and isinstance(old_body, str):
            old_words = count_words(old_body)
            new_words = count_words(new_item["body_text"])
            if new_words < old_words * FREETEXT_MIN_LENGTH_RATIO:
                raise SlidesImproveValidationError(
                    f"Item {i}: 'body_text' was shortened too much "
                    f"({old_words} -> {new_words} words). Keep the length roughly the same."
                )
            if new_words > old_words * FREETEXT_MAX_LENGTH_RATIO:
                raise SlidesImproveValidationError(
                    f"Item {i}: 'body_text' was extended too much "
                    f"({old_words} -> {new_words} words). Keep the length roughly the same."
                )
