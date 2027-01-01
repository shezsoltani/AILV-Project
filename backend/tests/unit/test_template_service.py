"""
Unit-Tests für die Template-Verarbeitung (render_template()).
Kein Datenbankzugriff, keine Netzwerkverbindung nötig.

get_template_by_stage() ist absichtlich nicht Teil dieser Tests
(wird später durch Integration Tests abgedeckt).
"""

import pytest

from app.services.templateService import fill_custom_prompt, render_template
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

from typing import get_args

from app.models.slides_models import FREETEXT_MAX_WORDS, FREETEXT_MIN_WORDS, SlideLayout

_DB_INIT = Path(__file__).resolve().parents[3] / "db-init"


def _load_templates(filename: str) -> dict:
    sql = (_DB_INIT / filename).read_text(encoding="utf-8")
    pattern = r"INSERT INTO prompt_templates \(stage, language, template\)\s*VALUES \(\s*'(\w+)',\s*'(\w+)',\s*\$\$(.*?)\$\$\s*\);"
    return {(stage, lang): tpl.lstrip("\r\n") for stage, lang, tpl in re.findall(pattern, sql, re.S)}


_SLIDES_TEMPLATES = _load_templates("03_slides_templates.sql")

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
        limits = rf"{FREETEXT_MIN_WORDS} (bis|to) {FREETEXT_MAX_WORDS}"
        assert bool(re.search(limits, text)) == (mode == "freetext")
        assert ("layout" in text) == (mode == "bullets")


@pytest.mark.parametrize("lang", ["de", "en"])
def test_slides_content_freetext_requires_empty_bullets(lang):
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_CONTENT", lang)], {**_BASE, "language": lang, "content_mode": "freetext"})
    assert '"bullets": []' in text


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("mode", ["bullets", "freetext"])
def test_slides_outline_offers_layouts_only_in_bullet_mode(lang, mode):
    context = {**_BASE, "language": lang, "content_mode": mode}
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_OUTLINE", lang)], context)
    assert ("layout" in text) == (mode == "bullets")


@pytest.mark.parametrize("lang", ["de", "en"])
def test_bullet_mode_prompts_describe_every_layout(lang):
    context = {**_BASE, "language": lang, "content_mode": "bullets"}
    for stage in ("SLIDES_OUTLINE", "SLIDES_CONTENT"):
        text = render_template(_SLIDES_TEMPLATES[(stage, lang)], context)
        # Auswahlfragen gibt es nur noch in älteren Decks.
        assert [layout for layout in get_args(SlideLayout) if f'- "{layout}":' not in text] == ["question"]


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize("layout", ["question", "discussion"])
def test_slides_revise_explains_choice_questions_only_for_existing_ones(lang, layout):
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_REVISE", lang)], {
        **_BASE, "language": lang, "content_mode": "bullets", "slide_type": "content", "layout": layout,
        "instruction": None, "slide_raw": "{}", "other_slides": "[]",
    })
    assert ('- "question":' in text) == (layout == "question")


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize(("slide_count", "unused_layouts"), [(11, 2), (12, 1), (16, 1), (17, 0)])
def test_slides_outline_plans_agenda_and_chapters_only_for_larger_decks(lang, slide_count, unused_layouts):
    context = {**_BASE, "language": lang, "content_mode": "bullets", "slide_count": slide_count}
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_OUTLINE", lang)], context)
    unused = "Bei diesem Umfang nicht verwenden" if lang == "de" else "Do not use for this number of slides"
    assert text.count(unused) == unused_layouts


@pytest.mark.parametrize("lang", ["de", "en"])
def test_slides_outline_uses_notes_and_materials(lang):
    context = {**_BASE, "language": lang, "content_mode": "bullets", "context_text": "Nur Grundlagen", "upload_context": "ATP speichert Energie."}
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_OUTLINE", lang)], context)
    assert "Nur Grundlagen" in text
    assert "ATP speichert Energie." in text


@pytest.mark.parametrize("lang", ["de", "en"])
@pytest.mark.parametrize(("slide_type", "layout", "mode"), [
    ("content", "process", "bullets"), ("content", None, "bullets"), ("content", None, "freetext"), ("title", None, "bullets"),
])
@pytest.mark.parametrize("instruction", [None, "Bitte kürzer"])
def test_slides_revise_template_renders_note_slide_and_neighbours(lang, slide_type, layout, mode, instruction):
    text = render_template(_SLIDES_TEMPLATES[("SLIDES_REVISE", lang)], {
        **_BASE, "language": lang, "content_mode": mode, "slide_type": slide_type, "layout": layout,
        "instruction": instruction, "slide_raw": '{"title": "Indizes"}', "other_slides": '{"title": "B-Bäume"}',
    })
    assert '{"title": "Indizes"}' in text
    assert '{"title": "B-Bäume"}' in text
    assert ("Bitte kürzer" in text) == (instruction is not None)
    assert ('"process"' in text) == (mode == "bullets")


def test_custom_prompt_without_content_mode_still_renders():
    ctx = {**_BASE, "content_mode": "bullets"}
    assert fill_custom_prompt("Thema {{ topic }}: {{ outline_data }}", ctx) == "Thema Photosynthese: []"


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


def test_custom_prompt_replaces_placeholders_with_and_without_spaces():
    result = fill_custom_prompt("{{topic}} / {{ count }}", {"topic": "Netze", "count": 3})
    assert result == "Netze / 3"


def test_custom_prompt_replaces_missing_material_with_empty_text():
    assert fill_custom_prompt("[{{ context_text }}]", {"context_text": None}) == "[]"


@pytest.mark.parametrize("text", [
    "{{ topic.upper() }}",
    "{{ topic | upper }}",
    "{% for i in range(3) %}x{% endfor %}",
    "{# Kommentar #}",
    r"\frac{{a}}{{b}} und {{unbekannt}}",
    "{% if offen",
])
def test_custom_prompt_keeps_everything_else_as_text(text):
    assert fill_custom_prompt(text, {"topic": "Netze"}) == text


def test_custom_prompt_does_not_fill_placeholders_inside_values():
    context = {"topic": "{{ language }}", "language": "de"}
    assert fill_custom_prompt("{{ topic }}", context) == "{{ language }}"


# --- Fragen-Templates aus db-init/02_questions_templates.sql ------------------------------

_QUESTIONS_TEMPLATES = _load_templates("02_questions_templates.sql")


@pytest.mark.parametrize("lang", ["de", "en"])
def test_skeleton_template_names_the_exact_number_per_difficulty(lang):
    prompt = render_template(_QUESTIONS_TEMPLATES[("SKELETON", lang)], {
        "topic": "Photosynthese", "count": 30, "types": ["SCQ"], "language": lang,
        "difficulty_distribution": {"easy": 40, "medium": 40, "hard": 20},
        "difficulty_counts": "12 easy, 12 medium, 6 hard",
    })
    assert "12 easy, 12 medium, 6 hard" in prompt


@pytest.mark.parametrize(("lang", "heading"), [("de", "=== UNTERLAGEN (BEGINN) ==="), ("en", "=== MATERIALS (BEGIN) ===")])
@pytest.mark.parametrize("materials", [
    {"context_text": None, "upload_context": None},
    {"context_text": "ATP speichert Energie.", "upload_context": None},
    {"context_text": None, "upload_context": "ATP speichert Energie."},
])
def test_replacement_template_shows_questions_and_only_existing_materials(lang, heading, materials):
    questions = '[{"number": 1, "type": "{{ topic }}"}]'
    prompt = render_template(
        _QUESTIONS_TEMPLATES[("REPLACE_DUPLICATES", lang)],
        {"topic": "Photosynthese", "language": lang, "questions_raw": questions, "covered_knowledge": "- Ort", **materials},
    )
    assert questions in prompt
    assert "- Ort" in prompt
    assert (heading in prompt) == any(materials.values())
    assert ("ATP speichert Energie." in prompt) == any(materials.values())


@pytest.mark.parametrize(("lang", "note", "heading"), [
    ("de", "=== ANMERKUNG DER LEHRPERSON (BEGINN) ===", "=== UNTERLAGEN (BEGINN) ==="),
    ("en", "=== TEACHER'S NOTE (BEGIN) ===", "=== MATERIALS (BEGIN) ==="),
])
@pytest.mark.parametrize("instruction", [None, "Nutze {{ topic }} nicht"])
@pytest.mark.parametrize("context_text", [None, "ATP speichert Energie."])
def test_revision_template_shows_only_existing_note_and_materials(lang, note, heading, instruction, context_text):
    questions = '{"number": 1, "stem": "Was ist ATP?"}'
    prompt = render_template(_QUESTIONS_TEMPLATES[("REVISE", lang)], {
        "topic": "Photosynthese", "language": lang, "questions_raw": questions, "other_questions": "- Was ist NADPH?",
        "instruction": instruction, "context_text": context_text, "upload_context": None,
    })
    assert questions in prompt
    assert "- Was ist NADPH?" in prompt
    assert (note in prompt) == ("Nutze {{ topic }} nicht" in prompt) == (instruction is not None)
    assert (heading in prompt) == (context_text is not None)
