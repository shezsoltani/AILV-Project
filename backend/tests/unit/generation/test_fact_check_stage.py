"""Stufe FACT_CHECK (SCRUM-15): Service, Wiederholungen, not_checked und Einbau in den Orchestrator.

Ohne echtes LLM und ohne Datenbank: FakeStageRunner liefert die Antworten,
die Validierung ist echt (fact_check_validator).
"""
import json
import socket
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.exceptions import FactCheckValidationError, LLMAPIError, PromptTemplateNotFound
from app.models.generate_models import GenerateRequest
from app.services.generation import orchestrator
from app.services.generation.fact_check_service import (
    NOT_CHECKED_NOTE,
    NOT_CONFIRMED_NOTE,
    FactCheckFailedError,
    apply_fact_check,
    generate_valid_fact_check,
    has_fact_check_context,
)
from fakes.fake_generation_persistence import FakeQuestionGenerationPersistence
from fakes.fake_stage_runner import FakeStageRunner
from fakes.progress_recorder import ProgressRecorder

CONTEXT = (
    "Ein Primärschlüssel identifiziert jede Zeile einer Tabelle eindeutig.\n"
    "Ein Fremdschlüssel verweist auf den Primärschlüssel einer anderen Tabelle."
)
UPLOAD = "SQL steht für Structured Query Language."
QUOTE_PK = "Ein Primärschlüssel identifiziert jede Zeile einer Tabelle eindeutig."
QUOTE_SQL = "SQL steht für Structured Query Language."

ID_1, ID_2 = str(uuid4()), str(uuid4())
QUESTIONS = [
    {
        "id": ID_1, "type": "SCQ", "difficulty": "easy",
        "stem": "Was macht ein Primärschlüssel?",
        "choices": ["Er identifiziert jede Zeile eindeutig", "Er verschlüsselt die Tabelle"],
        "correct_index": 0, "rationale": "Eindeutige Identifikation.",
    },
    {
        "id": ID_2, "type": "SHORT_ANSWER", "difficulty": "medium",
        "stem": "Wofür steht SQL?", "answer": "Structured Query Language",
        "rationale": "Abkürzung.",
    },
]


def _result(qid, status="supported", evidence=None, note="Steht in den Unterlagen."):
    if evidence is None:
        evidence = [] if status == "not_supported" else [QUOTE_PK]
    return {"id": qid, "status": status, "evidence": evidence, "note": note}


def _valid_response():
    return json.dumps([
        _result(ID_1, evidence=[QUOTE_PK]),
        _result(ID_2, evidence=[QUOTE_SQL]),
    ], ensure_ascii=False)


def _invented_response():
    return json.dumps([
        _result(ID_1, evidence=["Ein Primärschlüssel identifiziert jede Tabelle eindeutig."]),
        _result(ID_2, evidence=[QUOTE_SQL]),
    ], ensure_ascii=False)


@pytest.fixture(autouse=True)
def block_real_io(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("FACT_CHECK-Tests dürfen weder Netzwerk noch Datenbank verwenden.")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


async def _check(runner, questions=QUESTIONS, **kwargs):
    kwargs.setdefault("context_text", CONTEXT)
    kwargs.setdefault("upload_context", UPLOAD)
    return await generate_valid_fact_check(
        db=None, request_id=uuid4(), language="de", questions=questions,
        stage_runner=runner, **kwargs,
    )


async def _apply(runner, questions=QUESTIONS, **kwargs):
    kwargs.setdefault("context_text", CONTEXT)
    kwargs.setdefault("upload_context", UPLOAD)
    return await apply_fact_check(
        db=None, request_id=uuid4(), language="de", questions=questions,
        stage_runner=runner, **kwargs,
    )


# ---------------------------------------------------------------------------
# has_fact_check_context
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("context_text, upload_context, expected", [
    (None, None, False),
    ("", None, False),
    ("   \n", "  ", False),
    ("Text", None, True),
    (None, "PDF-Text", True),
    ("Text", "PDF-Text", True),
])
def test_has_fact_check_context(context_text, upload_context, expected):
    assert has_fact_check_context(context_text, upload_context) is expected


# ---------------------------------------------------------------------------
# generate_valid_fact_check
# ---------------------------------------------------------------------------

async def test_valid_answer_returns_one_result_per_question_in_order():
    runner = FakeStageRunner([_valid_response()])

    results = await _check(runner)

    assert results == [
        {"status": "supported", "evidence": [QUOTE_PK], "note": "Steht in den Unterlagen."},
        {"status": "supported", "evidence": [QUOTE_SQL], "note": "Steht in den Unterlagen."},
    ]
    assert len(runner.calls) == 1
    call = runner.calls[0]
    assert call.stage == "FACT_CHECK"
    assert call.language == "de"
    assert call.custom_prompt is None
    assert call.context["context_text"] == CONTEXT
    assert call.context["upload_context"] == UPLOAD
    assert "previous_error" not in call.context


async def test_results_in_other_order_are_mapped_by_id():
    response = json.dumps([
        _result(ID_2, "not_supported"),
        _result(ID_1, evidence=[QUOTE_PK]),
    ], ensure_ascii=False)

    results = await _check(FakeStageRunner([response]))

    assert [r["status"] for r in results] == ["supported", "not_supported"]


async def test_questions_raw_contains_only_question_fields():
    question = {**QUESTIONS[0], "fact_check": {"status": "supported"}, "course_ids": []}
    runner = FakeStageRunner([json.dumps([_result(ID_1, evidence=[QUOTE_PK])], ensure_ascii=False)])

    await _check(runner, questions=[question])

    sent = json.loads(runner.calls[0].context["questions_raw"])
    assert sent == [{k: v for k, v in QUESTIONS[0].items()}]
    assert "fact_check" not in sent[0]


async def test_only_upload_context_is_used_for_quotes():
    runner = FakeStageRunner([json.dumps([
        _result(ID_1, "not_supported"), _result(ID_2, evidence=[QUOTE_SQL]),
    ])])

    results = await _check(runner, context_text=None)

    assert results[1]["evidence"] == [QUOTE_SQL]
    assert runner.calls[0].context["context_text"] is None


async def test_invented_quote_triggers_retry_with_error_and_similar_sentence():
    runner = FakeStageRunner([_invented_response(), _valid_response()])

    results = await _check(runner)

    assert results[0]["evidence"] == [QUOTE_PK]
    assert len(runner.calls) == 2
    retry = runner.calls[1].context
    assert retry["attempt"] == 1
    assert "nicht wörtlich" in retry["previous_error"]
    assert f'Ähnlichster Satz in den Unterlagen: "{QUOTE_PK}"' in retry["previous_error"]


async def test_invalid_json_triggers_retry():
    runner = FakeStageRunner(["Das ist kein JSON", _valid_response()])

    results = await _check(runner)

    assert len(results) == 2
    assert len(runner.calls) == 2
    assert runner.calls[1].context["attempt"] == 1


async def test_three_invalid_answers_raise_with_valid_single_results():
    runner = FakeStageRunner([_invented_response()] * 3)

    with pytest.raises(FactCheckFailedError, match="nicht wörtlich") as error:
        await _check(runner)

    assert len(runner.calls) == 3
    assert [c.context.get("attempt") for c in runner.calls] == [None, 1, 2]
    assert isinstance(error.value.cause, FactCheckValidationError)
    # Frage 1 hatte nie ein gültiges Zitat, Frage 2 schon.
    assert error.value.partial_results[0] is None
    assert error.value.partial_results[1]["evidence"] == [QUOTE_SQL]


async def test_not_checked_from_model_is_rejected():
    response = json.dumps([_result(ID_1, "not_checked", evidence=[]), _result(ID_2, "not_supported")])
    runner = FakeStageRunner([response, response, response])

    with pytest.raises(FactCheckFailedError, match="not_checked"):
        await _check(runner)


async def test_missing_ids_fall_back_to_numbers():
    questions = [{k: v for k, v in q.items() if k != "id"} for q in QUESTIONS]
    response = json.dumps([
        {"id": 1, "status": "supported", "evidence": [QUOTE_PK], "note": "a"},
        {"id": "2", "status": "not_supported", "evidence": [], "note": "b"},
    ], ensure_ascii=False)
    runner = FakeStageRunner([response])

    results = await _check(runner, questions=questions)

    assert [r["status"] for r in results] == ["supported", "not_supported"]
    sent = json.loads(runner.calls[0].context["questions_raw"])
    assert [q["id"] for q in sent] == ["1", "2"]


async def test_duplicate_ids_fall_back_to_numbers():
    questions = [{**QUESTIONS[0], "id": "x"}, {**QUESTIONS[1], "id": "x"}]
    runner = FakeStageRunner([json.dumps([
        _result("1", evidence=[QUOTE_PK]), _result("2", "not_supported"),
    ], ensure_ascii=False)])

    results = await _check(runner, questions=questions)

    assert [r["status"] for r in results] == ["supported", "not_supported"]


# ---------------------------------------------------------------------------
# apply_fact_check: hängt Ergebnisse an und bricht nie ab
# ---------------------------------------------------------------------------

async def test_apply_attaches_fact_check_without_changing_questions():
    results = await _apply(FakeStageRunner([_valid_response()]))

    for original, checked in zip(QUESTIONS, results):
        assert {k: v for k, v in checked.items() if k != "fact_check"} == original
        assert checked["fact_check"]["status"] == "supported"
    assert "fact_check" not in QUESTIONS[0]  # Eingabe bleibt unverändert


async def test_apply_keeps_valid_results_and_sets_not_checked_for_the_rest(caplog):
    runner = FakeStageRunner([_invented_response()] * 3)

    with caplog.at_level("WARNING"):
        results = await _apply(runner)

    assert len(runner.calls) == 3
    # Falsches Zitat -> not_checked (nicht not_supported): Der Beleg ist nur nicht bestätigt.
    assert results[0]["fact_check"] == {
        "status": "not_checked", "evidence": [], "note": NOT_CONFIRMED_NOTE,
    }
    assert results[1]["fact_check"] == {
        "status": "supported", "evidence": [QUOTE_SQL], "note": "Steht in den Unterlagen.",
    }
    assert "1 von 2 Fragen mit gültigem Einzelergebnis" in caplog.text


async def test_apply_uses_latest_valid_result_of_each_question():
    wrong = "Das steht so nirgends in den Unterlagen drin."
    attempt_1 = json.dumps([_result(ID_1, evidence=[QUOTE_PK]), _result(ID_2, evidence=[wrong])],
                           ensure_ascii=False)
    attempt_2 = json.dumps([_result(ID_1, evidence=[wrong]), _result(ID_2, evidence=[wrong])],
                           ensure_ascii=False)
    attempt_3 = json.dumps([_result(ID_1, evidence=[wrong]), _result(ID_2, "not_supported")],
                           ensure_ascii=False)

    results = await _apply(FakeStageRunner([attempt_1, attempt_2, attempt_3]))

    assert results[0]["fact_check"]["evidence"] == [QUOTE_PK]      # aus Versuch 1
    assert results[1]["fact_check"]["status"] == "not_supported"   # aus Versuch 3


async def test_apply_sets_all_not_checked_when_nothing_was_valid():
    runner = FakeStageRunner(["kein JSON", "[]", json.dumps({"id": ID_1})])

    results = await _apply(runner)

    assert [q["fact_check"] for q in results] == [
        {"status": "not_checked", "evidence": [], "note": NOT_CHECKED_NOTE}
    ] * 2


async def test_apply_ignores_results_for_unknown_or_duplicate_ids():
    wrong = "Das steht so nirgends in den Unterlagen drin."
    response = json.dumps([
        _result("fremde-id", evidence=[QUOTE_PK]),
        _result(ID_1, evidence=[QUOTE_PK]),
        _result(ID_1, evidence=[wrong]),
    ], ensure_ascii=False)

    results = await _apply(FakeStageRunner([response] * 3))

    assert results[0]["fact_check"]["evidence"] == [QUOTE_PK]
    assert results[1]["fact_check"]["status"] == "not_checked"


@pytest.mark.parametrize("error", [
    LLMAPIError("Ollama nicht erreichbar"),
    PromptTemplateNotFound(stage="FACT_CHECK", language="de"),
    TimeoutError("zu langsam"),
])
async def test_apply_sets_not_checked_when_stage_cannot_run(error):
    runner = FakeStageRunner([error])

    results = await _apply(runner)

    assert len(runner.calls) == 1  # Kein erneuter Versuch bei Anbieter- oder Vorlagenfehlern
    assert {q["fact_check"]["status"] for q in results} == {"not_checked"}


# ---------------------------------------------------------------------------
# Orchestrator: vierte Stufe, Fortschritt, Speicherung, Antwort
# ---------------------------------------------------------------------------

SKELETON = [{"id": ID_1, "type": "SCQ", "difficulty": "easy"}]
CONTENT = [QUESTIONS[0]]
IMPROVED = [{**QUESTIONS[0], "stem": "Welche Aufgabe hat ein Primärschlüssel?"}]
FACT_CHECK_OK = json.dumps([_result(ID_1, evidence=[QUOTE_PK])], ensure_ascii=False)


def _request(**overrides):
    return GenerateRequest(topic="Datenbanken", count=1, types=["SCQ"], **overrides)


async def _generate(runner, req, progress=None):
    persistence = FakeQuestionGenerationPersistence()
    response = await orchestrator.generate_questions(
        req, db=None, user_id=uuid4(), on_progress=progress,
        persistence=persistence, stage_runner=runner, llm_provider=object(),
    )
    return response, persistence


async def test_with_context_runs_fact_check_after_improve_and_stores_result():
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED), FACT_CHECK_OK,
    ])
    progress = ProgressRecorder()

    response, persistence = await _generate(runner, _request(context_text=CONTEXT), progress)

    assert [c.stage for c in runner.calls] == ["SKELETON", "CONTENT", "IMPROVE", "FACT_CHECK"]
    progress.assert_events([
        (25, "Grundstruktur wird erstellt"),
        (50, "Inhalte werden generiert"),
        (75, "Fragen werden optimiert"),
        # Vor der Prüfung gemeldet, damit der Text während der Prüfung sichtbar ist.
        (75, "Quellenbelege werden geprüft"),
        (100, "Quellenbelege geprüft"),
    ])
    # Geprüft wird die verbesserte Fassung.
    sent = json.loads(runner.calls[3].context["questions_raw"])
    assert sent[0]["stem"] == IMPROVED[0]["stem"]

    # Gespeichert wird weiterhin als Stufe IMPROVE, jetzt mit fact_check.
    stored = persistence.store_calls[0]
    assert stored.stage == "IMPROVE"
    assert stored.questions[0]["fact_check"] == {
        "status": "supported", "evidence": [QUOTE_PK], "note": "Steht in den Unterlagen.",
    }
    question = stored.questions[0]
    assert question["stem"] == IMPROVED[0]["stem"]
    assert question["choices"][question["correct_index"]] == "Er identifiziert jede Zeile eindeutig"
    # Geprüft und gespeichert wird dieselbe Reihenfolge der Antworten.
    assert sent[0]["choices"] == question["choices"]

    fc = response.questions[0].fact_check
    assert fc.status == "supported"
    assert fc.evidence == [QUOTE_PK]


async def test_with_upload_context_only_runs_fact_check():
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED), FACT_CHECK_OK,
    ])

    response, _ = await _generate(runner, _request(upload_context=CONTEXT))

    assert runner.calls[-1].stage == "FACT_CHECK"
    assert runner.calls[-1].context["upload_context"] == CONTEXT
    assert response.questions[0].fact_check.status == "supported"


@pytest.mark.parametrize("overrides", [{}, {"context_text": "   ", "upload_context": ""}])
async def test_without_context_flow_is_unchanged(overrides):
    runner = FakeStageRunner([json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED)])
    progress = ProgressRecorder()

    response, persistence = await _generate(runner, _request(**overrides), progress)

    assert [c.stage for c in runner.calls] == ["SKELETON", "CONTENT", "IMPROVE"]
    progress.assert_progress([33, 66, 100])
    assert "fact_check" not in persistence.store_calls[0].questions[0]
    assert response.questions[0].fact_check is None


async def test_failed_fact_check_does_not_fail_the_job():
    invalid = json.dumps([_result(ID_1, evidence=["Das steht so nirgends in den Unterlagen."])])
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED), invalid, invalid, invalid,
    ])
    progress = ProgressRecorder()

    response, persistence = await _generate(runner, _request(context_text=CONTEXT), progress)

    assert [c.stage for c in runner.calls].count("FACT_CHECK") == 3
    progress.assert_progress([25, 50, 75, 75, 100])
    assert persistence.store_calls[0].questions[0]["fact_check"]["status"] == "not_checked"
    assert response.questions[0].question == IMPROVED[0]["stem"]
    assert response.questions[0].fact_check.status == "not_checked"
    assert response.questions[0].fact_check.evidence == []


async def test_provider_error_in_fact_check_does_not_fail_the_job():
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED),
        LLMAPIError("Ollama nicht erreichbar"),
    ])

    response, _ = await _generate(runner, _request(context_text=CONTEXT))

    assert response.questions[0].fact_check.status == "not_checked"


async def test_fact_check_uses_the_selected_provider():
    provider = object()
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED), FACT_CHECK_OK,
    ])

    await orchestrator.generate_questions(
        _request(context_text=CONTEXT), db=None, user_id=uuid4(),
        persistence=FakeQuestionGenerationPersistence(), stage_runner=runner, llm_provider=provider,
    )

    assert runner.calls[-1].llm_provider is provider


@pytest.mark.parametrize("cancel_at, fact_check_calls", [
    ("Quellenbelege werden geprüft", 0),  # vor der Prüfung abgebrochen: Modell wird nicht mehr gefragt
    ("Quellenbelege geprüft", 1),         # nach der Prüfung abgebrochen: nichts wird gespeichert
])
async def test_cancel_around_fact_check_is_passed_on(cancel_at, fact_check_calls):
    class Cancelled(Exception):
        pass

    def on_progress(progress, label):
        if label == cancel_at:
            raise Cancelled()

    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), json.dumps(IMPROVED), FACT_CHECK_OK,
    ])
    persistence = FakeQuestionGenerationPersistence()

    with pytest.raises(Cancelled):
        await orchestrator.generate_questions(
            _request(context_text=CONTEXT), db=None, user_id=uuid4(), on_progress=on_progress,
            persistence=persistence, stage_runner=runner, llm_provider=object(),
        )

    assert [c.stage for c in runner.calls].count("FACT_CHECK") == fact_check_calls
    assert persistence.store_calls == []


# ---------------------------------------------------------------------------
# Testunterlagen aus SCRUM-66: die erwarteten Ergebnisse laufen durch den Service
# ---------------------------------------------------------------------------

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "fact_check"


@pytest.mark.parametrize("name", ["datenbanken_de", "netzwerke_de", "operating_systems_en"])
async def test_fixture_expected_results_pass_through_service(name):
    doc = (FIXTURES / f"doc_{name}.txt").read_text(encoding="utf-8")
    questions = json.loads((FIXTURES / f"questions_{name}.json").read_text(encoding="utf-8"))
    expected = json.loads((FIXTURES / f"expected_{name}.json").read_text(encoding="utf-8"))
    runner = FakeStageRunner([json.dumps(expected, ensure_ascii=False)])

    results = await _apply(runner, questions=questions, context_text=None, upload_context=doc)

    by_id = {e["id"]: e for e in expected}
    for question in results:
        exp = by_id[question["id"]]
        assert question["fact_check"] == {
            "status": exp["status"], "evidence": exp["evidence"], "note": exp["note"],
        }
