from collections import deque
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.services.generation.stage_runner import StageResponse


@dataclass(frozen=True)
class StageCall:
    db: Session
    request_id: UUID
    stage: str
    language: str
    context: dict
    custom_prompt: str | None
    # Nur zur Nachvollziehbarkeit; beeinflusst den Vergleich zweier Aufrufe nicht.
    llm_provider: object | None = field(default=None, compare=False)


class FakeStageRunner:
    """Return queued responses or raise queued exceptions, without any I/O."""

    def __init__(self, responses: Iterable[str | Exception]):
        self._responses = deque(responses)
        self.calls: list[StageCall] = []

    async def __call__(
        self,
        db: Session,
        request_id: UUID,
        stage: str,
        language: str,
        context: dict,
        custom_prompt: str | None = None,
        llm_provider: object | None = None,
    ) -> str:
        self.calls.append(
            StageCall(
                db, request_id, stage, language, deepcopy(context), custom_prompt,
                llm_provider,
            )
        )
        if not self._responses:
            raise AssertionError(f"No prepared response left for stage {stage!r}.")
        response = self._responses.popleft()
        if isinstance(response, Exception):
            raise response
        if isinstance(response, StageResponse):
            return response
        return StageResponse(response, uuid4())
