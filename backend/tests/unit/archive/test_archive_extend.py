from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Query

from app.api import routes_archive_extend as routes
from app.db import get_db
from app.models.job_models import JOB_TYPE_EXTEND_QUESTIONS
from app.models.sql_models import Job
from app.persistence.job_repository import EXTENSION_JOB_TIMEOUT, find_active_extension_job


@pytest.fixture
def start_dependencies(monkeypatch):
    db = Mock()
    user = SimpleNamespace(id=uuid4())
    collection = SimpleNamespace(
        user_id=user.id, request_type="questions", topic="Datenbanken", language="de",
        types=["SCQ"], difficulty_distribution={"easy": 100},
        context_text=None, upload_context=None,
    )
    locked_query = db.query.return_value.filter.return_value.with_for_update.return_value
    locked_query.first.return_value = collection
    find_job = Mock(return_value=None)
    create_job = Mock(return_value=SimpleNamespace(id=uuid4(), status="pending"))
    monkeypatch.setattr(routes, "find_active_extension_job", find_job)
    monkeypatch.setattr(routes, "create_job", create_job)
    monkeypatch.setattr(routes, "expire_extension_jobs", Mock())
    monkeypatch.setattr(routes, "delete_generated_questions_by_request", Mock())
    monkeypatch.setattr(routes, "get_questions_by_request_id", Mock(return_value=[]))
    monkeypatch.setattr(routes, "resolve_selection", Mock(side_effect=lambda req: req))
    return db, user, locked_query, find_job, create_job


def test_start_checks_for_active_job_under_collection_lock(start_dependencies):
    db, user, locked_query, find_job, create_job = start_dependencies
    request_id = uuid4()
    job = SimpleNamespace(id=uuid4())
    events = Mock()
    events.attach_mock(locked_query.first, "lock_collection")
    events.attach_mock(find_job, "find_active_job")
    find_job.return_value = job
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        routes.generate_more(request_id, routes.GenerateMoreRequest(count=2), tasks, db, user)

    assert error.value.status_code == 409
    assert error.value.detail["job_id"] == str(job.id)
    assert [event[0] for event in events.mock_calls] == ["lock_collection", "find_active_job"]
    create_job.assert_not_called()
    db.rollback.assert_called_once()
    assert not tasks.tasks


@pytest.mark.parametrize("collection_kind, expected_status", [
    ("missing", 404), ("slides", 404), ("foreign", 403),
])
def test_rejected_start_does_not_create_job(start_dependencies, collection_kind, expected_status):
    db, user, locked_query, find_job, create_job = start_dependencies
    if collection_kind == "missing":
        locked_query.first.return_value = None
    elif collection_kind == "slides":
        locked_query.first.return_value.request_type = "slides"
    else:
        locked_query.first.return_value.user_id = uuid4()

    with pytest.raises(HTTPException) as error:
        routes.generate_more(uuid4(), routes.GenerateMoreRequest(count=2), BackgroundTasks(), db, user)

    assert error.value.status_code == expected_status
    find_job.assert_not_called()
    create_job.assert_not_called()


def test_start_schedules_shared_runner_with_collection_request(start_dependencies):
    db, user, _, find_job, create_job = start_dependencies
    collection_id = uuid4()
    tasks = BackgroundTasks()

    result = routes.generate_more(collection_id, routes.GenerateMoreRequest(count=3), tasks, db, user)

    find_job.assert_called_once_with(db, collection_id, user.id, include_expired=True)
    routes.delete_generated_questions_by_request.assert_called_once_with(db, collection_id)
    request_data = create_job.call_args.args[3]
    assert create_job.call_args.args[2] == JOB_TYPE_EXTEND_QUESTIONS
    assert request_data["existing_request_id"] == str(collection_id)
    assert request_data["generation_request"]["count"] == 3
    assert result.status == "pending"
    assert result.job_id == create_job.return_value.id
    assert tasks.tasks[0].func is routes.run_questions_job
    assert tasks.tasks[0].args == (result.job_id, request_data, user.id)


def test_parameters_use_legacy_defaults_and_only_common_courses(start_dependencies, monkeypatch):
    db, user, locked_query, _, _ = start_dependencies
    collection = locked_query.first.return_value
    collection.types = []
    collection.difficulty_distribution = None
    collection.context_text = "Gespeicherter Kontext"
    db.query.return_value.filter.return_value.first.return_value = collection
    common_course, other_course = uuid4(), uuid4()
    questions = [
        SimpleNamespace(id=uuid4(), type="MCQ", difficulty="hard"),
        SimpleNamespace(id=uuid4(), type="MCQ", difficulty="hard"),
    ]
    monkeypatch.setattr(routes, "get_questions_by_request_id", lambda *_: questions)
    monkeypatch.setattr(routes, "get_course_ids_for_questions", lambda *_: {
        questions[0].id: [common_course, other_course],
        questions[1].id: [common_course],
    })

    parameters = routes.get_generate_more_parameters(uuid4(), db, user)

    assert parameters.count == 10
    assert parameters.types == ["MCQ"]
    assert parameters.difficulty_distribution == {"hard": 100}
    assert parameters.course_ids == [common_course]
    assert parameters.has_context
    assert "Gespeicherter Kontext" not in parameters.model_dump_json()


def test_active_job_query_limits_collection_status_and_age(monkeypatch):
    db = Mock()
    db.query.return_value = Query([Job])
    request_id, user_id = uuid4(), uuid4()
    active_job = Job()

    def first(query):
        compiled = query.statement.compile(dialect=postgresql.dialect())
        assert "jobs.updated_at > clock_timestamp() -" in str(compiled)
        assert "jobs.status IN" in str(compiled)
        assert "jobs.request_data ->>" in str(compiled)
        assert any(
            isinstance(value, (list, tuple)) and tuple(value) == ("pending", "running")
            for value in compiled.params.values()
        )
        bound_values = compiled.params.values()
        assert EXTENSION_JOB_TIMEOUT in bound_values
        assert EXTENSION_JOB_TIMEOUT.total_seconds() == 900
        assert JOB_TYPE_EXTEND_QUESTIONS in bound_values
        assert user_id in bound_values
        assert str(request_id) in bound_values
        return active_job

    monkeypatch.setattr(Query, "first", first)
    assert find_active_extension_job(db, request_id, user_id) is active_job


def test_overlapping_requests_get_separate_sessions():
    first, second = get_db(), get_db()
    try:
        assert next(first) is not next(second)
    finally:
        second.close()
        first.close()


def test_regenerate_starts_single_question_job_with_fixed_type_difficulty_and_target(
    start_dependencies, monkeypatch,
):
    db, user, _, find_job, create_job = start_dependencies
    collection_id, question_id = uuid4(), uuid4()
    question = SimpleNamespace(
        id=question_id, request_id=collection_id, type="MCQ", difficulty="hard",
    )
    monkeypatch.setattr(routes, "get_question_by_id", Mock(return_value=question))
    tasks = BackgroundTasks()

    result = routes.regenerate_question(question_id, tasks, db, user)

    find_job.assert_called_once_with(db, collection_id, user.id, include_expired=True)
    routes.delete_generated_questions_by_request.assert_called_once_with(db, collection_id)
    request_data = create_job.call_args.args[3]
    assert create_job.call_args.args[2] == JOB_TYPE_EXTEND_QUESTIONS
    assert request_data["existing_request_id"] == str(collection_id)
    assert request_data["target_question_id"] == str(question_id)
    assert request_data["generation_request"]["count"] == 1
    assert request_data["generation_request"]["types"] == ["MCQ"]
    assert request_data["generation_request"]["difficulty_distribution"] == {"hard": 100}
    assert result.job_id == create_job.return_value.id
    assert tasks.tasks[0].func is routes.run_questions_job
    assert tasks.tasks[0].args == (result.job_id, request_data, user.id)


@pytest.mark.parametrize("scenario, expected_status", [
    ("missing_question", 404),
    ("foreign_question", 403),
])
def test_regenerate_rejects_unknown_and_foreign_questions(
    start_dependencies, monkeypatch, scenario, expected_status,
):
    db, user, locked_query, find_job, create_job = start_dependencies
    if scenario == "missing_question":
        monkeypatch.setattr(routes, "get_question_by_id", Mock(return_value=None))
    else:
        question = SimpleNamespace(
            id=uuid4(), request_id=uuid4(), type="SCQ", difficulty="easy",
        )
        monkeypatch.setattr(routes, "get_question_by_id", Mock(return_value=question))
        locked_query.first.return_value.user_id = uuid4()

    with pytest.raises(HTTPException) as error:
        routes.regenerate_question(uuid4(), BackgroundTasks(), db, user)

    assert error.value.status_code == expected_status
    find_job.assert_not_called()
    create_job.assert_not_called()
