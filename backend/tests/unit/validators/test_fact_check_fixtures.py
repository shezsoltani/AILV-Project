"""Prüft die Testunterlagen aus SCRUM-66 (tests/fixtures/fact_check)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from app.services.context_upload.pdf_service import (
    MAX_EXTRACTED_TEXT_LENGTH,
    extract_text_from_pdf,
)
from app.services.validators.fact_check_validator import validate_fact_check

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "fact_check"
NAMES = ["datenbanken_de", "netzwerke_de", "operating_systems_en"]


def _load(name):
    doc = (FIXTURES / f"doc_{name}.txt").read_text(encoding="utf-8")
    questions = json.loads((FIXTURES / f"questions_{name}.json").read_text(encoding="utf-8"))
    expected = json.loads((FIXTURES / f"expected_{name}.json").read_text(encoding="utf-8"))
    return doc, questions, expected


@pytest.mark.parametrize("name", NAMES)
def test_expected_results_are_valid_for_txt(name):
    doc, questions, expected = _load(name)
    assert len(doc) < MAX_EXTRACTED_TEXT_LENGTH
    validate_fact_check(expected, questions, doc)


@pytest.mark.parametrize("name", NAMES)
def test_expected_results_are_valid_for_pdf_text(name):
    _, questions, expected = _load(name)
    text, truncated = extract_text_from_pdf((FIXTURES / f"doc_{name}.pdf").read_bytes())
    assert not truncated
    validate_fact_check(expected, questions, text)


@pytest.mark.parametrize("name", NAMES)
def test_questions_have_app_format(name):
    _, questions, _ = _load(name)
    for question in questions:
        assert {"id", "type", "difficulty", "stem"} <= question.keys()


def test_every_status_occurs_several_times():
    counts = Counter(item["status"] for name in NAMES for item in _load(name)[2])
    assert sum(counts.values()) == 18
    for status in ("supported", "partially_supported", "not_supported"):
        assert counts[status] >= 2, status
