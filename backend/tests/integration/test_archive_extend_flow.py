"""Integrationstests für den vollständigen Ablauf der Sammlungs-Erweiterung und Einzelfrage-Neugenerierung.

Prüft mit PostgreSQL, echtem Job Runner, echtem Orchestrator/Prompt-Templates und FakeLLMProvider:
- Erweitern + Übernehmen (nur ausgewählte Entwürfe, mit Bearbeitungen & LVs)
- Erweitern + Verwerfen (Sammlung unverändert, keine offenen Entwürfe)
- Fehlerbehandlung: ungültige LLM-Antwort mit Retry sowie endgültiger Fehler ohne Rest-Entwürfe
- Altdaten ohne gespeicherte Typen/Verteilung
- Prompt-Zuordnung zu neuem IMPROVE-Prompt trotz älterem Prompt in der Sammlung
- Datenschutz: erfasste Prompts enthalten weder Benutzername noch E-Mail-Adresse
- Export (PDF & Moodle-XML) einer erweiterten Sammlung sowie unverändertes /api/finalize
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models.sql_models import (
    Course,
    GeneratedQuestion,
    GenerationRequest,
    Job,
    PromptEntry,
    Question,
    QuestionCourse,
)
from app.services.job_runner import run_questions_job
from fakes.fake_llm_provider import FakeLLMProvider


@pytest.fixture
def fake_llm(monkeypatch):
    """Ersetzt den LLM-Provider in allen Produktionspfaden durch FakeLLMProvider."""
    fake = FakeLLMProvider()
    monkeypatch.setattr("app.services.llm_client.get_default_llm_provider", lambda: fake)
    monkeypatch.setattr("app.services.batch_runner.create_provider", lambda req: fake)
    monkeypatch.setattr("app.services.generation.orchestrator.create_provider", lambda req: fake)
    return fake


def _make_stage_responses(stems: list[str], *, difficulty: str = "easy") -> tuple[str, str, str]:
    ids = [str(uuid4()) for _ in stems]
    skeleton = json.dumps([
        {"id": item_id, "type": "SCQ", "difficulty": difficulty}
        for item_id in ids
    ])
    content = json.dumps([
        {
            "id": item_id,
            "type": "SCQ",
            "difficulty": difficulty,
            "stem": f"Rohfrage {idx}?",
            "choices": ["Ja", "Nein"],
            "correct_index": 0,
            "rationale": f"Rohbegründung {idx}",
        }
        for idx, item_id in enumerate(ids, start=1)
    ])
    improved = json.dumps([
        {
            "id": item_id,
            "type": "SCQ",
            "difficulty": difficulty,
            "stem": stem,
            "choices": ["Korrekt", "Falsch"],
            "correct_index": 0,
            "rationale": f"Verbesserte Begründung {idx}",
        }
        for idx, (item_id, stem) in enumerate(zip(ids, stems), start=1)
    ])
    return skeleton, content, improved


async def _start_and_run_extension(
    client,
    db_session,
    db_session_factory,
    headers: dict[str, str],
    request_id: UUID,
    *,
    count: int,
    monkeypatch,
) -> UUID:
    calls: list[tuple] = []
    monkeypatch.setattr(
        "app.api.routes_archive_extend.run_questions_job",
        lambda *args: calls.append(args),
    )
    response = client.post(
        f"/api/archive/{request_id}/generate-more",
        headers=headers,
        json={"count": count},
    )
    assert response.status_code == 202, response.text
    assert len(calls) == 1
    db_session.close()
    await run_questions_job(*calls[0], session_factory=db_session_factory)
    return UUID(response.json()["job_id"])


async def test_extend_and_accept_selected_drafts_grows_collection(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    collection = finalized_archive_factory(owner["user"], topic="Datenbanken", question_count=1)
    request_id = collection["request_id"]

    course = Course(user_id=owner["user"].id, name="Datenbanksysteme")
    db_session.add(course)
    db_session.flush()
    course_id = course.id

    stems = ["Erweiterungsfrage 1?", "Erweiterungsfrage 2?"]
    for payload in _make_stage_responses(stems):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=2, monkeypatch=monkeypatch,
    )

    job = db_session.get(Job, job_id)
    assert job.status == "completed", job.error_message

    drafts_resp = client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"])
    assert drafts_resp.status_code == 200
    drafts = drafts_resp.json()["drafts"]
    assert len(drafts) == 2

    chosen = next(d for d in drafts if d["question"] == "Erweiterungsfrage 1?")
    accept_resp = client.post(
        f"/api/archive/{request_id}/drafts/accept",
        headers=owner["headers"],
        json={
            "generated_question_ids": [chosen["id"]],
            "changes": [{"generated_question_id": chosen["id"], "stem": "Bearbeitete Erweiterungsfrage 1?"}],
            "course_ids": [str(course_id)],
        },
    )
    assert accept_resp.status_code == 200, accept_resp.text
    assert accept_resp.json()["accepted_count"] == 1

    db_session.expire_all()
    questions = db_session.scalars(select(Question).where(Question.request_id == request_id)).all()
    assert len(questions) == 2
    accepted_q = next(q for q in questions if q.stem == "Bearbeitete Erweiterungsfrage 1?")
    assigned_courses = db_session.scalars(
        select(QuestionCourse).where(QuestionCourse.question_id == accepted_q.id)
    ).all()
    assert [qc.course_id for qc in assigned_courses] == [course_id]

    remaining_drafts = db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all()
    assert len(remaining_drafts) == 1
    assert remaining_drafts[0].id != UUID(chosen["id"])


async def test_extend_and_discard_drafts_leaves_collection_unchanged(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    collection = finalized_archive_factory(owner["user"], topic="Netzwerke", question_count=1)
    request_id = collection["request_id"]

    for payload in _make_stage_responses(["Verworfene Frage?"]):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=1, monkeypatch=monkeypatch,
    )
    assert db_session.get(Job, job_id).status == "completed"

    drafts = client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"]).json()["drafts"]
    assert len(drafts) == 1

    discard_resp = client.post(
        f"/api/archive/{request_id}/drafts/discard",
        headers=owner["headers"],
        json={"generated_question_ids": [d["id"] for d in drafts]},
    )
    assert discard_resp.status_code == 200
    assert discard_resp.json()["discarded_count"] == 1

    assert client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"]).json()["drafts"] == []
    db_session.expire_all()
    assert len(db_session.scalars(select(Question).where(Question.request_id == request_id)).all()) == 1
    assert db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all() == []


async def test_invalid_llm_response_retries_and_succeeds(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    username = owner["user"].username
    email = owner["user"].email
    collection = finalized_archive_factory(owner["user"])
    request_id = collection["request_id"]

    skeleton, content, improved = _make_stage_responses(["Retry-Frage?"])
    fake_llm.add_response("Kein gültiges JSON")
    for payload in (skeleton, content, improved):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=1, monkeypatch=monkeypatch,
    )

    job = db_session.get(Job, job_id)
    assert job.status == "completed", job.error_message
    assert fake_llm.call_count == 4
    drafts = client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"]).json()["drafts"]
    assert [d["question"] for d in drafts] == ["Retry-Frage?"]


async def test_final_llm_failure_fails_job_without_leftover_drafts(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    username = owner["user"].username
    email = owner["user"].email
    collection = finalized_archive_factory(owner["user"])
    request_id = collection["request_id"]

    # max_attempts=3 in skeleton_service -> 3 ungültige Antworten führen zum endgültigen Fehler.
    for _ in range(3):
        fake_llm.add_response("Ungültiges JSON")

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=1, monkeypatch=monkeypatch,
    )

    db_session.expire_all()
    job = db_session.get(Job, job_id)
    assert job.status == "failed"
    assert job.error_message
    assert db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all() == []
    assert client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"]).json()["drafts"] == []


async def test_legacy_collection_without_types_and_distribution_can_be_extended(
    client,
    db_session,
    db_session_factory,
    two_users,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    legacy_req = GenerationRequest(
        user_id=owner["user"].id,
        topic="Altdaten-Thema",
        language="de",
        count=1,
        types=[],
        difficulty_distribution=None,
    )
    db_session.add(legacy_req)
    db_session.flush()
    legacy_req_id = legacy_req.id
    db_session.add(
        Question(
            request_id=legacy_req_id,
            type="SCQ",
            difficulty="easy",
            stem="Alte Frage?",
            choices=["A", "B"],
            correct_index=0,
        )
    )
    db_session.commit()

    params_resp = client.get(
        f"/api/archive/{legacy_req_id}/generate-more/parameters",
        headers=owner["headers"],
    )
    assert params_resp.status_code == 200
    params = params_resp.json()
    assert params["types"] == ["SCQ"]
    assert params["difficulty_distribution"] == {"easy": 100}

    for payload in _make_stage_responses(["Neue Altdaten-Frage?"]):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], legacy_req_id,
        count=1, monkeypatch=monkeypatch,
    )
    assert db_session.get(Job, job_id).status == "completed"
    drafts = client.get(f"/api/archive/{legacy_req_id}/drafts", headers=owner["headers"]).json()["drafts"]
    assert [d["question"] for d in drafts] == ["Neue Altdaten-Frage?"]


async def test_drafts_belong_to_new_improve_prompt_and_exclude_user_pii(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    username = owner["user"].username
    email = owner["user"].email
    collection = finalized_archive_factory(owner["user"])
    request_id = collection["request_id"]

    previous_prompt = db_session.scalars(
        select(PromptEntry).where(PromptEntry.request_id == request_id)
    ).one()
    # Älteren Prompt zeitlich nach vorne legen, um Sortierungs-Bugs auszuschließen.
    previous_prompt.created_at = datetime.now(timezone.utc) + timedelta(hours=1)
    previous_prompt_id = previous_prompt.id
    db_session.flush()

    skeleton, content, improved = _make_stage_responses(["Prompt-Testfrage?"])
    for payload in (skeleton, content, improved):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=1, monkeypatch=monkeypatch,
    )
    assert db_session.get(Job, job_id).status == "completed"

    db_session.expire_all()
    drafts = db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all()
    assert len(drafts) == 1
    assert drafts[0].prompt_id != previous_prompt_id
    assert drafts[0].prompt.stage == "IMPROVE"
    assert drafts[0].prompt.response_text == improved

    # Datenschutz: weder Benutzername noch E-Mail-Adresse dürfen in Prompts auftauchen.
    for prompt_text in fake_llm.prompts:
        assert username not in prompt_text
        assert email not in prompt_text
    stored_prompts = db_session.scalars(
        select(PromptEntry).where(PromptEntry.request_id == request_id)
    ).all()
    for entry in stored_prompts:
        assert username not in entry.prompt_text
        assert email not in entry.prompt_text


async def test_export_includes_accepted_questions_and_finalize_stays_unchanged(
    client,
    db_session,
    db_session_factory,
    two_users,
    finalized_archive_factory,
    question_prompt_templates,
    fake_llm,
    monkeypatch,
):
    owner, _ = two_users
    collection = finalized_archive_factory(owner["user"], topic="Export-Test", question_count=1)
    request_id = collection["request_id"]

    new_stem = "Eindeutige Exportfrage XYZ?"
    for payload in _make_stage_responses([new_stem]):
        fake_llm.add_response(payload)

    job_id = await _start_and_run_extension(
        client, db_session, db_session_factory, owner["headers"], request_id,
        count=1, monkeypatch=monkeypatch,
    )
    assert db_session.get(Job, job_id).status == "completed"

    drafts = client.get(f"/api/archive/{request_id}/drafts", headers=owner["headers"]).json()["drafts"]
    accept_resp = client.post(
        f"/api/archive/{request_id}/drafts/accept",
        headers=owner["headers"],
        json={"generated_question_ids": [drafts[0]["id"]], "changes": [], "course_ids": []},
    )
    assert accept_resp.status_code == 200

    xml_resp = client.get(f"/api/archive/{request_id}/export/moodle", headers=owner["headers"])
    assert xml_resp.status_code == 200
    assert "Wofür steht SQL?" in xml_resp.text
    assert new_stem in xml_resp.text

    pdf_resp = client.get(f"/api/archive/{request_id}/export/pdf", headers=owner["headers"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    # /api/finalize verhält sich für normale Generierungsaufträge unverändert.
    calls: list[tuple] = []
    monkeypatch.setattr("app.api.routes_generate.run_questions_job", lambda *args: calls.append(args))
    for payload in _make_stage_responses(["Normale Finalize-Frage?"]):
        fake_llm.add_response(payload)

    gen_resp = client.post(
        "/api/generate",
        headers=owner["headers"],
        json={
            "topic": "Finalize Test",
            "language": "de",
            "count": 1,
            "types": ["SCQ"],
            "difficulty_distribution": {"easy": 100, "medium": 0, "hard": 0},
        },
    )
    assert gen_resp.status_code == 200
    db_session.close()
    await run_questions_job(*calls[0], session_factory=db_session_factory)
    job_data = client.get(f"/api/jobs/{gen_resp.json()['job_id']}", headers=owner["headers"]).json()
    normal_req_id = job_data["result_data"]["request_id"]
    normal_q_id = job_data["result_data"]["questions"][0]["id"]

    fin_resp = client.post(
        "/api/finalize",
        headers=owner["headers"],
        json={
            "request_id": normal_req_id,
            "questions": [{"generated_question_id": normal_q_id}],
            "course_ids": [],
        },
    )
    assert fin_resp.status_code == 200
    assert fin_resp.json()["finalized_count"] == 1

