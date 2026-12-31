"""SCRUM-73: Score-Berechnung der Evaluierung (Kosinus-Ähnlichkeit, Schwellwert, Ollama-Embeddings).

Keine echten Netzwerkaufrufe: Ollama wird mit httpx.MockTransport ersetzt.
"""
import json
import math

import httpx
import pytest

from app.config import _threshold_from_env
from app.services.evaluation.run_service import _clean_answer
from app.services.evaluation.scoring import (
    AnswerScorer,
    EmbeddingUnavailableError,
    OllamaEmbedder,
    cosine_similarity,
)


# ---------------------------------------------------------------------------
# Kosinus-Ähnlichkeit
# ---------------------------------------------------------------------------

def test_cosine_identical_vectors_is_one():
    assert cosine_similarity([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]) == pytest.approx(1.0)


def test_cosine_orthogonal_vectors_is_zero():
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_opposite_vectors_is_clamped_to_zero():
    assert cosine_similarity([1.0, 1.0], [-1.0, -1.0]) == 0.0


def test_cosine_partial_similarity():
    assert cosine_similarity([1.0, 0.0], [1.0, 1.0]) == pytest.approx(1 / math.sqrt(2))


@pytest.mark.parametrize("a,b", [
    ([1.0, 2.0], [1.0]),
    ([], []),
    ([0.0, 0.0], [1.0, 2.0]),
])
def test_cosine_rejects_unusable_vectors(a, b):
    with pytest.raises(EmbeddingUnavailableError):
        cosine_similarity(a, b)


# ---------------------------------------------------------------------------
# AnswerScorer: Schwellwert und Ausfall des Embedding-Modells
# ---------------------------------------------------------------------------

class MappedEmbedder:
    def __init__(self, vectors, error=None):
        self.vectors = vectors
        self.error = error
        self.calls = []

    async def embed(self, texts):
        self.calls.append(list(texts))
        if self.error:
            raise self.error
        return [self.vectors[t] for t in texts]


async def test_scorer_marks_match_at_and_above_threshold():
    # cos([1,0],[1,1]) = 0,7071
    embedder = MappedEmbedder({"a": [1.0, 0.0], "b": [1.0, 1.0], "c": [2.0, 0.0]})

    exact = await AnswerScorer(embedder, threshold=0.7071).score("a", "b")
    below = await AnswerScorer(embedder, threshold=0.71).score("a", "b")
    same = await AnswerScorer(embedder, threshold=0.80).score("a", "c")

    assert exact.score == pytest.approx(0.7071) and exact.matched is True
    assert below.score == pytest.approx(0.7071) and below.matched is False
    assert same.score == 1.0 and same.matched is True and same.note is None
    assert embedder.calls[0] == ["a", "b"]


async def test_scorer_stops_asking_after_embedding_model_is_unavailable():
    embedder = MappedEmbedder({}, error=EmbeddingUnavailableError("Ollama ist weg."))
    scorer = AnswerScorer(embedder, threshold=0.8)

    first = await scorer.score("x", "y")
    second = await scorer.score("x", "y")

    assert first.score is None and first.matched is False
    assert first.note == "Bewertung nicht möglich: Ollama ist weg."
    assert second.note == first.note
    assert len(embedder.calls) == 1  # kein zweiter Versuch, kein erneutes Warten
    assert scorer.unavailable_reason == first.note


async def test_scorer_single_bad_text_does_not_disable_scoring():
    class Embedder:
        calls = 0

        async def embed(self, texts):
            Embedder.calls += 1
            if Embedder.calls == 1:
                raise ValueError("Leerer Text kann nicht bewertet werden.")
            return [[1.0, 0.0], [1.0, 0.0]]

    scorer = AnswerScorer(Embedder(), threshold=0.8)
    first = await scorer.score(" ", "y")
    second = await scorer.score("x", "y")

    assert first.score is None and "Leerer Text" in first.note
    assert second.score == 1.0 and second.matched is True
    assert scorer.unavailable_reason is None


async def test_scorer_rejects_wrong_number_of_embeddings():
    class OneVector:
        async def embed(self, texts):
            return [[1.0]]

    result = await AnswerScorer(OneVector(), threshold=0.8).score("x", "y")
    assert result.score is None and "zwei Embeddings" in result.note


@pytest.mark.parametrize("threshold", [-0.1, 1.1])
def test_scorer_rejects_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        AnswerScorer(MappedEmbedder({}), threshold=threshold)


# ---------------------------------------------------------------------------
# OllamaEmbedder (/api/embed)
# ---------------------------------------------------------------------------

def _embedder(handler, **kwargs):
    return OllamaEmbedder(
        "http://ollama.test/", "nomic-embed-text", timeout_seconds=5,
        transport=httpx.MockTransport(handler), **kwargs,
    )


async def test_embedder_sends_model_and_texts_and_returns_vectors():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2], [1, 2]]})

    vectors = await _embedder(handler).embed(["Antwort", "Erwartet"])

    assert seen["url"] == "http://ollama.test/api/embed"
    assert seen["body"]["model"] == "nomic-embed-text"
    assert seen["body"]["input"] == ["Antwort", "Erwartet"]
    assert vectors == [[0.1, 0.2], [1.0, 2.0]]


async def test_embedder_missing_model_names_the_pull_command():
    def handler(request):
        return httpx.Response(404, json={"error": "model not found"})

    with pytest.raises(EmbeddingUnavailableError, match="ollama pull nomic-embed-text"):
        await _embedder(handler).embed(["a", "b"])


async def test_embedder_server_error():
    def handler(request):
        return httpx.Response(500, text="boom")

    with pytest.raises(EmbeddingUnavailableError, match="HTTP 500"):
        await _embedder(handler).embed(["a", "b"])


async def test_embedder_unreachable():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(EmbeddingUnavailableError, match="nicht erreichbar"):
        await _embedder(handler).embed(["a", "b"])


async def test_embedder_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(EmbeddingUnavailableError, match="5 Sekunden"):
        await _embedder(handler).embed(["a", "b"])


@pytest.mark.parametrize("payload", [
    {"nothing": []},
    {"embeddings": [[0.1, 0.2]]},             # zu wenige
    {"embeddings": [[0.1], []]},              # leerer Vektor
    {"embeddings": [[0.1], ["x"]]},           # kein Zahlenwert
    {"embeddings": [[0.1], [True]]},          # bool ist keine Zahl
    {"embeddings": "kaputt"},
])
async def test_embedder_rejects_invalid_responses(payload):
    def handler(request):
        return httpx.Response(200, json=payload)

    with pytest.raises(EmbeddingUnavailableError, match="ungültige Embeddings"):
        await _embedder(handler).embed(["a", "b"])


async def test_embedder_rejects_non_json():
    def handler(request):
        return httpx.Response(200, text="<html>")

    with pytest.raises(EmbeddingUnavailableError, match="ungültige Embeddings"):
        await _embedder(handler).embed(["a", "b"])


async def test_embedder_rejects_empty_text_without_request():
    def handler(request):  # pragma: no cover - darf nicht aufgerufen werden
        raise AssertionError("no request expected")

    with pytest.raises(ValueError):
        await _embedder(handler).embed(["a", "  "])


# ---------------------------------------------------------------------------
# Einstellungen und Antwort-Bereinigung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [("", 0.80), ("0.75", 0.75), ("1", 1.0), ("0", 0.0)])
def test_threshold_from_env(monkeypatch, raw, expected):
    monkeypatch.setenv("EVALUATION_MATCH_THRESHOLD", raw)
    assert _threshold_from_env() == expected


@pytest.mark.parametrize("raw", ["abc", "1.5", "-0.1"])
def test_threshold_from_env_rejects_invalid(monkeypatch, raw):
    monkeypatch.setenv("EVALUATION_MATCH_THRESHOLD", raw)
    with pytest.raises(RuntimeError, match="EVALUATION_MATCH_THRESHOLD"):
        _threshold_from_env()


@pytest.mark.parametrize("raw,expected", [
    ("Antwort.", "Antwort."),
    ("  <think>\nÜberlegung\n</think>\n\nAntwort.  ", "Antwort."),
    ("<THINK></THINK>Antwort.", "Antwort."),
    ("<think>nur Denken</think>", ""),
])
def test_clean_answer_removes_think_blocks(raw, expected):
    assert _clean_answer(raw) == expected
