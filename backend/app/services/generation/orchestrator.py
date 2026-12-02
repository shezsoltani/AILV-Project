from ..llm_provider import LLMProvider
from ..llm_selection import create_provider
from sqlalchemy.orm import Session
from uuid import UUID
from typing import Callable, Optional

from ...models.generate_models import (
    GenerateResponse,
    GeneratedQuestion,
    GenerateRequest
)
from .skeleton_service import generate_valid_skeleton
from .content_service import generate_valid_content
from .improve_service import generate_valid_improved_content
from .fact_check_service import apply_fact_check, has_fact_check_context
from .persistence import QuestionGenerationPersistence, SqlQuestionGenerationPersistence
from .stage_runner import StageRunner
from ...core.exceptions import PromptStateError

async def generate_questions(
    req: GenerateRequest,
    db: Session,
    user_id: UUID,
    on_progress: Optional[Callable[[int, str], None]] = None,
    existing_request_id: UUID | None = None,
    custom_prompts: Optional[dict[str, str]] = None,
    persistence: Optional[QuestionGenerationPersistence] = None,
    stage_runner: Optional[StageRunner] = None,
    llm_provider: Optional[LLMProvider] = None,
    *,
    before_store: Callable[[], None] | None = None,
) -> GenerateResponse:
    persistence = persistence or SqlQuestionGenerationPersistence()
    llm_provider = llm_provider or create_provider(req)
    # Request speichern
    db_req = persistence.create_or_load_request(
        db, req=req, user_id=user_id, existing_request_id=existing_request_id,
    )

    base_context = {
        "topic": req.topic,
        "count": req.count,
        "types": req.types,
        "difficulty_distribution": {
            "easy": 0, "medium": 0, "hard": 0, **req.difficulty_distribution,
        },
        "language": req.language.value
    }

    cp = custom_prompts or {}

    # FACT_CHECK läuft nur mit Unterlagen (SCRUM-13). Dann gibt es vier statt drei Stufen.
    with_fact_check = has_fact_check_context(req.context_text, req.upload_context)
    progress_steps = (25, 50, 75, 100) if with_fact_check else (33, 66, 100)

    # SKELETON
    skeleton = await generate_valid_skeleton(
        db=db,
        request_id=db_req.id,
        language=req.language.value,
        base_context=base_context,
        expected_count=req.count,
        max_attempts=3,
        custom_prompt=cp.get("SKELETON"),
        stage_runner=stage_runner,
        llm_provider=llm_provider,
    )
    if on_progress:
        on_progress(progress_steps[0], "Grundstruktur wird erstellt")

    # CONTENT
    content = await generate_valid_content(
        db=db,
        request_id=db_req.id,
        language=req.language.value,
        topic=req.topic,
        skeleton=skeleton,
        max_attempts=3,
        context_text=req.context_text,
        upload_context=req.upload_context,
        custom_prompt=cp.get("CONTENT"),
        stage_runner=stage_runner,
        llm_provider=llm_provider,
    )
    if on_progress:
        on_progress(progress_steps[1], "Inhalte werden generiert")

    # IMPROVE
    improve_prompt_id = None

    def record_improve_prompt(prompt_id: UUID) -> None:
        nonlocal improve_prompt_id
        improve_prompt_id = prompt_id

    improved = await generate_valid_improved_content(
        db=db,
        request_id=db_req.id,
        language=req.language.value,
        original_questions=content,
        max_attempts=3,
        custom_prompt=cp.get("IMPROVE"),
        stage_runner=stage_runner,
        llm_provider=llm_provider,
        on_prompt_used=record_improve_prompt,
    )
    if on_progress:
        on_progress(progress_steps[2], "Fragen werden optimiert")

    # FACT_CHECK (nur mit Unterlagen; scheitert nie, sondern setzt not_checked)
    if with_fact_check:
        # Vor der Prüfung melden, damit der Text sichtbar ist, solange sie läuft.
        # (Danach ist der Auftrag sofort fertig, die Meldung würde nie angezeigt.)
        if on_progress:
            on_progress(progress_steps[2], "Quellenbelege werden geprüft")
        improved = await apply_fact_check(
            db=db,
            request_id=db_req.id,
            language=req.language.value,
            questions=improved,
            context_text=req.context_text,
            upload_context=req.upload_context,
            max_attempts=3,
            stage_runner=stage_runner,
            llm_provider=llm_provider,
        )
        if on_progress:
            on_progress(progress_steps[3], "Quellenbelege geprüft")

    if improve_prompt_id is None:
        raise PromptStateError("No IMPROVE prompt ID returned for this batch")
    if before_store is not None:
        before_store()

    stored_questions = persistence.store_questions(
        db,
        request_id=db_req.id,
        prompt_id=improve_prompt_id,
        stage="IMPROVE",
        questions=improved,
    )

    # Mapping auf API-Response
    questions = [
        GeneratedQuestion(
            id=q.id,
            question=q.stem,
            type=q.type,
            difficulty=q.difficulty,
            choices=q.choices,
            correct_index=q.correct_index,
            correct_indices=q.correct_indices,
            answer=q.answer,
            rationale=q.rationale,
            fact_check=getattr(q, "fact_check", None),
        )
        for q in stored_questions
    ]

    return GenerateResponse(
        accepted=True,
        request_id=db_req.id,
        topic=req.topic,
        language=req.language,
        count=req.count,
        questions=questions,
        note="Questions generated and improved successfully",
    )

