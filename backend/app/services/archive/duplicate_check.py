"""Reine Duplikatsprüfung für Archiv-Entwürfe (ohne DB/LLM)."""

from __future__ import annotations

from datetime import datetime
from typing import Sequence
from uuid import UUID
import unicodedata

from pydantic import BaseModel

from ...models.archive_models import DuplicateOf


class TextCandidate(BaseModel):
    id: UUID
    text: str | None = None
    created_at: datetime | None = None


def normalize_question_text(text: str | None) -> str:
    """NFC, Casefolding; Whitespace und Satzzeichen entfernen."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFC", text).casefold()
    return "".join(
        ch
        for ch in normalized
        if not ch.isspace() and not unicodedata.category(ch).startswith("P")
    )


def texts_are_duplicates(left: str | None, right: str | None) -> bool:
    """Zwei nicht-leere Texte gelten als Duplikat bei gleicher Normalform."""
    a = normalize_question_text(left)
    b = normalize_question_text(right)
    return bool(a) and a == b


def _sort_key(candidate: TextCandidate) -> tuple[datetime, str]:
    created = candidate.created_at or datetime.min
    return (created, str(candidate.id))


def _first_matching(text: str, candidates: Sequence[TextCandidate]) -> TextCandidate | None:
    normalized = normalize_question_text(text)
    if not normalized:
        return None
    for candidate in sorted(candidates, key=_sort_key):
        if normalize_question_text(candidate.text) == normalized:
            return candidate
    return None


def find_duplicate_of(
    draft: TextCandidate,
    *,
    original: TextCandidate | None = None,
    existing: Sequence[TextCandidate] = (),
    earlier_drafts: Sequence[TextCandidate] = (),
) -> DuplicateOf | None:
    """Erster Treffer: original → existing → früherer Entwurf."""
    if original is not None and texts_are_duplicates(draft.text, original.text):
        return DuplicateOf(kind="original", id=original.id)

    match = _first_matching(draft.text or "", existing)
    if match is not None:
        return DuplicateOf(kind="existing", id=match.id)

    match = _first_matching(draft.text or "", earlier_drafts)
    if match is not None:
        return DuplicateOf(kind="draft", id=match.id)

    return None


def annotate_drafts(
    drafts: Sequence[TextCandidate],
    *,
    existing: Sequence[TextCandidate] = (),
    original_id: UUID | None = None,
) -> dict[UUID, DuplicateOf | None]:
    """Setzt duplicate_of je Entwurf; leere Texte bleiben unmarkiert."""
    original = next((q for q in existing if q.id == original_id), None) if original_id else None
    # Zielfrage nicht als existing werten, sobald sie als original gilt.
    other_existing = [q for q in existing if original_id is None or q.id != original_id]

    ordered = sorted(drafts, key=_sort_key)
    result: dict[UUID, DuplicateOf | None] = {draft.id: None for draft in ordered}
    seen: list[TextCandidate] = []

    for draft in ordered:
        result[draft.id] = find_duplicate_of(
            draft,
            original=original,
            existing=other_existing,
            earlier_drafts=seen,
        )
        seen.append(draft)

    return result
