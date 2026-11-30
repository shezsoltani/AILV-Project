from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import TYPE_CHECKING

from ...models.generate_models import GenerateRequest
from ..validators.request_validator import (
    ALLOWED_DIFFICULTIES,
    ALLOWED_TYPES,
    GenerateRequestValidator,
)

if TYPE_CHECKING:
    from ...models.sql_models import GenerationRequest, Question


def _difficulty_percentages(counts: Counter[str]) -> dict[str, int]:
    total = sum(counts.values())
    percentages = {
        difficulty: count * 100 // total for difficulty, count in counts.items()
    }
    points_left = 100 - sum(percentages.values())
    # Die größten Reste zuerst aufrunden. Bei Gleichstand gewinnt easy vor medium vor hard.
    by_remainder = sorted(
        counts,
        key=lambda difficulty: (
            -(counts[difficulty] * 100 % total),
            ("easy", "medium", "hard").index(difficulty),
        ),
    )
    for difficulty in by_remainder[:points_left]:
        percentages[difficulty] += 1
    return percentages


def build_collection_request(
    collection: GenerationRequest,
    count: int,
    *,
    questions: Iterable[Question] = (),
    fixed_type: str | None = None,
    fixed_difficulty: str | None = None,
) -> GenerateRequest:
    """Baut einen validierten Request aus der Sammlung und ihren finalen Fragen."""
    types = [fixed_type] if fixed_type is not None else collection.types
    distribution = (
        {fixed_difficulty: 100}
        if fixed_difficulty is not None
        else collection.difficulty_distribution
    )

    if not types or not distribution:
        derived_types: dict[str, None] = {}
        difficulty_counts: Counter[str] = Counter()
        for question in questions:
            if not types and question.type in ALLOWED_TYPES:
                derived_types[question.type] = None
            if not distribution and question.difficulty in ALLOWED_DIFFICULTIES:
                difficulty_counts[question.difficulty] += 1
        types = types or list(derived_types)
        if not distribution and difficulty_counts:
            distribution = _difficulty_percentages(difficulty_counts)

    params = {
        "topic": collection.topic,
        "language": collection.language,
        "count": count,
        "context_text": collection.context_text,
        "upload_context": collection.upload_context,
    }
    if types:
        params["types"] = types
    if distribution:
        params["difficulty_distribution"] = distribution

    request = GenerateRequest.model_validate(params)
    GenerateRequestValidator().validate(request)
    return request
