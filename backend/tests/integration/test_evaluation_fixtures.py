"""SCRUM-74: Die Test-Sets unter tests/fixtures/evaluation/ sind gültig und lassen sich importieren.

Prüft Format und Grenzen aus SCRUM-19, Sprache, Herkunft des Kontexts (SCRUM-66) und den
echten Import über die API. Keine KI-Aufrufe.
"""
import json
import re
from pathlib import Path

import pytest

from app.models.evaluation_models import (
    MAX_CONTEXT_LENGTH,
    MAX_ITEMS_PER_TEST_SET,
    EvaluationTestSetImport,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
EVALUATION_DIR = FIXTURES / "evaluation"
FACT_CHECK_DIR = FIXTURES / "fact_check"

# Datei -> (Sprache, Anzahl Fragen)
TEST_SETS = {
    "testset_grundlagen.json": ("de", 16),
    "testset_grundlagen_en.json": ("en", 8),
}

# Typische Wörter, um falsch einsortierte Sprachen zu erkennen.
GERMAN_WORDS = re.compile(r"\b(der|die|das|und|ist|nicht|eine?|welche|wie|was|wird|werden)\b", re.I)
ENGLISH_WORDS = re.compile(r"\b(the|and|is|are|what|which|of|does|a|an)\b", re.I)


def _load(name):
    return json.loads((EVALUATION_DIR / name).read_text(encoding="utf-8"))


def _source_documents():
    return {
        path.read_text(encoding="utf-8").strip()
        for path in FACT_CHECK_DIR.glob("doc_*.txt")
    }


def test_only_expected_files_exist():
    files = {p.name for p in EVALUATION_DIR.glob("*.json")}
    assert files == set(TEST_SETS)
    assert (EVALUATION_DIR / "README.md").is_file()


@pytest.mark.parametrize("name", sorted(TEST_SETS))
def test_file_is_valid_import(name):
    language, count = TEST_SETS[name]
    raw = _load(name)

    # Nur die Felder aus dem Epic, nichts, was der Import stillschweigend verwirft.
    assert set(raw) == {"name", "language", "description", "items"}
    assert all(set(item) == {"question", "expected_answer", "context"} for item in raw["items"])

    parsed = EvaluationTestSetImport.model_validate(raw)
    assert parsed.language == language
    assert len(parsed.items) == count <= MAX_ITEMS_PER_TEST_SET
    # Die Validierung verändert nichts: Texte sind schon sauber (keine Ränder, nichts leer).
    for original, item in zip(raw["items"], parsed.items):
        assert item.question == original["question"]
        assert item.expected_answer == original["expected_answer"]
        assert item.context == original["context"]
    assert parsed.name == raw["name"] and parsed.description == raw["description"]


@pytest.mark.parametrize("name", sorted(TEST_SETS))
def test_items_are_unique_and_well_formed(name):
    items = _load(name)["items"]

    questions = [item["question"].casefold() for item in items]
    assert len(questions) == len(set(questions)), "doppelte Frage"
    for item in items:
        assert item["question"].endswith("?")
        # Kurze Referenzantwort: ein bis drei Sätze, ein abschließender Punkt.
        answer = item["expected_answer"]
        assert answer.endswith(".")
        assert 1 <= len(re.findall(r"[.!?](\s|$)", answer)) <= 3
        assert len(answer) <= 300


@pytest.mark.parametrize("name", sorted(TEST_SETS))
def test_every_item_has_a_source_document_as_context(name):
    documents = _source_documents()
    for item in _load(name)["items"]:
        assert item["context"] in documents
        assert len(item["context"]) <= MAX_CONTEXT_LENGTH


@pytest.mark.parametrize("name", sorted(TEST_SETS))
def test_language_of_texts_matches_test_set(name):
    language, _ = TEST_SETS[name]
    for item in _load(name)["items"]:
        text = f"{item['question']} {item['expected_answer']}"
        german, english = len(GERMAN_WORDS.findall(text)), len(ENGLISH_WORDS.findall(text))
        if language == "de":
            assert german >= english, text
        else:
            assert english > german, text


def test_two_thirds_german_one_third_english():
    counts = {lang: n for lang, n in TEST_SETS.values()}
    assert counts["de"] == 2 * counts["en"]
    assert sum(counts.values()) >= 20


@pytest.mark.parametrize("name", sorted(TEST_SETS))
def test_file_imports_through_api(client, two_users, name):
    owner = two_users[0]["headers"]
    raw = _load(name)

    # Wie beim Hochladen einer Datei: rohe UTF-8-Bytes als Body.
    res = client.post(
        "/api/evaluation/test-sets/import",
        content=(EVALUATION_DIR / name).read_bytes(),
        headers={**owner, "Content-Type": "application/json"},
    )

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["name"] == raw["name"]
    assert body["language"] == raw["language"]
    assert body["item_count"] == len(raw["items"])
    assert [i["position"] for i in body["items"]] == list(range(1, len(raw["items"]) + 1))
    assert [i["question"] for i in body["items"]] == [i["question"] for i in raw["items"]]
    assert [i["expected_answer"] for i in body["items"]] == [i["expected_answer"] for i in raw["items"]]
    assert [i["context"] for i in body["items"]] == [i["context"] for i in raw["items"]]

    listing = client.get("/api/evaluation/test-sets", headers=owner).json()
    assert [(t["id"], t["item_count"]) for t in listing] == [(body["id"], len(raw["items"]))]
