"""SLIDES_REVISE schreibt eine neue Fassung einer einzelnen Folie, auf Wunsch nach einer Anmerkung."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import LLMAPIError, SlidesContentValidationError
from app.models.slides_models import SlideDraft
from app.services.generation.slide_revision_service import revise_slide
from fakes.fake_stage_runner import FakeStageRunner

NOTES = "Wort " * 60
SLIDE = SlideDraft(
    position=4, slide_type="content", layout="bullets", title="Indizes beschleunigen die Suche",
    bullets=["Beschleunigt die Suche", "Kostet zusätzlichen Speicher", "Bremst jeden Schreibzugriff"], notes=NOTES,
)
NEW = {
    "layout": "bullets", "title": "Indizes kosten Speicher", "notes": NOTES, "examples": [], "columns": [],
    "body_text": None, "bullets": ["Belegt eigene Datenseiten", "Wächst mit der Tabelle", "Muss gepflegt werden"],
}


async def revise(*answers, slide=SLIDE, instruction=None, other_slides=()):
    runner = FakeStageRunner([a if isinstance(a, Exception) else json.dumps(a) for a in answers])
    request = SimpleNamespace(
        id=uuid4(), topic="Datenbanken", language="de", context_text=None, upload_context="Skript",
    )
    revision = await revise_slide(
        db=None, request=request, slide=slide, other_slides=list(other_slides),
        instruction=instruction, stage_runner=runner,
    )
    return revision, runner


async def test_new_version_keeps_position_and_type():
    revision, runner = await revise({**NEW, "position": 9, "slide_type": "closing"})

    assert (revision.position, revision.slide_type) == (4, "content")
    assert revision.title == "Indizes kosten Speicher"
    assert [call.stage for call in runner.calls] == ["SLIDES_REVISE"]


async def test_prompt_knows_slide_note_materials_and_other_slides():
    _, runner = await revise(NEW, instruction="Kürzer", other_slides=[{"position": 5, "title": "B-Bäume"}])

    context = runner.calls[0].context
    assert json.loads(context["slide_raw"])["title"] == SLIDE.title
    assert json.loads(context["other_slides"]) == {"position": 5, "title": "B-Bäume"}
    assert (context["instruction"], context["upload_context"]) == ("Kürzer", "Skript")


AS_QUESTION = {**NEW, "layout": "question", "body_text": "Wann lohnt sich ein Index?", "bullets": []}


async def test_only_a_note_can_change_the_layout():
    with_note, _ = await revise(AS_QUESTION, instruction="Mach eine Verständnisfrage daraus")
    without_note, _ = await revise({**NEW, "layout": "question"})

    assert (with_note.layout, with_note.bullets) == ("question", [])
    assert without_note.layout == "bullets"


async def test_older_slide_without_layout_gets_one():
    revision, _ = await revise(NEW, slide=SLIDE.model_copy(update={"layout": None, "notes": None}))
    assert revision.layout == "bullets"


async def test_freetext_slide_stays_freetext():
    slide = SlideDraft(position=2, slide_type="content", title="Indizes", bullets=[], body_text="Wort " * 50)
    revision, runner = await revise({**NEW, "bullets": [], "body_text": "Neu " * 60}, slide=slide)

    assert (revision.layout, revision.bullets) == (None, [])
    assert revision.body_text.startswith("Neu")
    assert runner.calls[0].context["content_mode"] == "freetext"


async def test_closing_slide_has_no_layout():
    slide = SlideDraft(position=9, slide_type="closing", title="Fazit", bullets=["Indizes helfen beim Suchen"] * 3)
    revision, _ = await revise(NEW, slide=slide)
    assert (revision.slide_type, revision.layout) == ("closing", None)


async def test_dash_before_every_bullet_is_a_list_marker():
    revision, _ = await revise({**NEW, "bullets": [f"- {bullet}" for bullet in NEW["bullets"]]})
    assert revision.bullets == NEW["bullets"]


async def test_single_slide_in_an_array_is_accepted():
    revision, _ = await revise([NEW])
    assert revision.title == NEW["title"]


@pytest.mark.parametrize("bad", [
    {**NEW, "bullets": ["Zu wenig Punkte"]},
    {**NEW, "title": " "},
    [NEW, NEW],
])
async def test_unusable_answer_is_requested_again_with_the_error(bad):
    revision, runner = await revise(bad, NEW)

    assert revision.title == NEW["title"]
    assert runner.calls[1].context["previous_error"]
    assert runner.calls[1].context["attempt"] == 1


async def test_unknown_layout_after_note_is_requested_again():
    revision, _ = await revise({**NEW, "layout": "timeline"}, NEW, instruction="Als Zeitstrahl")
    assert revision.layout == "bullets"


async def test_gives_up_after_three_attempts():
    with pytest.raises(SlidesContentValidationError):
        await revise({}, {}, {})


async def test_provider_error_is_not_repeated_and_hides_the_raw_text():
    with pytest.raises(LLMAPIError) as error:
        await revise(LLMAPIError("Das Anfragelimit ist erreicht.", detail="429 raw provider text"))
    assert error.value.detail == "Das Anfragelimit ist erreicht."
