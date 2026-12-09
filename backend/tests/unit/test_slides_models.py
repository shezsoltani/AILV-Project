import pytest
from pydantic import ValidationError

from app.models.slides_archive_models import DeckSlideItem, SlideUpdateItem
from app.models.slides_models import (
    DEFAULT_CONTENT_MODE,
    FREETEXT_MAX_WORDS,
    FREETEXT_MIN_WORDS,
    SlideDraft,
    SlidesGenerateRequest,
)


def test_content_mode_default_is_bullets():
    req = SlidesGenerateRequest(topic="Python Grundlagen")
    assert req.content_mode == "bullets" == DEFAULT_CONTENT_MODE


def test_content_mode_freetext_accepted():
    assert SlidesGenerateRequest(topic="Python Grundlagen", content_mode="freetext").content_mode == "freetext"


def test_content_mode_invalid_rejected():
    with pytest.raises(ValidationError):
        SlidesGenerateRequest(topic="Python Grundlagen", content_mode="markdown")


def test_freetext_word_limits_consistent():
    assert 0 < FREETEXT_MIN_WORDS < FREETEXT_MAX_WORDS


def test_slide_draft_without_body_text():
    s = SlideDraft(position=1, slide_type="content", title="T", bullets=["a"])
    assert s.body_text is None


def test_slide_draft_with_body_text():
    s = SlideDraft(position=1, slide_type="content", title="T", bullets=[], body_text="Fliesstext")
    assert s.body_text == "Fliesstext"


def test_archive_models_body_text_optional():
    assert SlideUpdateItem(position=1).body_text is None
    assert SlideUpdateItem(position=1, body_text="x").body_text == "x"
    item = DeckSlideItem(id="00000000-0000-0000-0000-000000000001", position=1, body_text="x")
    assert item.body_text == "x"