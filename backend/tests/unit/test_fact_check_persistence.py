"""Unit-Tests für Fact-Checking-Modelle, Persistenz, Finalisierung und Archiv-Invalidierung (SCRUM-63)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.archive_models import ArchiveQuestionUpdate
from app.models.finalization_models import FinalQuestion, FinalizeQuestionsRequest
from app.models.generate_models import (
    FactCheckResult,
    GeneratedQuestion,
    GenerateRequest,
    MANUAL_EDIT_FACT_CHECK_NOTE,
    manual_edit_fact_check,
)
from app.persistence.generated_questions_repo import store_generated_questions
from app.services.archive.archive_read_service import get_questions_for_request
from app.services.archive.archive_update_service import update_questions_for_request
from app.services.finalization.finalize_service import finalize_questions
from app.services.generation import orchestrator
from fakes.fake_generation_persistence import FakeQuestionGenerationPersistence


SUPPORTED_FC = {
    "status": "supported",
    "evidence": ["Die erste Normalform verlangt atomare Attributwerte."],
    "note": "Wörtlich durch die Unterlagen belegt.",
}

PARTIAL_FC = {
    "status": "partially_supported",
    "evidence": ["Tabellen bestehen aus Zeilen und Spalten."],
    "note": "Nur der erste Teil der Aussage ist belegt.",
}


def _make_orm_draft(request_id, prompt_id=None, **overrides):
    defaults = dict(
        id=uuid4(),
        request_id=request_id,
        prompt_id=prompt_id or uuid4(),
        stage="IMPROVE",
        type="SCQ",
        difficulty="easy",
        stem="Was verlangt die 1NF?",
        choices=["Atomare Attributwerte", "Verschlüsselung"],
        correct_index=0,
        correct_indices=None,
        answer=None,
        rationale="Alle Attribute müssen atomar sein.",
        fact_check=dict(SUPPORTED_FC),
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_archive_question(request_id, **overrides):
    defaults = dict(
        id=uuid4(),
        request_id=request_id,
        type="SCQ",
        difficulty="easy",
        stem="Was verlangt die 1NF?",
        choices=["Atomare Attributwerte", "Verschlüsselung"],
        correct_index=0,
        correct_indices=None,
        answer=None,
        rationale="Alle Attribute müssen atomar sein.",
        fact_check=dict(SUPPORTED_FC),
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_archive_request(request_id=None):
    return SimpleNamespace(
        id=request_id or uuid4(),
        user_id=uuid4(),
        topic="Normalformen",
        language="de",
        types=["SCQ"],
    )


# ---------------------------------------------------------------------------
# Pydantic-Modelle
# ---------------------------------------------------------------------------


class TestFactCheckModels:
    @pytest.mark.parametrize(
        "status",
        ["supported", "partially_supported", "not_supported", "not_checked"],
    )
    def test_fact_check_result_accepts_all_defined_statuses(self, status):
        fc = FactCheckResult(status=status, evidence=[], note="Hinweis")
        assert fc.status == status
        assert fc.evidence == []
        assert fc.note == "Hinweis"

    def test_fact_check_result_allows_optional_note_and_default_evidence(self):
        fc = FactCheckResult(status="not_checked")
        assert fc.evidence == []
        assert fc.note is None

    def test_fact_check_result_rejects_invalid_status(self):
        with pytest.raises(ValidationError):
            FactCheckResult(status="verified", evidence=[], note="Ungültig")

    def test_generated_question_defaults_fact_check_to_none(self):
        q = GeneratedQuestion(question="Frage?", type="SCQ", difficulty="easy")
        assert q.fact_check is None

    def test_generated_question_parses_fact_check_dict(self):
        q = GeneratedQuestion(
            question="Frage?",
            type="SCQ",
            difficulty="easy",
            fact_check=SUPPORTED_FC,
        )
        assert isinstance(q.fact_check, FactCheckResult)
        assert q.fact_check.status == "supported"
        assert q.fact_check.evidence == SUPPORTED_FC["evidence"]
        assert q.fact_check.note == SUPPORTED_FC["note"]


# ---------------------------------------------------------------------------
# store_generated_questions
# ---------------------------------------------------------------------------


class TestStoreGeneratedQuestions:
    def test_stores_fact_check_dict_model_and_none(self):
        db = MagicMock()
        request_id = uuid4()
        prompt_id = uuid4()

        questions_input = [
            {
                "type": "SCQ",
                "difficulty": "easy",
                "stem": "Mit Dict",
                "choices": ["A", "B"],
                "correct_index": 0,
                "rationale": "Grund",
                "fact_check": SUPPORTED_FC,
            },
            {
                "type": "SCQ",
                "difficulty": "medium",
                "stem": "Mit Pydantic-Modell",
                "choices": ["A", "B"],
                "correct_index": 1,
                "rationale": "Grund",
                "fact_check": FactCheckResult(**PARTIAL_FC),
            },
            {
                "type": "SHORT_ANSWER",
                "difficulty": "hard",
                "stem": "Ohne Fact-Check",
                "answer": "Antwort",
                "rationale": "Grund",
            },
        ]

        objs = store_generated_questions(
            db,
            request_id=request_id,
            prompt_id=prompt_id,
            stage="IMPROVE",
            questions=questions_input,
        )

        assert len(objs) == 3
        assert objs[0].fact_check == SUPPORTED_FC
        assert objs[0].fact_check is not SUPPORTED_FC  # Kopie, keine geteilte Referenz
        assert objs[1].fact_check == PARTIAL_FC
        assert objs[2].fact_check is None
        db.add_all.assert_called_once_with(objs)
        db.commit.assert_called_once()


# ---------------------------------------------------------------------------
# Orchestrator (liefert fact_check in GenerateResponse -> GET /api/jobs/{id})
# ---------------------------------------------------------------------------


class TestOrchestratorFactCheckMapping:
    async def test_orchestrator_maps_fact_check_and_none(self, monkeypatch):
        skeleton = [
            {"id": "q1", "type": "SCQ", "difficulty": "easy"},
            {"id": "q2", "type": "SHORT_ANSWER", "difficulty": "easy"},
        ]
        improved = [
            {
                "id": "q1",
                "type": "SCQ",
                "difficulty": "easy",
                "stem": "Frage mit Beleg",
                "choices": ["A", "B"],
                "correct_index": 0,
                "rationale": "Begründung",
                "fact_check": SUPPORTED_FC,
            },
            {
                "id": "q2",
                "type": "SHORT_ANSWER",
                "difficulty": "easy",
                "stem": "Frage ohne Beleg",
                "answer": "Antwort",
                "rationale": "Begründung",
            },
        ]
        monkeypatch.setattr(orchestrator, "generate_valid_skeleton", AsyncMock(return_value=skeleton))
        monkeypatch.setattr(orchestrator, "generate_valid_content", AsyncMock(return_value=improved))
        async def improve(*, on_prompt_used, **kwargs):
            on_prompt_used(uuid4())
            return improved

        monkeypatch.setattr(orchestrator, "generate_valid_improved_content", improve)

        fake = FakeQuestionGenerationPersistence()
        req = GenerateRequest(topic="Normalformen", count=2)
        response = await orchestrator.generate_questions(
            req, db=None, user_id=uuid4(), persistence=fake
        )

        assert len(response.questions) == 2
        assert response.questions[0].fact_check == FactCheckResult(**SUPPORTED_FC)
        assert response.questions[1].fact_check is None
        dumped = [q.model_dump(mode="json") for q in response.questions]
        assert dumped[0]["fact_check"] == SUPPORTED_FC
        assert dumped[1]["fact_check"] is None


# ---------------------------------------------------------------------------
# Finalisierung (finalize_service)
# ---------------------------------------------------------------------------


class TestFinalizeFactCheck:
    def _run_finalize(self, drafts, final_questions):
        db = MagicMock()
        added = []
        req = FinalizeQuestionsRequest(
            request_id=drafts[0].request_id,
            questions=final_questions,
        )
        with (
            patch(
                "app.services.finalization.finalize_service.get_generated_questions_by_request",
                return_value=drafts,
            ),
            patch(
                "app.services.finalization.finalize_service.add_final_question",
                side_effect=lambda _db, question: added.append(question),
            ),
            patch(
                "app.services.finalization.finalize_service.delete_generated_questions_by_request"
            ),
        ):
            count = finalize_questions(db=db, req=req)
        return count, added

    def test_copies_fact_check_when_draft_unchanged(self):
        request_id = uuid4()
        draft = _make_orm_draft(request_id, fact_check=SUPPORTED_FC)
        count, added = self._run_finalize(
            [draft], [FinalQuestion(generated_question_id=draft.id)]
        )
        assert count == 1
        assert added[0].fact_check == SUPPORTED_FC

    def test_copies_none_when_draft_has_no_fact_check_even_if_edited(self):
        request_id = uuid4()
        draft = _make_orm_draft(request_id, fact_check=None)
        count, added = self._run_finalize(
            [draft],
            [FinalQuestion(generated_question_id=draft.id, stem="Geänderter Fragetext")],
        )
        assert count == 1
        assert added[0].fact_check is None

    @pytest.mark.parametrize(
        "field,value",
        [
            ("stem", "Geänderter Fragetext"),
            ("choices", ["Neue Option A", "Verschlüsselung"]),
            ("correct_index", 1),
            ("correct_indices", [0, 1]),
            ("answer", "Neue Musterantwort"),
            ("rationale", "Neue Begründung"),
        ],
    )
    def test_invalidates_fact_check_when_content_field_changes_before_finalize(self, field, value):
        request_id = uuid4()
        draft = _make_orm_draft(request_id, fact_check=SUPPORTED_FC)
        count, added = self._run_finalize(
            [draft],
            [FinalQuestion(generated_question_id=draft.id, **{field: value})],
        )
        assert count == 1
        assert added[0].fact_check == manual_edit_fact_check()
        assert added[0].fact_check["status"] == "not_checked"
        assert added[0].fact_check["evidence"] == []
        assert added[0].fact_check["note"] == MANUAL_EDIT_FACT_CHECK_NOTE

    def test_preserves_fact_check_when_only_difficulty_or_identical_values_sent(self):
        request_id = uuid4()
        draft = _make_orm_draft(request_id, fact_check=SUPPORTED_FC)
        count, added = self._run_finalize(
            [draft],
            [
                FinalQuestion(
                    generated_question_id=draft.id,
                    difficulty="hard",
                    stem=draft.stem,
                    choices=list(draft.choices),
                    correct_index=draft.correct_index,
                    rationale=draft.rationale,
                )
            ],
        )
        assert count == 1
        assert added[0].fact_check == SUPPORTED_FC


# ---------------------------------------------------------------------------
# Archiv lesen & bearbeiten
# ---------------------------------------------------------------------------


class TestArchiveFactCheck:
    def test_archive_read_returns_fact_check_and_none(self):
        req = _make_archive_request()
        q1 = _make_archive_question(req.id, fact_check=SUPPORTED_FC)
        q2 = _make_archive_question(req.id, fact_check=None)

        with (
            patch(
                "app.services.archive.archive_read_service.get_archive_questions",
                return_value=(req, [q1, q2]),
            ),
            patch(
                "app.services.archive.archive_read_service.get_course_ids_for_questions",
                return_value={},
            ),
        ):
            res = get_questions_for_request(MagicMock(), req.id)

        assert res.questions[0].fact_check == FactCheckResult(**SUPPORTED_FC)
        assert res.questions[1].fact_check is None

    @pytest.mark.parametrize(
        "qtype,existing_overrides,update_overrides",
        [
            ("SCQ", {}, {"question": "Neuer Fragetext?"}),
            ("SCQ", {}, {"choices": ["Geänderte Antwort", "Verschlüsselung"]}),
            ("SCQ", {}, {"correct_index": 1}),
            ("SCQ", {}, {"rationale": "Geänderte Begründung."}),
            (
                "MCQ",
                {"correct_index": None, "correct_indices": [0]},
                {"correct_index": None, "correct_indices": [0, 1]},
            ),
            (
                "SHORT_ANSWER",
                {"choices": None, "correct_index": None, "answer": "Alte Antwort"},
                {"choices": None, "correct_index": None, "answer": "Neue Antwort"},
            ),
        ],
    )
    def test_archive_update_invalidates_fact_check_on_content_edit(
        self, qtype, existing_overrides, update_overrides
    ):
        req = _make_archive_request()
        q = _make_archive_question(req.id, type=qtype, **existing_overrides)
        update_payload = dict(
            id=q.id,
            question=q.stem,
            difficulty=q.difficulty,
            choices=q.choices,
            correct_index=q.correct_index,
            correct_indices=q.correct_indices,
            answer=q.answer,
            rationale=q.rationale,
        )
        update_payload.update(update_overrides)
        update = ArchiveQuestionUpdate(**update_payload)

        captured = []

        def fake_repo_update(_db, items):
            captured.extend(items)
            for item, data in items:
                for k, v in data.items():
                    setattr(item, k, v)

        with (
            patch(
                "app.services.archive.archive_update_service.get_questions_by_request_id",
                side_effect=[[q], [q]],
            ),
            patch(
                "app.services.archive.archive_update_service.update_archive_questions",
                side_effect=fake_repo_update,
            ),
            patch(
                "app.services.archive.archive_update_service.get_course_ids_for_questions",
                return_value={},
            ),
        ):
            res = update_questions_for_request(MagicMock(), req, [update])

        assert captured[0][1]["fact_check"] == manual_edit_fact_check()
        assert res.questions[0].fact_check == FactCheckResult(**manual_edit_fact_check())

    def test_archive_update_keeps_fact_check_when_only_difficulty_changes(self):
        req = _make_archive_request()
        q = _make_archive_question(req.id, fact_check=SUPPORTED_FC)
        update = ArchiveQuestionUpdate(
            id=q.id,
            question=q.stem,
            difficulty="hard",
            choices=list(q.choices),
            correct_index=q.correct_index,
            rationale=q.rationale,
        )

        captured = []

        def fake_repo_update(_db, items):
            captured.extend(items)
            for item, data in items:
                for k, v in data.items():
                    setattr(item, k, v)

        with (
            patch(
                "app.services.archive.archive_update_service.get_questions_by_request_id",
                side_effect=[[q], [q]],
            ),
            patch(
                "app.services.archive.archive_update_service.update_archive_questions",
                side_effect=fake_repo_update,
            ),
            patch(
                "app.services.archive.archive_update_service.get_course_ids_for_questions",
                return_value={},
            ),
        ):
            res = update_questions_for_request(MagicMock(), req, [update])

        assert "fact_check" not in captured[0][1]
        assert res.questions[0].fact_check == FactCheckResult(**SUPPORTED_FC)

    def test_archive_update_keeps_none_when_unchecked_question_edited(self):
        req = _make_archive_request()
        q = _make_archive_question(req.id, fact_check=None)
        update = ArchiveQuestionUpdate(
            id=q.id,
            question="Neuer Fragetext?",
            difficulty=q.difficulty,
            choices=list(q.choices),
            correct_index=q.correct_index,
            rationale=q.rationale,
        )

        captured = []

        def fake_repo_update(_db, items):
            captured.extend(items)
            for item, data in items:
                for k, v in data.items():
                    setattr(item, k, v)

        with (
            patch(
                "app.services.archive.archive_update_service.get_questions_by_request_id",
                side_effect=[[q], [q]],
            ),
            patch(
                "app.services.archive.archive_update_service.update_archive_questions",
                side_effect=fake_repo_update,
            ),
            patch(
                "app.services.archive.archive_update_service.get_course_ids_for_questions",
                return_value={},
            ),
        ):
            res = update_questions_for_request(MagicMock(), req, [update])

        assert "fact_check" not in captured[0][1]
        assert res.questions[0].fact_check is None
