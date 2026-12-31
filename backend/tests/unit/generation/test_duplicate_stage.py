"""Doppelte Fragen: DEDUPLICATE findet sie in einem Aufruf, REPLACE_DUPLICATES schreibt den Ersatz in Paketen."""

import json
from uuid import uuid4

import pytest

from app.core.exceptions import LLMAPIError, PromptTemplateNotFound
from app.models.generate_models import GenerateRequest
from app.services.generation import duplicate_service
from app.services.generation.duplicate_service import generate_duplicate_replacements
from fakes.fake_stage_runner import FakeStageRunner

QUESTIONS = [
    {"id": "a", "type": "SCQ", "difficulty": "easy", "question": "Wo läuft der Calvin-Zyklus ab?",
     "choices": ["Thylakoid", "Stroma"], "correct_index": 1, "correct_indices": None, "answer": None},
    {"id": "b", "type": "MCQ", "difficulty": "hard", "question": "Welche Stoffe entstehen in der Lichtreaktion?",
     "choices": ["ATP", "NADPH", "Glucose"], "correct_index": None, "correct_indices": [0, 1], "answer": None},
    {"id": "c", "type": "SHORT_ANSWER", "difficulty": "medium", "question": "Wo findet der Calvin-Zyklus statt?",
     "choices": None, "correct_index": None, "correct_indices": None, "answer": "Im Stroma"},
]
REPLACEMENT = {"number": 1, "knowledge": "Enzym der CO2-Fixierung", "stem": "Welches Enzym bindet CO2?", "answer": "RuBisCO"}


def notes(*knowledge):
    return json.dumps([{"number": number, "knowledge": text} for number, text in enumerate(knowledge, start=1)])


FOUND = notes("Ort des Calvin-Zyklus", "Produkte der Lichtreaktion", "Ort des Calvin-Zyklus")


# Die Fragen stehen gemischt im Prompt. Für feste Nummern bleibt die Reihenfolge hier gleich.
@pytest.fixture
def fixed_order(monkeypatch):
    monkeypatch.setattr("app.services.generation.duplicate_service.random.sample", lambda items, count: list(items))


async def generate(responses, questions=QUESTIONS, on_progress=lambda progress, label: None, **request):
    runner = FakeStageRunner(responses)
    replacements = await generate_duplicate_replacements(
        db=None, request_id=uuid4(), req=GenerateRequest(topic="Photosynthese", count=3, **request),
        questions=questions, on_progress=on_progress, stage_runner=runner,
    )
    return replacements, runner


async def test_only_the_duplicate_is_replaced(fixed_order):
    replacements, runner = await generate([FOUND, json.dumps([REPLACEMENT])])

    assert list(replacements) == ["c"]
    assert replacements["c"]["stem"] == "Welches Enzym bindet CO2?"
    assert replacements["c"]["answer"] == "RuBisCO"
    assert replacements["c"]["type"] == "SHORT_ANSWER"
    assert replacements["c"]["difficulty"] == "medium"
    assert [call.stage for call in runner.calls] == ["DEDUPLICATE", "REPLACE_DUPLICATES"]


async def test_search_shows_every_question_with_its_correct_answer():
    _, runner = await generate([notes("x", "y", "z")])

    shown = [json.loads(line) for line in runner.calls[0].context["questions_raw"].splitlines()]
    assert [q["number"] for q in shown] == [1, 2, 3]
    assert {q["question"]: q["correct_answer"] for q in shown} == {
        "Wo läuft der Calvin-Zyklus ab?": "Stroma",
        "Welche Stoffe entstehen in der Lichtreaktion?": ["ATP", "NADPH"],
        "Wo findet der Calvin-Zyklus statt?": "Im Stroma",
    }


async def test_notes_refer_to_the_shuffled_order(monkeypatch):
    monkeypatch.setattr(
        "app.services.generation.duplicate_service.random.sample", lambda items, count: [items[0], items[2], items[1]]
    )

    replacements, _ = await generate([notes("Ort", "Ort", "Produkte"), json.dumps([REPLACEMENT])])

    assert list(replacements) == ["c"]


async def test_notes_differing_only_in_case_and_spaces_count_as_the_same(fixed_order):
    replacements, _ = await generate([notes("Ort des Zyklus", "Produkte", " ort  des Zyklus"), json.dumps([REPLACEMENT])])
    assert list(replacements) == ["c"]


async def test_question_referring_to_an_earlier_one_is_a_duplicate_despite_another_note(fixed_order):
    found = json.dumps([
        {"number": 1, "knowledge": "Ort", "duplicate_of": 3},
        {"number": 2, "knowledge": "Produkte", "duplicate_of": None},
        {"number": 3, "knowledge": "Reaktionsort", "duplicate_of": 1},
    ])

    replacements, runner = await generate([found, json.dumps([REPLACEMENT])])

    assert list(replacements) == ["c"]
    assert runner.calls[1].context["covered_knowledge"].splitlines() == ["- Ort", "- Produkte"]


async def test_without_duplicates_no_replacement_is_requested():
    replacements, runner = await generate([notes("x", "y", "z")])
    assert replacements == {}
    assert len(runner.calls) == 1


async def test_many_duplicates_are_replaced_in_packages_that_know_the_earlier_ones(fixed_order, monkeypatch):
    monkeypatch.setattr(duplicate_service.settings, "question_batch_size", 2)
    questions = [{**QUESTIONS[2], "id": str(i)} for i in range(6)]

    def package(*names):
        return json.dumps([
            {"number": number, "knowledge": name, "stem": name, "answer": "x"}
            for number, name in enumerate(names, start=1)
        ])

    progress = []

    replacements, runner = await generate(
        [notes(*["Ort"] * 6), package("A", "B"), package("C", "D"), package("E")],
        questions, on_progress=lambda percent, label: progress.append(percent),
    )

    assert {key: value["stem"] for key, value in replacements.items()} == {
        "1": "A", "2": "B", "3": "C", "4": "D", "5": "E",
    }
    assert [call.context["covered_knowledge"].splitlines() for call in runner.calls[1:]] == [
        ["- Ort"], ["- A", "- B", "- Ort"], ["- A", "- B", "- C", "- D", "- Ort"],
    ]
    assert progress == [0, 40, 80, 100]


async def test_questions_left_out_by_the_answer_are_requested_again(fixed_order, monkeypatch):
    monkeypatch.setattr(duplicate_service.settings, "question_batch_size", 2)
    questions = [{**QUESTIONS[2], "id": str(i)} for i in range(3)]
    second = {**REPLACEMENT, "knowledge": "Aufgabe von ATP", "stem": "Wozu dient ATP?"}

    replacements, _ = await generate(
        [notes("Ort", "Ort", "Ort"), json.dumps([REPLACEMENT]), json.dumps([second])], questions,
    )

    assert {key: value["stem"] for key, value in replacements.items()} == {
        "1": "Welches Enzym bindet CO2?", "2": "Wozu dient ATP?",
    }


async def test_number_of_requests_is_limited(fixed_order, monkeypatch):
    monkeypatch.setattr(duplicate_service.settings, "question_batch_size", 10)
    questions = [{**QUESTIONS[2], "id": str(i)} for i in range(6)]
    single = [json.dumps([{**REPLACEMENT, "knowledge": f"Neu {i}"}]) for i in range(2)]

    replacements, runner = await generate([notes(*["Ort"] * 6), *single], questions)

    assert list(replacements) == ["1", "2"]
    assert len(runner.calls) == 3


async def test_duplicate_stays_when_the_materials_contain_nothing_new(fixed_order):
    replacements, runner = await generate([FOUND, "[]"], context_text="Der Calvin-Zyklus läuft im Stroma ab.")

    assert replacements == {}
    assert len(runner.calls) == 2


async def test_failed_package_keeps_the_other_packages(fixed_order, monkeypatch):
    monkeypatch.setattr(duplicate_service.settings, "question_batch_size", 1)
    questions = [{**QUESTIONS[2], "id": str(i)} for i in range(3)]

    replacements, _ = await generate(
        [notes("Ort", "Ort", "Ort"), LLMAPIError("Anfragelimit erreicht"), json.dumps([REPLACEMENT])], questions,
    )

    assert list(replacements) == ["2"]


@pytest.mark.parametrize("invalid", ["kein JSON", "{}", "[]", '["x"]', '[{"number": 1}]'])
async def test_unusable_notes_are_requested_again_with_the_error(fixed_order, invalid):
    replacements, runner = await generate([invalid, FOUND, json.dumps([REPLACEMENT])])

    assert list(replacements) == ["c"]
    assert runner.calls[1].stage == "DEDUPLICATE"
    assert runner.calls[1].context["previous_error"]
    assert runner.calls[1].context["attempt"] == 1


@pytest.mark.parametrize("invalid", [
    "kein JSON", json.dumps([{**REPLACEMENT, "knowledge": "Ort des Calvin-Zyklus"}]),
])
async def test_unusable_replacements_are_requested_again(fixed_order, invalid):
    replacements, runner = await generate([FOUND, invalid, json.dumps([REPLACEMENT])])

    assert list(replacements) == ["c"]
    assert runner.calls[2].stage == "REPLACE_DUPLICATES"
    assert runner.calls[2].context["previous_error"]


@pytest.mark.parametrize("invalid", [
    "Frage 2",
    {**REPLACEMENT, "number": 3},
    {**REPLACEMENT, "number": True},
    {**REPLACEMENT, "stem": None},
    {**REPLACEMENT, "answer": None},
    {**REPLACEMENT, "knowledge": None},
    {**REPLACEMENT, "knowledge": "Produkte der Lichtreaktion"},
    {"number": 1, "knowledge": "neu", "stem": "Falscher Fragetyp", "choices": ["x", "y"], "correct_index": 0},
])
async def test_only_the_invalid_replacement_is_requested_again(fixed_order, invalid):
    questions = [*QUESTIONS, {**QUESTIONS[2], "id": "d"}]
    found = notes("Ort des Calvin-Zyklus", "Produkte der Lichtreaktion", *["Ort des Calvin-Zyklus"] * 2)

    replacements, runner = await generate([found, json.dumps([invalid, {**REPLACEMENT, "number": 2}]), "[]"], questions)

    assert list(replacements) == ["d"]
    assert len(runner.calls[2].context["questions_raw"].splitlines()) == 1


@pytest.mark.parametrize("responses", [
    ["kein JSON"] * 3,
    [LLMAPIError("Anfragelimit erreicht")],
    [PromptTemplateNotFound("DEDUPLICATE", "de")],
])
async def test_failed_search_keeps_all_questions(responses):
    replacements, _ = await generate(responses)
    assert replacements == {}


async def test_replacement_is_checked_against_the_materials(fixed_order):
    quote = "RuBisCO bindet CO2."
    fact_check = {"id": "1", "status": "supported", "evidence": [quote], "note": "Belegt."}

    replacements, runner = await generate(
        [FOUND, json.dumps([REPLACEMENT]), json.dumps([fact_check])], context_text=quote,
    )

    assert [call.stage for call in runner.calls] == ["DEDUPLICATE", "REPLACE_DUPLICATES", "FACT_CHECK"]
    assert runner.calls[1].context["context_text"] == quote
    assert replacements["c"]["fact_check"]["evidence"] == [quote]
