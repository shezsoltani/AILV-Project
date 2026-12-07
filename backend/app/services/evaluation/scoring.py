# backend/app/services/evaluation/scoring.py
# Übereinstimmungs-Score für Testläufe (SCRUM-73, Epic SCRUM-72).
#
# Modellantwort und erwartete Antwort werden mit einem Embedding-Modell in Vektoren
# umgewandelt. Der Score ist ihre Kosinus-Ähnlichkeit (0 bis 1). Ab dem Schwellwert gilt
# die Antwort als übereinstimmend (matched). Bewertet wird immer mit demselben lokalen
# Modell über Ollama, egal welches Modell geantwortet hat, damit der Vergleich fair bleibt.
#
# Ist das Embedding-Modell nicht erreichbar, bleibt der Score leer und der Lauf geht weiter.

import asyncio
import math
from dataclasses import dataclass
from typing import Optional, Protocol, Sequence

import httpx


class EmbeddingUnavailableError(Exception):
    """Embeddings konnten nicht berechnet werden (Dienst weg, Modell fehlt, ungültige Antwort)."""


class Embedder(Protocol):
    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        ...


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Kosinus-Ähnlichkeit, auf 0 bis 1 begrenzt.

    Negative Werte (gegensätzliche Richtung) zählen als 0, weil der Score nur „wie ähnlich“
    ausdrücken soll. Leere oder Nullvektoren können nicht verglichen werden.
    """
    if len(a) != len(b) or not a:
        raise EmbeddingUnavailableError("Die Embeddings haben unterschiedliche oder keine Länge.")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        raise EmbeddingUnavailableError("Ein Embedding ist ein Nullvektor.")
    value = dot / (norm_a * norm_b)
    if not math.isfinite(value):
        raise EmbeddingUnavailableError("Die Ähnlichkeit ist keine gültige Zahl.")
    return min(1.0, max(0.0, value))


@dataclass(frozen=True)
class ScoreResult:
    score: Optional[float]
    matched: bool
    # Gesetzt, wenn nicht bewertet werden konnte.
    note: Optional[str] = None


class AnswerScorer:
    """Bewertet Antworten eines Laufs.

    Fällt das Embedding-Modell einmal aus, wird es für den Rest des Laufs nicht mehr gefragt.
    So wartet ein Lauf mit vielen Fragen nicht bei jeder Frage erneut auf eine Zeitüberschreitung.
    """

    def __init__(self, embedder: Embedder, threshold: float) -> None:
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be between 0 and 1")
        self._embedder = embedder
        self.threshold = threshold
        self._unavailable_reason: Optional[str] = None

    @property
    def unavailable_reason(self) -> Optional[str]:
        return self._unavailable_reason

    async def score(self, answer: str, expected_answer: str) -> ScoreResult:
        if self._unavailable_reason:
            return ScoreResult(None, False, self._unavailable_reason)
        try:
            vectors = await self._embedder.embed([answer, expected_answer])
            if len(vectors) != 2:
                raise EmbeddingUnavailableError("Ollama hat nicht zwei Embeddings geliefert.")
            value = round(cosine_similarity(vectors[0], vectors[1]), 4)
        except ValueError as exc:
            # Betrifft nur diese Antwort, nicht das Embedding-Modell.
            return ScoreResult(None, False, f"Bewertung nicht möglich: {exc}")
        except EmbeddingUnavailableError as exc:
            self._unavailable_reason = f"Bewertung nicht möglich: {exc}"
            return ScoreResult(None, False, self._unavailable_reason)
        return ScoreResult(value, value >= self.threshold)


class OllamaEmbedder:
    """Embeddings über die Ollama-API (/api/embed)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 60.0,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not model.strip():
            raise ValueError("model must not be empty")
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        texts = list(texts)
        if not texts or any(not isinstance(t, str) or not t.strip() for t in texts):
            raise ValueError("Leerer Text kann nicht bewertet werden.")
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async with httpx.AsyncClient(
                    timeout=self.timeout_seconds, transport=self._transport,
                ) as client:
                    response = await client.post(
                        f"{self.base_url}/api/embed",
                        json={"model": self.model, "input": texts, "keep_alive": "5m"},
                    )
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise EmbeddingUnavailableError(
                f"Das Embedding-Modell hat nicht innerhalb von {self.timeout_seconds:g} Sekunden geantwortet."
            ) from exc
        except httpx.RequestError as exc:
            raise EmbeddingUnavailableError("Ollama ist für die Bewertung nicht erreichbar.") from exc

        if response.status_code == 404:
            raise EmbeddingUnavailableError(
                f"Embedding-Modell '{self.model}' ist nicht installiert "
                f"(ollama pull {self.model})."
            )
        if not response.is_success:
            raise EmbeddingUnavailableError(
                f"Ollama meldet bei der Bewertung einen Fehler (HTTP {response.status_code})."
            )
        try:
            embeddings = response.json()["embeddings"]
        except (ValueError, KeyError, TypeError) as exc:
            raise EmbeddingUnavailableError("Ollama hat ungültige Embeddings geliefert.") from exc
        if (
            not isinstance(embeddings, list)
            or len(embeddings) != len(texts)
            or not all(
                isinstance(vector, list) and vector
                and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in vector)
                for vector in embeddings
            )
        ):
            raise EmbeddingUnavailableError("Ollama hat ungültige Embeddings geliefert.")
        return [[float(x) for x in vector] for vector in embeddings]
