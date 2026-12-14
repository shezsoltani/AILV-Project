"""
Unit-Tests für die Template-Verarbeitung (render_template()).
Kein Datenbankzugriff, keine Netzwerkverbindung nötig.

get_template_by_stage() ist absichtlich nicht Teil dieser Tests
(wird später durch Integration Tests abgedeckt).
"""

import pytest

from app.services.templateService import render_template
from app.core.exceptions import TemplateRenderError


class TestRenderTemplateSuccess:

    def test_render_with_full_context(self):
        result = render_template(
            "Hallo {{ name }}, dein Thema ist {{ topic }}.",
            {"name": "Anna", "topic": "Mathematik"},
        )
        assert result == "Hallo Anna, dein Thema ist Mathematik."

    def test_render_multiple_placeholders(self):
        result = render_template(
            "{{ a }}-{{ b }}-{{ c }}",
            {"a": "1", "b": "2", "c": "3"},
        )
        assert result == "1-2-3"

    def test_render_ignores_unused_context_values(self):
        result = render_template(
            "Thema: {{ topic }}",
            {"topic": "Physik", "unused": "wird ignoriert"},
        )
        assert result == "Thema: Physik"


class TestRenderTemplateMissingContext:

    def test_missing_context_value_raises_template_render_error(self):
        with pytest.raises(TemplateRenderError):
            render_template("Hallo {{ name }}", {})

    def test_missing_context_value_error_mentions_variable(self):
        with pytest.raises(TemplateRenderError) as exc:
            render_template("Hallo {{ name }}", {})
        assert "name" in exc.value.detail

    def test_partial_context_missing_one_value_raises(self):
        with pytest.raises(TemplateRenderError):
            render_template("{{ a }}-{{ b }}", {"a": "1"})


class TestRenderTemplateInvalidSyntax:

    def test_invalid_jinja_syntax_raises_template_render_error(self):
        with pytest.raises(TemplateRenderError):
            render_template("{% if missing_endif %}Text", {})

    def test_unclosed_expression_raises_template_render_error(self):
        with pytest.raises(TemplateRenderError):
            render_template("{{ unclosed", {})

    def test_syntax_error_is_exactly_template_render_error_type(self):
        with pytest.raises(TemplateRenderError) as exc:
            render_template("{% for x in items %}", {})
        assert isinstance(exc.value, TemplateRenderError)


class TestRenderTemplateEmpty:

    def test_empty_template_renders_empty_string(self):
        result = render_template("", {"irrelevant": "wert"})
        assert result == ""

    def test_empty_context_without_placeholders_renders_unchanged(self):
        result = render_template("Statischer Text ohne Platzhalter.", {})
        assert result == "Statischer Text ohne Platzhalter."


class TestRenderTemplateSpecialContent:

    def test_special_characters_are_rendered_unescaped(self):
        result = render_template(
            "Preis: {{ price }} € – 100% sicher? <b>&wichtig</b>",
            {"price": "9,99"},
        )
        assert result == "Preis: 9,99 € – 100% sicher? <b>&wichtig</b>"

    def test_multiline_template_preserves_line_breaks(self):
        template = "Zeile 1: {{ a }}\nZeile 2: {{ b }}\nZeile 3: Ende"
        result = render_template(template, {"a": "Eins", "b": "Zwei"})
        assert result == "Zeile 1: Eins\nZeile 2: Zwei\nZeile 3: Ende"

    def test_multiline_context_value_preserves_line_breaks(self):
        context_value = "Erste Zeile\nZweite Zeile"
        result = render_template("Kontext:\n{{ text }}", {"text": context_value})
        assert result == "Kontext:\nErste Zeile\nZweite Zeile"


# --- Freitext-Modus: Slides-Templates aus db-init/03_slides_templates.sql -----------------

import re
from pathlib import Path

from app.models.slides_models import FREETEXT_MAX_WORDS, FREETEXT_MIN_WORDS

_SLIDES_SQL = Path(__file__).resolve().parents[3] / "db-init" / "03_slides_templates.sql"


def _load_slides_templates() -> dict:
    sql = _SLIDES_SQL.read_text(encoding="utf-8")
    pattern = r"INSERT INTO prompt_templates \(stage, language, template\)\s*VALUES \(\s*'(\w+)',\s*'(\w+)',\s*\$\$(.*?)\$\$\s*\);"
    return {(stage, lang): tpl.lstrip("\r\n") for stage, lang, tpl in re.findall(pattern, sql, re.S)}


_SLIDES_TEMPLATES = _load_slides_templates()

_BASE = {
    "topic": "Photosynthese",
    "slide_count": 6,
    "language": "de",
    "context_text": None,
    "upload_context": None,
    "outline_data": "[]",
    "slides_raw": "[]",
    "freetext_min_words": FREETEXT_MIN_WORDS,
    "freetext_max_words": FREETEXT_MAX_WORDS,
}


@pytest.mark.parametrize("stage", ["SLIDES_CONTENT", "SLIDES_IMPROVE"])
@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("mode", ["bullets", "freetext"])
class TestSlidesTemplatesContentMode:

    def test_renders_without_error(self, stage, lang, mode):
        render_template(_SLIDES_TEMPLATES[(stage, lang)], {**_BASE, "language": lang, "content_mode": mode})

    def test_freetext_instructions_only_in_freetext_mode(self, stage, lang, mode):
        text = render_template(_SLIDES_TEMPLATES[(stage, lang)], {**_BASE, "language": lang, "content_mode": mode})
        if mode == "freetext":
            assert "body_text" in text
            assert str(FREETEXT_MIN_WORDS) in text and str(FREETEXT_MAX_WORDS) in text
        else:
            assert "body_text" not in text


@pytest.mark.parametrize("lang", ["de", "en"])
def test_slides_content_freetext_requires_empty_bullets(lang):
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_CONTENT", lang)], {**_BASE, "language": lang, "content_mode": "freetext"})
    assert '"bullets": []' in text


@pytest.mark.parametrize("lang", ["de", "en"])
def test_slides_outline_has_no_content_mode(lang):
    assert "content_mode" not in _SLIDES_TEMPLATES[("SLIDES_OUTLINE", lang)]


def test_custom_prompt_without_content_mode_still_renders():
    ctx = {**_BASE, "content_mode": "bullets"}
    assert render_template("Thema {{ topic }}: {{ outline_data }}", ctx) == "Thema Photosynthese: []"


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("mode", ["bullets", "freetext"])
def test_slides_content_template_distinguishes_full_outline_and_excerpt(lang, mode):
    context = {
        **_BASE,
        "language": lang,
        "content_mode": mode,
        "full_outline_data": '[{"position": 1}, {"position": 11}]',
        "outline_data": '[{"position": 11}]',
    }
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_CONTENT", lang)], context)
    instruction = (
        "Erzeuge ausschließlich die Folien aus diesem Ausschnitt" if lang == "de"
        else "Generate only the slides in this excerpt"
    )
    assert text.index(context["full_outline_data"]) < text.index(context["outline_data"])
    assert instruction in text
    assert ("body_text" in text) == (mode == "freetext")
