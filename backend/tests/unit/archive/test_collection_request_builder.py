import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.generate_models import GenerateRequest
from app.models.sql_models import Course, GenerationRequest, Question, User
from app.services.archive.collection_request_builder import build_collection_request


@pytest.fixture
def collection():
    return GenerationRequest(
        topic="Datenbanken",
        language="en",
        count=12,
        types=["MCQ", "SCQ"],
        difficulty_distribution={"medium": 70, "hard": 30},
        context_text="Normalisierung relationaler Datenbanken",
        upload_context="Vorlesungsunterlagen zu SQL",
    )


def test_preserves_requirements_of_complete_collection(collection):
    request = build_collection_request(
        collection, 5, questions=[Question(type="TRUE_FALSE", difficulty="easy")]
    )

    assert request.topic == collection.topic
    assert request.language == collection.language
    assert request.count == 5
    assert request.types == collection.types
    assert request.difficulty_distribution == collection.difficulty_distribution
    assert request.context_text == collection.context_text
    assert request.upload_context == collection.upload_context


def test_derives_missing_requirements_from_questions(collection):
    collection.types = []
    collection.difficulty_distribution = None
    questions = iter([
        Question(type="MCQ", difficulty="medium"),
        Question(type="SCQ", difficulty="hard"),
        Question(type="MCQ", difficulty="medium"),
        Question(type="legacy", difficulty="legacy"),
        Question(),
    ])

    request = build_collection_request(collection, 5, questions=questions)

    assert request.types == ["MCQ", "SCQ"]
    assert request.difficulty_distribution == {"medium": 67, "hard": 33}


@pytest.mark.parametrize("questions", [[], [Question(type="legacy", difficulty=None)]])
def test_uses_model_defaults_when_requirements_cannot_be_derived(collection, questions):
    collection.types = []
    collection.difficulty_distribution = {}
    defaults = GenerateRequest(topic=collection.topic)

    request = build_collection_request(collection, 5, questions=questions)

    assert request.types == defaults.types
    assert request.difficulty_distribution == defaults.difficulty_distribution


def test_derives_only_missing_requirement_and_rounds_to_100(collection):
    collection.difficulty_distribution = {}
    questions = [
        Question(type="TRUE_FALSE", difficulty=difficulty)
        for difficulty in ("hard", "medium", "easy")
    ]

    request = build_collection_request(collection, 5, questions=questions)

    assert request.types == collection.types
    assert request.difficulty_distribution == {"easy": 34, "medium": 33, "hard": 33}
    assert sum(request.difficulty_distribution.values()) == 100


def test_fixed_type_and_difficulty_override_collection(collection):
    request = build_collection_request(
        collection, 1, fixed_type="TRUE_FALSE", fixed_difficulty="easy"
    )

    assert request.count == 1
    assert request.types == ["TRUE_FALSE"]
    assert request.difficulty_distribution == {"easy": 100}


@pytest.mark.parametrize("count", [0, 51])
def test_rejects_count_outside_supported_range(collection, count):
    with pytest.raises(ValidationError, match="count"):
        build_collection_request(collection, count)


@pytest.mark.parametrize("overrides", [{"fixed_type": "legacy"}, {"fixed_difficulty": "legacy"}])
def test_validates_fixed_requirements(collection, overrides):
    with pytest.raises(HTTPException) as error:
        build_collection_request(collection, 1, **overrides)

    assert error.value.status_code == 422


def test_excludes_user_and_course_data(collection):
    collection.types = []
    collection.user = User(username="Testperson", email="private@example.invalid")
    question = Question(type="MCQ", courses=[Course(name="Interne LV")])

    request = build_collection_request(collection, 5, questions=[question])

    payload = request.model_dump_json()
    assert request.types == ["MCQ"]
    assert request.course_ids == []
    assert "Testperson" not in payload
    assert "private@example.invalid" not in payload
    assert "Interne LV" not in payload
