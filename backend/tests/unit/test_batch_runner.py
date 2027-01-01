"""
Unit-Tests für app.services.batch_runner._compute_batches und
app.services.batch_runner._custom_prompts_for_batch.

Geprüft werden Batch-Aufteilung für alle relevanten Mengen sowie das Verhalten
von Custom Prompts bei einem oder mehreren Batches. Es werden weder Datenbank
noch LLM noch Netzwerk benötigt.
"""

import asyncio
import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.config import Settings
from app.models.generate_models import GenerateRequest
from app.models.slides_models import SlidesGenerateRequest
from app.services import batch_runner
from app.services.generation import (
    slides_content_service,
    slides_improve_service,
    slides_orchestrator,
    slides_outline_service,
)
from fakes.fake_generation_persistence import FakeSlidesGenerationPersistence
from fakes.fake_stage_runner import FakeStageRunner
from fakes.progress_recorder import ProgressRecorder

from app.services.batch_runner import (
    _compute_batches,
    _custom_prompts_for_batch,
)


# ---------------------------------------------------------------------------
# _compute_batches – Batch-Aufteilung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(("total", "size", "expected"), [
    (0, 10, []),
    (1, 10, [1]),
    (7, 10, [7]),
    (10, 10, [10]),
    (11, 10, [10, 1]),
    (20, 10, [10, 10]),
    (57, 10, [10, 10, 10, 10, 10, 7]),
    (11, 4, [4, 4, 3]),
    (5, 1, [1, 1, 1, 1, 1]),
    (30, 30, [30]),
    (51, 50, [50, 1]),
])
def test_compute_batches(total, size, expected):
    assert _compute_batches(total, size) == expected


def test_batch_settings_default_and_override(monkeypatch):
    monkeypatch.delenv("QUESTION_BATCH_SIZE", raising=False)
    monkeypatch.delenv("SLIDE_BATCH_SIZE", raising=False)
    default = Settings.from_env()
    assert (default.question_batch_size, default.slide_batch_size) == (30, 15)

    monkeypatch.setenv("QUESTION_BATCH_SIZE", "50")
    monkeypatch.setenv("SLIDE_BATCH_SIZE", "1")
    configured = Settings.from_env()
    assert (configured.question_batch_size, configured.slide_batch_size) == (50, 1)


@pytest.mark.parametrize(("name", "maximum"), [
    ("QUESTION_BATCH_SIZE", 50),
    ("SLIDE_BATCH_SIZE", 30),
    ("QUESTION_BATCH_CONCURRENCY", 10),
    ("SLIDE_BATCH_CONCURRENCY", 10),
])
@pytest.mark.parametrize("value", ["", "abc", "1.5", "0", "-1", "51"])
def test_invalid_batch_settings_fail_at_startup(monkeypatch, name, maximum, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=rf"{name} must be an integer between 1 and {maximum}"):
        Settings.from_env()


@pytest.mark.parametrize("value", ["0", "-1", "abc", ""])
@pytest.mark.parametrize("name", ["RATE_LIMIT_WINDOW_SECONDS", "LOGIN_RATE_LIMIT_PER_IP"])
def test_invalid_rate_limits_fail_at_startup(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=f"{name} must be an integer of at least 1"):
        Settings.from_env()


def test_slide_batch_size_above_30_is_rejected(monkeypatch):
    monkeypatch.setenv("SLIDE_BATCH_SIZE", "31")
    with pytest.raises(RuntimeError, match="SLIDE_BATCH_SIZE must be an integer between 1 and 30"):
        Settings.from_env()


# ---------------------------------------------------------------------------
# _custom_prompts_for_batch – Custom-Prompt-Behandlung
# ---------------------------------------------------------------------------

class TestCustomPromptsForBatch:
    """Testet _custom_prompts_for_batch() für Fragen (SKELETON / {{count}})."""

    STAGE = "SKELETON"
    PLACEHOLDER = "{{count}}"

    def _call(self, custom_prompts, batch_total):
        return _custom_prompts_for_batch(
            custom_prompts,
            batch_total=batch_total,
            stage=self.STAGE,
            count_placeholder=self.PLACEHOLDER,
        )

    # --- Kein Custom Prompt übergeben ---

    def test_none_returns_none_for_single_batch(self):
        assert self._call(None, batch_total=1) is None

    def test_none_returns_none_for_multiple_batches(self):
        assert self._call(None, batch_total=3) is None

    def test_empty_dict_returns_empty_dict_for_single_batch(self):
        result = self._call({}, batch_total=1)
        assert result == {}

    def test_empty_dict_returns_empty_dict_for_multiple_batches(self):
        result = self._call({}, batch_total=3)
        assert result == {}

    # --- Ein einzelner Batch (batch_total == 1) ---

    def test_prompt_without_placeholder_is_kept_for_single_batch(self):
        prompts = {self.STAGE: "Erstelle Fragen zum Thema {{topic}}."}
        result = self._call(prompts, batch_total=1)
        assert result is prompts

    def test_prompt_with_placeholder_is_kept_for_single_batch(self):
        prompts = {self.STAGE: f"Erstelle {self.PLACEHOLDER} Fragen."}
        result = self._call(prompts, batch_total=1)
        assert result is prompts

    def test_other_stages_are_untouched_for_single_batch(self):
        prompts = {"CONTENT": "Schreibe Inhalte.", self.STAGE: "x"}
        result = self._call(prompts, batch_total=1)
        assert result["CONTENT"] == "Schreibe Inhalte."

    # --- Mehrere Batches: Prompt mit Platzhalter bleibt erhalten ---

    def test_prompt_with_placeholder_is_kept_for_multiple_batches(self):
        prompts = {self.STAGE: f"Erstelle {self.PLACEHOLDER} Fragen zum Thema {{{{topic}}}}."}
        result = self._call(prompts, batch_total=2)
        assert result[self.STAGE] == prompts[self.STAGE]

    def test_prompt_with_placeholder_returns_same_dict_for_multiple_batches(self):
        prompts = {self.STAGE: f"Thema {{{{topic}}}}, Anzahl {self.PLACEHOLDER}."}
        result = self._call(prompts, batch_total=3)
        assert result is prompts

    def test_other_stage_without_placeholder_stays_in_multi_batch(self):
        """Nur der betroffene Stage-Schlüssel wird entfernt, nicht andere."""
        prompts = {
            self.STAGE: f"Anzahl {self.PLACEHOLDER}.",
            "CONTENT": "Inhalte ohne Platzhalter.",
        }
        result = self._call(prompts, batch_total=2)
        assert "CONTENT" in result
        assert result["CONTENT"] == "Inhalte ohne Platzhalter."

    # --- Mehrere Batches: Prompt ohne Platzhalter wird entfernt ---

    def test_prompt_without_placeholder_is_removed_for_multiple_batches(self):
        prompts = {self.STAGE: "Erstelle Fragen zum Thema {{topic}}."}
        result = self._call(prompts, batch_total=2)
        assert self.STAGE not in result

    def test_prompt_without_placeholder_removal_preserves_other_stages(self):
        prompts = {
            self.STAGE: "Kein Platzhalter.",
            "CONTENT": "Inhalte.",
            "IMPROVE": "Verbessern.",
        }
        result = self._call(prompts, batch_total=2)
        assert self.STAGE not in result
        assert result["CONTENT"] == "Inhalte."
        assert result["IMPROVE"] == "Verbessern."

    def test_removal_returns_new_dict_not_original(self):
        """Das Eingabe-Dict wird nicht verändert."""
        prompts = {self.STAGE: "Kein Platzhalter."}
        result = self._call(prompts, batch_total=2)
        assert result is not prompts

    # --- Eingabedaten werden nicht verändert ---

    def test_original_dict_is_not_mutated_when_stage_is_removed(self):
        prompts = {self.STAGE: "Kein Platzhalter.", "CONTENT": "Inhalte."}
        original_keys = set(prompts.keys())
        self._call(prompts, batch_total=2)
        assert set(prompts.keys()) == original_keys

    def test_original_dict_is_not_mutated_when_prompt_is_kept(self):
        prompts = {self.STAGE: f"Anzahl {self.PLACEHOLDER}.", "CONTENT": "Inhalte."}
        original = dict(prompts)
        self._call(prompts, batch_total=2)
        assert prompts == original

    def test_original_dict_is_not_mutated_for_single_batch(self):
        prompts = {self.STAGE: "Kein Platzhalter."}
        original = dict(prompts)
        self._call(prompts, batch_total=1)
        assert prompts == original

    # --- Stage nicht im Dict vorhanden ---

    def test_missing_stage_key_returns_same_dict_for_multiple_batches(self):
        prompts = {"CONTENT": "Inhalte."}
        result = self._call(prompts, batch_total=3)
        assert result is prompts

    def test_missing_stage_key_for_single_batch_returns_same_dict(self):
        prompts = {"CONTENT": "Inhalte."}
        result = self._call(prompts, batch_total=1)
        assert result is prompts

    # --- Randfall: batch_total == 1 ignoriert den Platzhalter-Check ---

    def test_batch_total_one_never_removes_prompt(self):
        prompts = {self.STAGE: "Ohne Platzhalter, aber batch_total=1."}
        result = self._call(prompts, batch_total=1)
        assert self.STAGE in result


@pytest.fixture
def slide_batch_io(monkeypatch):
    persistence = FakeSlidesGenerationPersistence()
    update_job = Mock()
    monkeypatch.setattr(slides_orchestrator, "SqlSlidesGenerationPersistence", lambda: persistence)
    monkeypatch.setattr(batch_runner, "create_generation_request_db", Mock(return_value=persistence.request))
    monkeypatch.setattr(batch_runner, "create_provider", Mock(return_value=object()))
    monkeypatch.setattr(batch_runner, "update_job", update_job)
    return persistence, update_job


async def _run_slide_batches(slide_count, monkeypatch, slide_batch_io, *, batch_size=10, retry_last=False):
    monkeypatch.setattr(batch_runner.settings, "slide_batch_size", batch_size)
    monkeypatch.setattr(batch_runner.settings, "question_batch_size", 50)
    persistence, update_job = slide_batch_io
    outline = [
        {"position": position, "slide_type": "content", "title": f"Folie {position}"}
        for position in range(1, slide_count + 1)
    ]
    outline[0]["slide_type"] = "title"
    outline[-1]["slide_type"] = "closing"
    chunks = [outline[i:i + batch_size] for i in range(0, slide_count, batch_size)]
    responses = [json.dumps(outline)]
    for index, chunk in enumerate(chunks):
        if retry_last and index == len(chunks) - 1:
            responses.append(RuntimeError("Geplanter Batch-Fehler"))

        content = []
        for slide in chunk:
            slide_type = slide["slide_type"]
            bullet_count = {"title": 1, "content": 3, "closing": 2}[slide_type]
            bullet = "Tabellen speichern strukturierte Daten in Zeilen und Spalten einer relationalen Datenbank"
            content.append({
                **slide,
                "bullets": [bullet] * bullet_count,
                "examples": ["Kundentabelle mit Kundennummer."] if slide_type == "content" else [],
            })
        responses.extend([json.dumps(content)] * 2)

    runner = FakeStageRunner(responses)
    for service in (slides_outline_service, slides_content_service, slides_improve_service):
        monkeypatch.setattr(service, "run_stage", runner)

    custom_outline = f"Erstelle {slide_count} Folien."
    request = SlidesGenerateRequest(
        topic="Datenbanken",
        slide_count=slide_count,
        custom_prompts={"SLIDES_OUTLINE": custom_outline},
        upload_document_id=uuid4(),
    )
    progress = ProgressRecorder()
    slides, request_id = await batch_runner.run_slide_batches(
        uuid4(), request, uuid4(), db=None, on_progress=progress,
    )

    assert request_id == persistence.request.id
    stored_request = batch_runner.create_generation_request_db.call_args.args[1]
    assert stored_request.upload_document_id == request.upload_document_id
    assert all(call.request_id == request_id for call in runner.calls)
    assert [slide["position"] for slide in slides] == list(range(1, slide_count + 1))
    assert [slide["slide_type"] for slide in slides] == [item["slide_type"] for item in outline]
    assert [[slide["position"] for slide in call.slides] for call in persistence.store_calls] == [
        [slide["position"] for slide in chunk] for chunk in chunks
    ]
    if len(chunks) == 1:
        progress.assert_progress([33, 66, 100])
    else:
        # Nach jedem fertigen Batch beginnt in der Anzeige der nächste Teil bei 0.
        progress.assert_progress([100] + [66, 0] * (len(chunks) - 1) + [66, 100])
    assert runner.calls[0].custom_prompt == custom_outline
    assert runner.calls[0].context["slide_count"] == slide_count

    expected_chunks = chunks + chunks[-1:] if retry_last else chunks
    content_calls = [call for call in runner.calls if call.stage == "SLIDES_CONTENT"]
    assert [json.loads(call.context["outline_data"]) for call in content_calls] == expected_chunks
    assert all(json.loads(call.context["full_outline_data"]) == outline for call in content_calls)
    assert [call.context["slide_count"] for call in content_calls] == [len(chunk) for chunk in expected_chunks]

    expected_stages = ["SLIDES_OUTLINE"]
    for index in range(len(chunks)):
        if retry_last and index == len(chunks) - 1:
            expected_stages.append("SLIDES_CONTENT")
        expected_stages.extend(["SLIDES_CONTENT", "SLIDES_IMPROVE"])
    assert [call.stage for call in runner.calls] == expected_stages

    status_updates = [call.kwargs for call in update_job.call_args_list]
    # Bei mehreren Batches ist die Gliederung ein eigener Teil.
    part_total = len(chunks) + 1 if len(chunks) > 1 else 1
    assert {fields["batch_total"] for fields in status_updates} == {part_total}
    assert [fields["stage_label"] for fields in status_updates if "stage_label" in fields and not fields.get("batch_retrying")] == [
        "Gliederung wird erstellt", *["Folieninhalte werden generiert"] * len(chunks)
    ]
    overall = [(fields["batch_current"] - 1) * 100 + fields["progress"] for fields in status_updates]
    assert overall == sorted(overall)
    assert (overall[0], overall[-1]) == (0, part_total * 100)
    retry_updates = [fields for fields in status_updates if "fehlgeschlagen" in fields.get("stage_label", "")]
    assert len(retry_updates) == int(retry_last)
    if retry_last:
        assert retry_updates[0]["progress"] == 0
        assert "Teil 3 von 3" in retry_updates[0]["stage_label"]
    assert status_updates[-1]["batch_retrying"] is False
    assert status_updates[-1]["result_data"]["slides"] == slides


@pytest.mark.parametrize("slide_count", [10, 11, 21, 50])
async def test_slide_batches_share_one_outline(slide_count, monkeypatch, slide_batch_io):
    await _run_slide_batches(slide_count, monkeypatch, slide_batch_io)


async def test_slide_batch_retry_reuses_outline_slice(monkeypatch, slide_batch_io):
    await _run_slide_batches(11, monkeypatch, slide_batch_io, retry_last=True)


@pytest.mark.parametrize("batch_size", [1, 4, 30])
async def test_slides_use_configured_batch_size(batch_size, monkeypatch, slide_batch_io):
    await _run_slide_batches(11, monkeypatch, slide_batch_io, batch_size=batch_size)


async def test_questions_use_question_batch_size(monkeypatch):
    monkeypatch.setattr(batch_runner.settings, "question_batch_size", 4)
    monkeypatch.setattr(batch_runner.settings, "slide_batch_size", 2)
    monkeypatch.setattr(batch_runner, "create_provider", Mock())
    monkeypatch.setattr(batch_runner, "update_job", Mock())
    monkeypatch.setattr(batch_runner, "generate_duplicate_replacements", AsyncMock(return_value={}))
    generate = AsyncMock(return_value=Mock(questions=[]))
    monkeypatch.setattr(batch_runner, "generate_questions", generate)

    await batch_runner.run_question_batches(
        uuid4(), GenerateRequest(topic="Datenbanken", count=11), uuid4(),
        db=None, on_progress=Mock(), existing_request_id=uuid4(),
    )

    assert [call.args[0].count for call in generate.await_args_list] == [4, 4, 3]


@pytest.mark.parametrize(("count", "expected_parts"), [
    (10, [(1, 1, "Grundstruktur wird erstellt")]),
    (11, [
        (1, 3, "Grundstruktur wird erstellt"),
        (2, 3, "Grundstruktur wird erstellt"),
        (3, 3, "Doppelte Fragen werden ersetzt"),
    ]),
])
async def test_several_batches_end_with_one_duplicate_check(monkeypatch, count, expected_parts):
    monkeypatch.setattr(batch_runner.settings, "question_batch_size", 10)
    monkeypatch.setattr(batch_runner, "create_provider", Mock())
    update_job = Mock()
    monkeypatch.setattr(batch_runner, "update_job", update_job)
    monkeypatch.setattr(batch_runner, "generate_questions", AsyncMock(return_value=Mock(questions=[])))
    deduplicate = AsyncMock(return_value={})
    monkeypatch.setattr(batch_runner, "generate_duplicate_replacements", deduplicate)

    await batch_runner.run_question_batches(
        uuid4(), GenerateRequest(topic="Datenbanken", count=count), uuid4(),
        db=None, on_progress=Mock(), existing_request_id=uuid4(),
    )

    starts = [call.kwargs for call in update_job.call_args_list if "stage_label" in call.kwargs]
    assert [(s["batch_current"], s["batch_total"], s["stage_label"]) for s in starts] == expected_parts
    assert {s["progress"] for s in starts} == {0}
    assert deduplicate.await_count == len(expected_parts) // 2


@pytest.fixture
def question_batches(monkeypatch):
    """Startet run_question_batches mit Batches zu je 10 Fragen und zeichnet die Statusmeldungen auf."""
    update_job = Mock()
    monkeypatch.setattr(batch_runner.settings, "question_batch_size", 10)
    monkeypatch.setattr(batch_runner, "create_provider", Mock())
    monkeypatch.setattr(batch_runner, "update_job", update_job)
    monkeypatch.setattr(batch_runner, "generate_duplicate_replacements", AsyncMock(return_value={}))

    async def run(generate, *, count, concurrency=3, provider="openai"):
        monkeypatch.setattr(batch_runner.settings, "question_batch_concurrency", concurrency)
        monkeypatch.setattr(batch_runner, "generate_questions", generate)
        return await batch_runner.run_question_batches(
            uuid4(), GenerateRequest(topic="Datenbanken", count=count, provider=provider), uuid4(),
            db=Mock(), on_progress=Mock(), existing_request_id=uuid4(),
        )

    run.update_job = update_job
    return run


def _response(name):
    return Mock(questions=[Mock(model_dump=Mock(return_value={"id": name}))])


@pytest.mark.parametrize(("provider", "concurrency", "expected"), [
    ("openai", 3, 3),
    ("openai", 1, 1),
    ("openai", 10, 5),
    ("ollama", 3, 1),
])
async def test_question_batches_run_in_parallel_up_to_the_limit(question_batches, provider, concurrency, expected):
    active = most_active = 0

    async def generate(req, db, **kwargs):
        nonlocal active, most_active
        active += 1
        most_active = max(most_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return _response("frage")

    questions, _ = await question_batches(generate, count=50, concurrency=concurrency, provider=provider)

    assert most_active == expected
    assert len(questions) == 5


async def test_progress_adds_up_all_parallel_batches(question_batches):
    async def generate(req, db, *, on_progress, **kwargs):
        for progress in (33, 66, 100):
            await asyncio.sleep(0)
            on_progress(progress, "Fragen werden optimiert")
        return _response("frage")

    await question_batches(generate, count=30)

    updates = [call.kwargs for call in question_batches.update_job.call_args_list]
    overall = [(fields["batch_current"] - 1) * 100 + fields["progress"] for fields in updates if "progress" in fields]
    assert overall == sorted(overall)
    assert {33, 66, 99, 132, 300} <= set(overall)
    assert all(0 <= fields["progress"] <= 100 for fields in updates if "progress" in fields)


async def test_only_the_failed_batch_is_repeated(question_batches):
    calls = []

    async def generate(req, db, *, on_progress, **kwargs):
        calls.append(req.count)
        if calls.count(5) == 1 and req.count == 5:
            raise RuntimeError("Geplanter Fehler")
        await asyncio.sleep(0)
        on_progress(50, "Inhalte werden generiert")
        return _response(f"batch-{req.count}")

    questions, _ = await question_batches(generate, count=15)

    assert sorted(calls) == [5, 5, 10]
    assert sorted(question["id"] for question in questions) == ["batch-10", "batch-5"]
    updates = [call.kwargs for call in question_batches.update_job.call_args_list]
    assert any("Teil 2 von 3 fehlgeschlagen" in fields.get("stage_label", "") for fields in updates)
    flags = [fields["batch_retrying"] for fields in updates if "batch_retrying" in fields]
    assert True in flags
    assert flags[-1] is False


@pytest.mark.parametrize(("error", "expected"), [
    (RuntimeError("Geplanter Fehler"), batch_runner.BatchFailedError),
    (batch_runner.JobCancelledError(), batch_runner.JobCancelledError),
])
async def test_failure_or_cancellation_stops_the_other_batches(question_batches, error, expected):
    stopped = []

    async def generate(req, db, **kwargs):
        if req.count == 5:
            await asyncio.sleep(0)
            raise error
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.append(req.count)
            raise

    with pytest.raises(expected):
        await asyncio.wait_for(question_batches(generate, count=25), timeout=5)

    assert stopped == [10, 10]


@pytest.fixture
def slide_batches(monkeypatch):
    """Startet run_slide_batches mit Batches zu je 10 Folien; generate ersetzt generate_slides."""
    monkeypatch.setattr(batch_runner.settings, "slide_batch_size", 10)
    monkeypatch.setattr(batch_runner, "create_provider", Mock())
    monkeypatch.setattr(batch_runner, "update_job", Mock())

    async def run(generate, *, slide_count, concurrency=3, provider="openai"):
        outline = [{"position": position} for position in range(1, slide_count + 1)]
        monkeypatch.setattr(batch_runner.settings, "slide_batch_concurrency", concurrency)
        monkeypatch.setattr(batch_runner, "generate_slides_outline", AsyncMock(return_value=outline))
        monkeypatch.setattr(batch_runner, "generate_slides", generate)
        slides, _ = await asyncio.wait_for(batch_runner.run_slide_batches(
            uuid4(), SlidesGenerateRequest(topic="Datenbanken", slide_count=slide_count, provider=provider),
            uuid4(), db=Mock(), on_progress=Mock(), existing_request_id=uuid4(),
        ), timeout=5)
        return slides

    return run


def _slide_response(slides):
    return Mock(slides=[Mock(model_dump=Mock(return_value=slide)) for slide in slides])


@pytest.mark.parametrize(("provider", "concurrency", "expected"), [
    ("openai", 3, 3), ("openai", 1, 1), ("openai", 10, 5), ("ollama", 3, 1),
])
async def test_slide_batches_run_in_parallel_and_compare_with_earlier_slides(
    slide_batches, provider, concurrency, expected,
):
    active = most_active = 0
    earlier_positions = {}

    async def generate(req, db, *, outline, get_earlier_slides, **kwargs):
        nonlocal active, most_active
        active += 1
        most_active = max(most_active, active)
        # Spätere Batches sind früher fertig und müssen trotzdem auf die vorderen warten.
        await asyncio.sleep(0.01 / outline[0]["position"])
        earlier = await get_earlier_slides(outline)
        earlier_positions[outline[0]["position"]] = [slide["position"] for slide in earlier]
        active -= 1
        return _slide_response(outline)

    slides = await slide_batches(generate, slide_count=50, concurrency=concurrency, provider=provider)

    assert most_active == expected
    assert earlier_positions == {start: list(range(1, start)) for start in (1, 11, 21, 31, 41)}
    assert [slide["position"] for slide in slides] == list(range(1, 51))


async def test_later_slide_batch_waits_for_the_retry_of_an_earlier_one(slide_batches):
    calls = []

    async def generate(req, db, *, outline, get_earlier_slides, **kwargs):
        first = outline[0]["position"]
        calls.append(first)
        if calls == [1]:
            raise RuntimeError("Geplanter Fehler")
        earlier = await get_earlier_slides([{**slide, "version": calls.count(first)} for slide in outline])
        return _slide_response([{**slide, "earlier": len(earlier)} for slide in outline])

    slides = await slide_batches(generate, slide_count=20)

    assert sorted(calls) == [1, 1, 11]
    assert [slide["earlier"] for slide in slides] == [0] * 10 + [10] * 10


async def test_failed_slide_batch_stops_batches_waiting_for_it(slide_batches):
    async def generate(req, db, *, outline, get_earlier_slides, **kwargs):
        if outline[0]["position"] == 1:
            await asyncio.sleep(0)
            raise RuntimeError("Geplanter Fehler")
        await get_earlier_slides(outline)
        raise AssertionError("Der zweite Batch darf ohne den ersten nicht weiterlaufen")

    with pytest.raises(batch_runner.BatchFailedError, match="Batch 1 von 2"):
        await slide_batches(generate, slide_count=20)
