"""Question orchestrator: stage order, progress, persistence and abort-on-failure."""

import json
import socket
from uuid import uuid4

import pytest

from app.core.exceptions import ContentValidationError, LLMJSONError
from app.models.generate_models import GenerateRequest
from app.services.generation import orchestrator
from app.services.generation.stage_runner import StageResponse
from fakes.fake_generation_persistence import (
    FakeGenerationRequest,
    FakePromptEntry,
    FakeQuestionGenerationPersistence,
)
from fakes.fake_stage_runner import FakeStageRunner
from fakes.progress_recorder import ProgressRecorder

SKELETON = [{"id": "question-1", "type": "SCQ", "difficulty": "easy"}]
CONTENT = [{
    **SKELETON[0],
    "stem": "Was ist ein Primärschlüssel?",
    "choices": ["Ein eindeutiger Bezeichner", "Eine beliebige Textspalte"],
    "correct_index": 0,
}]
IMPROVED = [{**CONTENT[0], "stem": "Welche Aufgabe hat ein Primärschlüssel?"}]


@pytest.fixture(autouse=True)
def block_real_io(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Orchestrator tests must not use the real runner, network or database.")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def make_request(**overrides):
    return GenerateRequest(topic="Datenbanken", count=1, types=["SCQ"], **overrides)


async def test_successful_flow_runs_stages_in_order_and_reports_progress():
    prompt_id = uuid4()
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT),
        StageResponse(json.dumps(IMPROVED), prompt_id),
    ])
    persistence = FakeQuestionGenerationPersistence()
    progress = ProgressRecorder()

    response = await orchestrator.generate_questions(
        make_request(difficulty_distribution={"easy": 100}), db=None, user_id=uuid4(),
        on_progress=progress, persistence=persistence, stage_runner=runner,
    )

    assert [call.stage for call in runner.calls] == ["SKELETON", "CONTENT", "IMPROVE"]
    assert runner.calls[0].context["difficulty_distribution"] == {
        "easy": 100, "medium": 0, "hard": 0,
    }
    progress.assert_events([
        (33, "Grundstruktur wird erstellt"),
        (66, "Inhalte werden generiert"),
        (100, "Fragen werden optimiert"),
    ])

    # Only the IMPROVE result is persisted and returned, not the intermediate stages.
    assert len(persistence.store_calls) == 1
    assert persistence.store_calls[0].stage == "IMPROVE"
    assert persistence.store_calls[0].prompt_id == prompt_id
    assert persistence.store_calls[0].questions == IMPROVED
    assert [q.question for q in response.questions] == [q["stem"] for q in IMPROVED]


async def test_existing_request_id_is_reused_across_all_stages():
    existing_id = uuid4()
    prompt_id = uuid4()
    previous_prompt = FakePromptEntry(uuid4(), existing_id, "IMPROVE")
    persistence = FakeQuestionGenerationPersistence(
        request=FakeGenerationRequest(id=existing_id), latest_prompt=previous_prompt,
    )
    runner = FakeStageRunner([
        json.dumps(SKELETON), json.dumps(CONTENT), StageResponse("invalid JSON", uuid4()),
        StageResponse(json.dumps(IMPROVED), prompt_id),
    ])

    await orchestrator.generate_questions(
        make_request(), db=None, user_id=uuid4(),
        existing_request_id=existing_id, persistence=persistence, stage_runner=runner,
    )

    assert persistence.request_calls[0].existing_request_id == existing_id
    assert all(call.request_id == existing_id for call in runner.calls)
    assert [call.stage for call in runner.calls].count("IMPROVE") == 2
    assert persistence.prompt_lookup_calls == []
    assert persistence.store_calls[0].request_id == existing_id
    assert persistence.store_calls[0].prompt_id == prompt_id


async def test_failing_skeleton_stage_stops_before_content_and_improve():
    runner = FakeStageRunner(["not json", "not json", "not json"])
    persistence = FakeQuestionGenerationPersistence()
    progress = ProgressRecorder()

    with pytest.raises(LLMJSONError):
        await orchestrator.generate_questions(
            make_request(), db=None, user_id=uuid4(),
            on_progress=progress, persistence=persistence, stage_runner=runner,
        )

    assert [call.stage for call in runner.calls] == ["SKELETON"] * 3
    progress.assert_not_called()
    assert persistence.store_calls == []


async def test_failing_content_stage_stops_before_improve():
    invalid_content = json.dumps([{**CONTENT[0], "correct_index": 99}])
    runner = FakeStageRunner([
        json.dumps(SKELETON), invalid_content, invalid_content, invalid_content,
    ])
    persistence = FakeQuestionGenerationPersistence()
    progress = ProgressRecorder()

    with pytest.raises(ContentValidationError):
        await orchestrator.generate_questions(
            make_request(), db=None, user_id=uuid4(),
            on_progress=progress, persistence=persistence, stage_runner=runner,
        )

    assert [call.stage for call in runner.calls] == ["SKELETON", "CONTENT", "CONTENT", "CONTENT"]
    progress.assert_progress([33])
    assert persistence.store_calls == []
