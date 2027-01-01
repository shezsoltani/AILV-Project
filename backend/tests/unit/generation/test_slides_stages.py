"""Slide-stage validation and retries, using real validators and no I/O."""

import json
import socket
from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

import psycopg2
import pytest

from app.core.exceptions import (
    LLMJSONError,
    SlideOutlineValidationError,
    SlidesContentValidationError,
    SlidesImproveValidationError,
)
from app.services.generation import (
    slides_content_service,
    slides_improve_service,
    slides_outline_service,
    stage_runner,
)
from fakes.fake_stage_runner import FakeStageRunner


@dataclass
class SlideStage:
    name: str
    generate: Callable
    arguments: dict
    valid: list[dict]
    invalid: list[dict]
    validation_error: type[Exception]
    validation_message: str

    async def run(self, runner, max_attempts=3):
        return await self.generate(
            db=None,
            request_id=uuid4(),
            language="de",
            stage_runner=runner,
            max_attempts=max_attempts,
            **self.arguments,
        )


async def test_outline_treats_null_as_text_like_a_missing_layout():
    outline = [
        {"position": 1, "slide_type": "title", "layout": None, "title": "Datenbanken"},
        {"position": 2, "slide_type": "closing", "layout": "null", "title": "Zusammenfassung"},
    ]
    runner = FakeStageRunner([json.dumps(outline)])
    result = await slides_outline_service.generate_valid_slides_outline(
        db=None, request_id=uuid4(), language="de", base_context={}, expected_count=2, stage_runner=runner,
    )
    assert [slide["layout"] for slide in result] == [None, None]


@pytest.mark.parametrize(("custom_prompt", "slide_count", "expected"), [(None, 6, 1), (None, 14, 2), ("Eigener Prompt", 14, 14)])
async def test_outline_limits_examples_unless_the_prompt_is_custom(custom_prompt, slide_count, expected):
    outline = [
        {"position": i + 1, "slide_type": "content", "layout": None, "title": f"Thema {i + 1}", "example": "Ein Beispiel"}
        for i in range(slide_count)
    ]
    outline[0]["slide_type"] = "title"
    outline[-1]["slide_type"] = "closing"
    result = await slides_outline_service.generate_valid_slides_outline(
        db=None, request_id=uuid4(), language="de", base_context={}, expected_count=slide_count,
        custom_prompt=custom_prompt, stage_runner=FakeStageRunner([json.dumps(outline)]),
    )
    assert sum(slide["example"] is not None for slide in result) == expected


def _outline(*layouts):
    slides = [
        {"position": i, "slide_type": "content", "layout": layout, "title": f"Thema {i}"}
        for i, layout in enumerate((None, *layouts, None), start=1)
    ]
    slides[0]["slide_type"], slides[-1]["slide_type"] = "title", "closing"
    return slides


async def _generate_outline(answers, custom_prompt=None):
    runner = FakeStageRunner([json.dumps(answer) if isinstance(answer, list) else answer for answer in answers])
    result = await slides_outline_service.generate_valid_slides_outline(
        db=None, request_id=uuid4(), language="de", base_context={}, expected_count=5,
        custom_prompt=custom_prompt, stage_runner=runner,
    )
    return result, runner


async def test_outline_with_wrong_structure_is_sent_back_with_all_problems():
    valid = _outline("objectives", "example", "definition")
    result, runner = await _generate_outline([_outline("bullets", "bullets", "definition"), valid])

    assert result == valid
    error = runner.calls[1].context["previous_error"]
    assert "'objectives' exactly once, at position 2" in error
    assert "'example' exactly once, at position 3" in error


async def test_outline_with_fewest_structure_problems_is_used_after_the_last_attempt():
    best = _outline("objectives", "example", "bullets")
    result, runner = await _generate_outline([_outline("bullets", "bullets", "bullets"), best, "kein JSON"])

    assert result == best
    assert len(runner.calls) == 3


async def test_custom_outline_prompt_may_use_any_structure():
    outline = _outline("bullets", "bullets", "bullets")
    result, runner = await _generate_outline([outline], custom_prompt="Eigener Prompt")

    assert result == outline
    assert len(runner.calls) == 1


async def test_agenda_and_chapter_slides_keep_the_names_of_the_outline():
    agenda = {"position": 1, "slide_type": "content", "layout": "agenda", "title": "Agenda"}
    chapter = {"position": 2, "slide_type": "content", "layout": "section", "title": "Aufbau"}
    full_outline = [agenda, chapter, {**chapter, "position": 3, "title": "Grenzen"}]
    notes = "Wort " * 30
    content = [{**agenda, "bullets": ["Aufbau von Indizes"], "notes": notes}, {**chapter, "bullets": [], "notes": notes}]
    renamed = [{**content[0], "bullets": ["Erstens", "Zweitens"]}, {**content[1], "title": "Struktur"}]

    written = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=full_outline[:2], full_outline=full_outline,
        base_context={}, stage_runner=FakeStageRunner([json.dumps(content)]),
    )
    improved = await slides_improve_service.generate_valid_improved_slides(
        db=None, request_id=uuid4(), language="de", content_slides=written,
        stage_runner=FakeStageRunner([json.dumps(renamed)]),
    )

    for slides in (written, improved):
        assert slides[0]["bullets"] == ["Aufbau", "Grenzen"]
        assert slides[1]["title"] == "Aufbau"


async def test_agenda_without_chapter_slides_is_written_by_the_ai():
    agenda = {"position": 1, "slide_type": "content", "layout": "agenda", "title": "Agenda"}
    bullets = ["Aufbau", "Einsatz", "Grenzen"]
    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=[agenda], base_context={},
        stage_runner=FakeStageRunner([json.dumps([{**agenda, "bullets": bullets, "notes": "Wort " * 30}])]),
    )
    assert result[0]["bullets"] == bullets


@pytest.mark.parametrize("layout", ["objectives", "agenda", "section", "example", "question", "discussion", "code"])
def test_slides_without_room_for_examples_drop_them(layout):
    slides = [{"position": 2, "title": "Indizes", "layout": layout, "body_text": "print(1)", "bullets": ["Gibt 1 aus"], "examples": ["Ausgabe"]}]
    slides_content_service.apply_layouts(slides, [{"position": 2, "layout": layout}], "de")
    assert slides[0]["examples"] == []


@pytest.mark.parametrize(("language", "layout", "title", "expected"), [
    ("de", "example", "Annas Webshop", "Fallbeispiel: Annas Webshop"),
    ("de", "example", "Fallbeispiel: Annas Webshop", "Fallbeispiel: Annas Webshop"),
    ("de", "discussion", "Grenzen von Indizes", "Teamdiskussion: Grenzen von Indizes"),
    ("en", "example", "Evaluating Predictions", "Case Study: Evaluating Predictions"),
    ("en", "discussion", "Team Discussion", "Team Discussion"),
    ("de", "bullets", "Indizes", "Indizes"),
])
def test_case_studies_and_discussions_are_labelled_in_the_title(language, layout, title, expected):
    slides = [{"position": 2, "title": title, "body_text": "Text"}]
    slides_content_service.apply_layouts(slides, [{"layout": layout}], language)
    assert slides[0]["title"] == expected


@pytest.mark.parametrize(("source", "expected"), [
    ({"example": None}, []),
    ({"example": "null"}, []),
    ({"example": "Ein Telefonbuch"}, ["Wie ein Telefonbuch."]),
    ({"examples": []}, []),
    ({"examples": ["Telefonbuch"]}, ["Wie ein Telefonbuch."]),
    ({}, ["Wie ein Telefonbuch."]),
])
def test_examples_only_appear_where_the_previous_stage_planned_them(source, expected):
    slides = [{"position": 2, "title": "Indizes", "examples": ["Wie ein Telefonbuch."]}]
    slides_content_service.apply_layouts(slides, [{"layout": "bullets", **source}], "de")
    assert slides[0]["examples"] == expected


def test_sentences_of_an_example_become_one_example():
    slides = [{"position": 2, "bullets": [], "examples": ["Anna löscht den Container.", "Die Daten sind weg."]}]
    slides_content_service.apply_layouts(slides, [{"position": 2, "layout": "bullets"}], "de")
    assert slides[0]["examples"] == ["Anna löscht den Container. Die Daten sind weg."]


@pytest.fixture(params=["SLIDES_OUTLINE", "SLIDES_CONTENT", "SLIDES_IMPROVE"])
def slides_stage(request):
    # Fresh data per test; the content case exercises bullet-count validation.
    outline = [
        {"position": 1, "slide_type": "title", "title": "Datenbanken"},
        {"position": 2, "slide_type": "closing", "title": "Zusammenfassung"},
    ]
    content = [
        {**outline[0], "bullets": ["Einführung in das Thema Datenbanken"], "examples": []},
        {**outline[1], "bullets": ["Tabellen strukturieren Daten", "Schlüssel verbinden Tabellen"], "examples": []},
    ]
    improved = [
        {**content[0], "bullets": ["Einführung und Überblick über Datenbanken"]},
        {**content[1]},
    ]

    cases = {
        "SLIDES_OUTLINE": SlideStage(
            name="SLIDES_OUTLINE",
            generate=slides_outline_service.generate_valid_slides_outline,
            arguments={
                "base_context": {"topic": "Datenbanken"},
                "expected_count": 2,
            },
            valid=outline,
            invalid=[{"position": 1, "slide_type": "title"}, outline[1]],
            validation_error=SlideOutlineValidationError,
            validation_message="Item 0 missing field 'title'.",
        ),
        "SLIDES_CONTENT": SlideStage(
            name="SLIDES_CONTENT",
            generate=slides_content_service.generate_valid_slides_content,
            arguments={
                "outline": outline,
                "base_context": {"topic": "Datenbanken"},
            },
            valid=content,
            invalid=[content[0], {**content[1], "bullets": []}],
            validation_error=SlidesContentValidationError,
            validation_message="Slide at position 2 ('closing') must have 2–5 bullets, got 0.",
        ),
        "SLIDES_IMPROVE": SlideStage(
            name="SLIDES_IMPROVE",
            generate=slides_improve_service.generate_valid_improved_slides,
            arguments={"content_slides": content},
            valid=improved,
            invalid=[content[0], {**content[1], "slide_type": "content"}],
            validation_error=SlidesImproveValidationError,
            validation_message="Item 1 changed slide_type from 'closing' to 'content'.",
        ),
    }
    return cases[request.param]


@pytest.fixture(autouse=True)
def block_real_io(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Slide-stage tests must not use the real runner, network or database.")

    for module in (slides_outline_service, slides_content_service, slides_improve_service, stage_runner):
        monkeypatch.setattr(module, "run_stage", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(psycopg2, "connect", blocked)


@pytest.fixture(params=["malformed_json", "empty_response", "validation"])
def invalid_answer(request, slides_stage):
    if request.param == "malformed_json":
        return "not json", LLMJSONError, "Expecting value (line 1)"
    if request.param == "empty_response":
        return "", LLMJSONError, "LLM returned empty response"
    return (
        json.dumps(slides_stage.invalid),
        slides_stage.validation_error,
        slides_stage.validation_message,
    )


def assert_calls(slides_stage, runner, previous_errors):
    """Check call count and the error from immediately before each retry."""
    assert len(runner.calls) == len(previous_errors) + 1
    initial_context = runner.calls[0].context
    assert "previous_error" not in initial_context
    assert "attempt" not in initial_context

    for attempt, call in enumerate(runner.calls):
        assert call.stage == slides_stage.name
        assert call.language == "de"
        assert call.db is None
        assert call.request_id == runner.calls[0].request_id
        expected_context = dict(initial_context)
        if attempt:
            expected_context.update(
                previous_error=previous_errors[attempt - 1], attempt=attempt,
            )
        assert call.context == expected_context


async def test_success_on_first_attempt_stops_immediately(slides_stage):
    runner = FakeStageRunner([
        json.dumps(slides_stage.valid),
        AssertionError("No call is allowed after a valid response"),
    ])

    result = await slides_stage.run(runner)

    assert result == slides_stage.valid
    assert_calls(slides_stage, runner, [])


async def test_invalid_then_valid_retries_with_error_context(slides_stage, invalid_answer):
    response, _, message = invalid_answer
    runner = FakeStageRunner([
        response,
        json.dumps(slides_stage.valid),
        AssertionError("No call is allowed after a successful retry"),
    ])

    result = await slides_stage.run(runner)

    assert result == slides_stage.valid
    assert_calls(slides_stage, runner, [message])


@pytest.mark.parametrize("max_attempts", [1, 3])
async def test_only_invalid_answers_stop_at_limit(slides_stage, invalid_answer, max_attempts):
    response, error_type, message = invalid_answer
    # A valid answer beyond the limit must never be consumed.
    runner = FakeStageRunner([response] * max_attempts + [json.dumps(slides_stage.valid)])

    with pytest.raises(error_type) as caught:
        await slides_stage.run(runner, max_attempts=max_attempts)

    assert type(caught.value) is error_type
    assert str(caught.value) == message
    if error_type is LLMJSONError:
        assert caught.value.raw == response
    assert_calls(slides_stage, runner, [message] * (max_attempts - 1))


async def test_each_retry_replaces_previous_error_and_increments_attempt(slides_stage):
    runner = FakeStageRunner([
        "not json",
        json.dumps(slides_stage.invalid),
        json.dumps(slides_stage.valid),
        AssertionError("No call is allowed after a valid response"),
    ])

    result = await slides_stage.run(runner)

    assert result == slides_stage.valid
    assert_calls(slides_stage, runner, [
        "Expecting value (line 1)", slides_stage.validation_message,
    ])


@pytest.mark.parametrize("last_error", ["json", "validation"])
async def test_exhaustion_raises_last_error_not_first(slides_stage, last_error):
    failures = [
        ("not json", LLMJSONError, "Expecting value (line 1)"),
        (json.dumps(slides_stage.invalid), slides_stage.validation_error,
         slides_stage.validation_message),
    ]
    if last_error == "json":
        failures.reverse()
    runner = FakeStageRunner([
        *(response for response, _, _ in failures),
        json.dumps(slides_stage.valid),
    ])
    _, error_type, message = failures[-1]

    with pytest.raises(error_type) as caught:
        await slides_stage.run(runner, max_attempts=2)

    assert type(caught.value) is error_type
    assert str(caught.value) == message
    assert_calls(slides_stage, runner, [failures[0][2]])


async def test_content_drops_slides_of_other_batches_and_keeps_outline_titles():
    outline = [
        {"position": 1, "slide_type": "title", "title": "Einleitung"},
        {"position": 2, "slide_type": "closing", "title": "Zusammenfassung"},
    ]
    content = [
        {**outline[0], "bullets": ["Wozu Datenbanken"]},
        {**outline[1], "bullets": ["Tabellen strukturieren Daten", "Schlüssel verbinden Tabellen"]},
    ]
    reworded = [content[0], {**content[1], "title": "Eine Zusammenfassung"}]
    runner = FakeStageRunner([json.dumps(reworded)])

    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline[-1:],
        base_context={}, full_outline=outline, stage_runner=runner,
    )

    assert result == content[-1:]


async def test_content_uses_full_outline_for_context_and_only_validates_excerpt():
    outline = [
        {"position": 1, "slide_type": "title", "title": "Einleitung"},
        {"position": 2, "slide_type": "closing", "title": "Zusammenfassung"},
    ]
    content = [{**outline[-1], "bullets": ["Tabellen strukturieren Daten", "Zusammenfassung"]}]
    runner = FakeStageRunner([json.dumps(content)])

    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline[-1:],
        base_context={}, full_outline=outline, stage_runner=runner,
    )

    assert result == content
    context = runner.calls[0].context
    assert json.loads(context["outline_data"]) == outline[-1:]
    assert json.loads(context["full_outline_data"]) == outline


async def test_layout_comes_from_outline_and_hidden_fields_are_dropped():
    outline = [{"position": 2, "slide_type": "content", "layout": "process", "title": "Der Ablauf"}]
    slide = {
        "position": 2, "slide_type": "content", "layout": "bullets", "title": "Der Ablauf",
        "bullets": ["Wurzel des Baums lesen", "Passendes Blatt suchen", "Datenseite des Treffers laden"],
        "body_text": "Wird bei Abläufen nicht angezeigt.", "columns": [{"heading": "A", "points": []}],
        "examples": ["Suche nach der Matrikelnummer 4711"], "notes": "Erklärung " * 30,
    }
    expected = {key: slide[key] for key in ("position", "slide_type", "title", "bullets", "examples", "notes")}
    expected["layout"] = "process"

    content = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline, base_context={},
        stage_runner=FakeStageRunner([json.dumps([slide])]),
    )
    improved = await slides_improve_service.generate_valid_improved_slides(
        db=None, request_id=uuid4(), language="de", content_slides=content,
        stage_runner=FakeStageRunner([json.dumps([slide])]),
    )

    assert content == improved == [expected]


async def test_dash_before_every_bullet_is_a_list_marker_and_needs_no_retry():
    outline = [{"position": 2, "slide_type": "content", "layout": "bullets", "title": "Indizes"}]
    bullets = ["- Beschleunigt die Suche", "- Kostet zusätzlichen Speicher", "- Bremst jeden Schreibzugriff"]
    runner = FakeStageRunner([json.dumps([{**outline[0], "bullets": bullets, "examples": [], "notes": "Wort " * 60}])])
    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline, base_context={}, stage_runner=runner,
    )
    assert result[0]["bullets"] == ["Beschleunigt die Suche", "Kostet zusätzlichen Speicher", "Bremst jeden Schreibzugriff"]


async def test_comparison_without_bullets_field_needs_no_retry():
    outline = [{"position": 2, "slide_type": "content", "layout": "comparison", "title": "B-Baum und Hash"}]
    points = ["Sucht einzelne Werte", "Liest ganze Bereiche"]
    slide = {
        "position": 2, "slide_type": "content", "title": "B-Baum und Hash", "examples": ["Suche nach Nummer 4711"],
        "columns": [{"heading": "B-Baum", "points": points}, {"heading": "Hash", "points": points}],
        "notes": "Erklärung " * 30,
    }
    runner = FakeStageRunner([json.dumps([slide])])

    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline, base_context={}, stage_runner=runner,
    )

    assert result[0]["bullets"] == []


async def test_empty_body_text_does_not_turn_a_title_slide_into_freetext():
    outline = [{"position": 1, "slide_type": "title", "title": "Datenbanken"}]
    slide = {**outline[0], "bullets": ["Wozu Datenbanken"], "body_text": ""}

    result = await slides_content_service.generate_valid_slides_content(
        db=None, request_id=uuid4(), language="de", outline=outline, base_context={},
        stage_runner=FakeStageRunner([json.dumps([slide])]),
    )

    assert "body_text" not in result[0]


@pytest.mark.parametrize("language", ["de", "en"])
async def test_improve_compares_with_earlier_slides_but_returns_only_its_own(language):
    earlier = [{
        "position": 1, "slide_type": "content", "layout": "bullets", "title": "Indizes",
        "bullets": ["Indizes beschleunigen Suchen"], "examples": [], "notes": "Nur für die Lehrperson",
    }]
    own = [{
        "position": 2, "slide_type": "closing", "title": "Zusammenfassung",
        "bullets": ["Tabellen strukturieren Daten", "Schlüssel verbinden Tabellen"], "examples": [],
    }]
    runner = FakeStageRunner([json.dumps(earlier + own)])

    result = await slides_improve_service.generate_valid_improved_slides(
        db=None, request_id=uuid4(), language=language, content_slides=own, earlier_slides=earlier, stage_runner=runner,
    )

    assert result == own
    slides_raw = runner.calls[0].context["slides_raw"]
    own_json, _, comparison = slides_raw.partition("\n\n")
    assert json.loads(own_json) == own
    assert comparison.startswith(slides_improve_service.EARLIER_SLIDES_NOTE[language])
    assert "Indizes beschleunigen Suchen" in comparison
    assert "Nur für die Lehrperson" not in comparison
