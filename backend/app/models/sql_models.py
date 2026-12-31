# app/models/sql_models.py
from sqlalchemy import Column, String, Text, TIMESTAMP, func, Integer, ForeignKey, Boolean, LargeBinary, Index, CheckConstraint, PrimaryKeyConstraint, Float, UniqueConstraint, Identity
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.types import Uuid
import uuid
from .base import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    email_verified_at = Column(TIMESTAMP, nullable=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now(), nullable=False)
    __table_args__ = (
        Index("uq_users_username_lower", func.lower(username), unique=True),
    )

class RateLimitAttempt(Base):
    __tablename__ = "rate_limit_attempts"
    id = Column(Integer, Identity(), primary_key=True)
    key = Column(String(64), nullable=False, index=True)
    attempted_at = Column(Float, nullable=False)

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token = Column(String(255), unique=True, nullable=False)  # nur der Hash
    expires_at = Column(TIMESTAMP, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    user = relationship("User")

class PromptTemplate(Base):
    __tablename__ = "prompt_templates"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    stage = Column(String(50), nullable=False)
    language = Column(String(8), nullable=False, server_default="de")
    template = Column(Text, nullable=False)


class PromptEntry(Base):
    __tablename__ = "prompts"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id = Column(Uuid, ForeignKey("generation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    generation_request = relationship("GenerationRequest", back_populates="prompt_entries")
    stage = Column(String(50), nullable=False)
    prompt_text = Column(Text, nullable=False)
    response_text = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(Text, nullable=False)
    content = Column(LargeBinary, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)


class GenerationRequest(Base):
    __tablename__ = "generation_requests"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    request_type = Column(String(20), nullable=False, server_default="questions")  # 'questions' | 'slides'
    topic = Column(Text, nullable=False)
    title = Column(String(255), nullable=True)
    language = Column(String(10), nullable=False)
    count = Column(Integer, nullable=False, server_default="1")       # nur bei request_type='questions'
    slide_count = Column(Integer, nullable=True)                      # nur bei request_type='slides'
    types = Column(JSONB, nullable=False, server_default="[]")
    difficulty_distribution = Column(JSONB, nullable=True)
    context_text = Column(Text, nullable=True)
    upload_context = Column(Text, nullable=True)
    upload_document_id = Column(Uuid, ForeignKey("uploaded_documents.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    user = relationship("User")
    prompt_entries = relationship("PromptEntry", back_populates="generation_request", cascade="all, delete-orphan")

    # Die KI bekommt weiter topic, ein eigener Titel darf ihre Fragen nicht verändern.
    @property
    def display_title(self) -> str:
        return self.title or self.topic


class GeneratedQuestion(Base):
    __tablename__ = "generated_questions"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id = Column(Uuid, ForeignKey("generation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt_id = Column(Uuid, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False, index=True)
    stage = Column(String(50), nullable=False)
    type = Column(String(50), nullable=True)
    difficulty = Column(String(20), nullable=True)
    stem = Column(Text, nullable=True)
    choices = Column(JSONB, nullable=True)
    correct_index = Column(Integer, nullable=True)
    correct_indices = Column(JSONB, nullable=True)
    answer = Column(Text, nullable=True)
    rationale = Column(Text, nullable=True)
    fact_check = Column(JSONB, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    prompt = relationship("PromptEntry")
    generation_request = relationship("GenerationRequest")


class Question(Base):
    __tablename__ = "questions"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id = Column(Uuid, ForeignKey("generation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt_id = Column(Uuid, ForeignKey("prompts.id", ondelete="SET NULL"), nullable=True, index=True)
    type = Column(String(50), nullable=True)
    difficulty = Column(String(20), nullable=True)
    stem = Column(Text, nullable=True)
    choices = Column(JSONB, nullable=True)
    correct_index = Column(Integer, nullable=True)
    correct_indices = Column(JSONB, nullable=True)
    answer = Column(Text, nullable=True)
    rationale = Column(Text, nullable=True)
    fact_check = Column(JSONB, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    # Gemeinsam gespeicherte Fragen haben dasselbe created_at, erst diese Nummer legt ihre Reihenfolge fest.
    sequence_number = Column(Integer, Identity(), nullable=False)
    generation_request = relationship("GenerationRequest")
    prompt = relationship("PromptEntry")
    # Optionale Zuordnung zu LVs (N:M, SCRUM-6). Keine Kaskade: Loeschen entfernt nur Zuordnungszeilen.
    courses = relationship("Course", secondary="question_courses", back_populates="questions", passive_deletes=True)


class Course(Base):
    """Lehrveranstaltung (LV). Gehoert genau einem Benutzer (user_id)."""
    __tablename__ = "courses"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    user = relationship("User")
    # Bewusst KEIN cascade="delete": Loeschen einer LV loescht nie Fragen, nur Zuordnungen.
    questions = relationship("Question", secondary="question_courses", back_populates="courses", passive_deletes=True)
    # Ebenso fuer Foliendecks (SCRUM-85): Loeschen einer LV entfernt nur die Zuordnung.
    slide_decks = relationship("SlideDeck", secondary="slide_deck_courses", back_populates="courses", passive_deletes=True)

    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="chk_course_name_not_blank"),
        Index("uq_courses_user_name", "user_id", func.lower(name), unique=True),
    )


class QuestionCourse(Base):
    """Zuordnung Frage <-> LV. Primaerschluessel verhindert doppelte Zuordnungen."""
    __tablename__ = "question_courses"
    question_id = Column(Uuid, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(Uuid, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    __table_args__ = (PrimaryKeyConstraint("question_id", "course_id"),)


class GeneratedSlide(Base):
    __tablename__ = "generated_slides"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id = Column(Uuid, ForeignKey("generation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt_id = Column(Uuid, ForeignKey("prompts.id", ondelete="CASCADE"), nullable=False)
    stage = Column(String(50), nullable=False)
    position = Column(Integer, nullable=False)
    slide_type = Column(String(50), nullable=True)
    title = Column(Text, nullable=True)
    bullets = Column(JSONB, nullable=True)
    body_text = Column(Text, nullable=True)
    examples = Column(JSONB, nullable=True, server_default="[]")
    layout = Column(String(20), nullable=True)
    columns = Column(JSONB, nullable=False, server_default="[]")
    notes = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    generation_request = relationship("GenerationRequest")
    prompt_entry = relationship("PromptEntry")


class SlideDeck(Base):
    __tablename__ = "slide_decks"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id = Column(Uuid, ForeignKey("generation_requests.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    user = relationship("User")
    slides = relationship("Slide", back_populates="deck", cascade="all, delete-orphan", order_by="Slide.position")
    # Optionale Zuordnung zu LVs (N:M, SCRUM-85), wie bei den Fragen.
    courses = relationship("Course", secondary="slide_deck_courses", back_populates="slide_decks", passive_deletes=True)


class SlideDeckCourse(Base):
    """Zuordnung Foliendeck <-> LV. Primaerschluessel verhindert doppelte Zuordnungen."""
    __tablename__ = "slide_deck_courses"
    deck_id = Column(Uuid, ForeignKey("slide_decks.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(Uuid, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    __table_args__ = (PrimaryKeyConstraint("deck_id", "course_id"),)


class Slide(Base):
    __tablename__ = "slides"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    deck_id = Column(Uuid, ForeignKey("slide_decks.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    slide_type = Column(String(50), nullable=True)
    title = Column(Text, nullable=True)
    bullets = Column(JSONB, nullable=True)
    body_text = Column(Text, nullable=True)
    examples = Column(JSONB, nullable=True, server_default="[]")
    layout = Column(String(20), nullable=True)
    columns = Column(JSONB, nullable=False, server_default="[]")
    notes = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    deck = relationship("SlideDeck", back_populates="slides")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    job_type = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False, server_default="pending")
    progress = Column(Integer, nullable=False, server_default="0")
    batch_current = Column(Integer, nullable=False, server_default="0")
    batch_total = Column(Integer, nullable=False, server_default="1")
    batch_retrying = Column(Boolean, nullable=False, server_default="false")
    stage_label = Column(String(100), nullable=True)
    request_data = Column(JSONB, nullable=True)
    result_data = Column(JSONB, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")


# ---------------------------------------------------------------------------
# Evaluierung (SCRUM-19, Epic SCRUM-72)
# Loeschen eines Test-Sets loescht Fragen, Laeufe und Ergebnisse mit (ON DELETE CASCADE).
# ---------------------------------------------------------------------------

class EvaluationTestSet(Base):
    """Test-Set: Fragen mit erwarteter Antwort. Gehoert genau einem Benutzer."""
    __tablename__ = "evaluation_test_sets"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    language = Column(String(8), nullable=False, server_default="de")
    description = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User")
    items = relationship(
        "EvaluationItem", back_populates="test_set", order_by="EvaluationItem.position",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    runs = relationship(
        "EvaluationRun", back_populates="test_set",
        cascade="all, delete-orphan", passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="chk_eval_test_set_name_not_blank"),
        CheckConstraint("language IN ('de', 'en')", name="chk_eval_test_set_language"),
    )


class EvaluationItem(Base):
    """Testfrage mit erwarteter Antwort und optionalem Kontext (max. 5000 Zeichen)."""
    __tablename__ = "evaluation_items"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    test_set_id = Column(Uuid, ForeignKey("evaluation_test_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    question = Column(Text, nullable=False)
    expected_answer = Column(Text, nullable=False)
    context = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    test_set = relationship("EvaluationTestSet", back_populates="items")

    __table_args__ = (
        CheckConstraint("length(btrim(question)) > 0", name="chk_eval_item_question_not_blank"),
        CheckConstraint("length(btrim(expected_answer)) > 0", name="chk_eval_item_expected_not_blank"),
        CheckConstraint("context IS NULL OR length(context) <= 5000", name="chk_eval_item_context_length"),
        CheckConstraint("position >= 1", name="chk_eval_item_position"),
    )


class EvaluationRun(Base):
    """Testlauf eines Modells ueber ein Test-Set (befuellt SCRUM-73)."""
    __tablename__ = "evaluation_runs"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    test_set_id = Column(Uuid, ForeignKey("evaluation_test_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(50), nullable=False)
    model = Column(String(100), nullable=False)
    status = Column(String(50), nullable=False, server_default="pending")
    job_id = Column(Uuid, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    finished_at = Column(TIMESTAMP(timezone=True), nullable=True)

    test_set = relationship("EvaluationTestSet", back_populates="runs")
    job = relationship("Job")
    results = relationship(
        "EvaluationResult", back_populates="run",
        cascade="all, delete-orphan", passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("status IN ('pending', 'running', 'completed', 'failed')", name="chk_eval_run_status"),
    )


class EvaluationResult(Base):
    """Ergebnis pro Testfrage und Lauf. score leer = konnte nicht bewertet werden."""
    __tablename__ = "evaluation_results"
    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id = Column(Uuid, ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False)
    item_id = Column(Uuid, ForeignKey("evaluation_items.id", ondelete="CASCADE"), nullable=False, index=True)
    answer = Column(Text, nullable=True)
    score = Column(Float, nullable=True)
    matched = Column(Boolean, nullable=False, server_default="false")
    duration_ms = Column(Integer, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    run = relationship("EvaluationRun", back_populates="results")
    item = relationship("EvaluationItem")

    __table_args__ = (
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 1)", name="chk_eval_result_score"),
        CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="chk_eval_result_duration"),
        UniqueConstraint("run_id", "item_id", name="uq_eval_result_run_item"),
    )
