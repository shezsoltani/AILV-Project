"""Unit-Tests für die einfache Duplikatsprüfung (ohne DB/LLM)."""

from datetime import datetime, timezone
from uuid import uuid4

from app.services.archive.duplicate_check import (
    TextCandidate,
    annotate_drafts,
    normalize_question_text,
    texts_are_duplicates,
)


def test_identical_texts_are_duplicates():
    assert texts_are_duplicates("Was ist SQL?", "Was ist SQL?")
    assert normalize_question_text("Was ist SQL?") == normalize_question_text("Was ist SQL?")


def test_case_whitespace_and_punctuation_differences():
    assert texts_are_duplicates("Was ist SQL?", "was ist sql")
    assert texts_are_duplicates("Was   ist\nSQL?", "was ist sql!")
    assert texts_are_duplicates("Hallo Welt?", "Hallo, Welt")


def test_different_questions_are_not_duplicates():
    assert not texts_are_duplicates("Was ist SQL?", "Was ist NoSQL?")
    assert not texts_are_duplicates("C++ Grundlagen", "C Grundlagen")


def test_empty_texts_are_not_duplicates():
    assert not texts_are_duplicates("", "")
    assert not texts_are_duplicates("   ", "???")
    assert not texts_are_duplicates(None, None)
    assert not texts_are_duplicates("Was ist SQL?", "")
    assert normalize_question_text("") == ""
    assert normalize_question_text("  !?  ") == ""


def test_duplicates_among_drafts():
    first_id, second_id = uuid4(), uuid4()
    earlier = datetime(2024, 1, 1, tzinfo=timezone.utc)
    later = datetime(2024, 1, 2, tzinfo=timezone.utc)
    drafts = [
        TextCandidate(id=first_id, text="Gleiche Frage?", created_at=earlier),
        TextCandidate(id=second_id, text="gleiche frage", created_at=later),
    ]

    result = annotate_drafts(drafts)

    assert result[first_id] is None
    assert result[second_id] is not None
    assert result[second_id].kind == "draft"
    assert result[second_id].id == first_id


def test_match_with_existing_question():
    draft_id, existing_id = uuid4(), uuid4()
    result = annotate_drafts(
        [TextCandidate(id=draft_id, text="Was ist SQL?")],
        existing=[TextCandidate(id=existing_id, text="was ist sql!")],
    )

    assert result[draft_id].kind == "existing"
    assert result[draft_id].id == existing_id


def test_match_with_original_question():
    draft_id, original_id, other_id = uuid4(), uuid4(), uuid4()
    result = annotate_drafts(
        [TextCandidate(id=draft_id, text="Originalfrage?")],
        existing=[
            TextCandidate(id=original_id, text="originalfrage"),
            TextCandidate(id=other_id, text="originalfrage"),
        ],
        original_id=original_id,
    )

    assert result[draft_id].kind == "original"
    assert result[draft_id].id == original_id


def test_original_has_priority_over_draft_and_existing():
    draft_a, draft_b = uuid4(), uuid4()
    original_id = uuid4()
    earlier = datetime(2024, 1, 1, tzinfo=timezone.utc)
    later = datetime(2024, 1, 2, tzinfo=timezone.utc)

    result = annotate_drafts(
        [
            TextCandidate(id=draft_a, text="Gleiche Frage", created_at=earlier),
            TextCandidate(id=draft_b, text="gleiche frage?", created_at=later),
        ],
        existing=[TextCandidate(id=original_id, text="gleiche frage!")],
        original_id=original_id,
    )

    assert result[draft_a].kind == "original"
    assert result[draft_a].id == original_id
    assert result[draft_b].kind == "original"
    assert result[draft_b].id == original_id


def test_unrelated_draft_remains_unmarked():
    draft_id = uuid4()
    result = annotate_drafts(
        [TextCandidate(id=draft_id, text="Eine ganz andere Frage")],
        existing=[TextCandidate(id=uuid4(), text="Was ist SQL?")],
    )

    assert result[draft_id] is None
