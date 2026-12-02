"""FACT_CHECK Ende zu Ende (SCRUM-15): HTTP-Request, echter Job Runner, vier Stufen, PostgreSQL, Archiv.

Echt sind Route, Job Runner, Batch Runner, Orchestrator, ``run_stage``, Vorlagen aus der Test-DB,
Validatoren, Wiederholungen und SQL-Speicherung. Nur das Sprachmodell ist ``FakeLLMProvider``.
"""
import json
from collections import Counter
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models.sql_models import GeneratedQuestion, PromptEntry, PromptTemplate
from app.services.generation.fact_check_service import NOT_CHECKED_NOTE
from app.services.job_runner import run_questions_job
from fakes.fake_llm_provider import FakeLLMProvider

CONTEXT = (
    "SQL steht für Structured Query Language.\n"
    "Ein Primärschlüssel identifiziert jede Zeile einer Tabelle eindeutig."
)
QUOTE_SQL = "SQL steht für Structured Query Language."
QUOTE_PK = "Ein Primärschlüssel identifiziert jede Zeile einer Tabelle eindeutig."

# Kurze Vorlage mit denselben Jinja-Bausteinen wie die echte FACT_CHECK-Vorlage (db-init).
FACT_CHECK_TEMPLATE = (
    "Quellenprüfung der Fragen: {{questions_raw}}\n"
    "{% if context_text %}{{ context_text }}{% endif %}\n"
    "{% if upload_context %}{{ upload_context }}{% endif %}\n"
    "{% if previous_error is defined and previous_error %}"
    "FEHLER: {{ previous_error }} (Versuch {{ attempt }}){% endif %}"
)

STAGE_MARKERS = {
    "SKELETON": "Fragenstrukturen",
    "CONTENT": "Formuliere deutsche Fragen",
    "IMPROVE": "Prüfe und verbessere",
    "FACT_CHECK": "Quellenprüfung der Fragen",
}


def _stage_of(prompt):
    matches = [stage for stage, marker in STAGE_MARKERS.items() if marker in prompt]
    assert len(matches) == 1, prompt
    return matches[0]


def _batch(count):
    ids = [str(uuid4()) for _ in range(count)]
    skeleton = [{"id": i, "type": "SCQ", "difficulty": "easy"} for i in ids]
    content = [
        {**s, "stem": f"Frage {n}?", "choices": ["Ja", "Nein"], "correct_index": 0,
         "rationale": f"Begründung {n}"}
        for n, s in enumerate(skeleton, start=1)
    ]
    improved = [{**c, "stem": f"Verbesserte {c['stem']}"} for c in content]
    return ids, skeleton, content, improved


def _fact_check(ids, quote=QUOTE_SQL):
    return json.dumps([
        {"id": i, "status": "supported", "evidence": [quote], "note": "Belegt."} for i in ids
    ], ensure_ascii=False)


@pytest.fixture
def fact_check_template(db_session, question_prompt_templates):
    template = PromptTemplate(stage="FACT_CHECK", language="de", template=FACT_CHECK_TEMPLATE)
    db_session.add(template)
    db_session.flush()
    return template


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLMProvider()
    monkeypatch.setattr("app.services.llm_client.get_default_llm_provider", lambda: fake)
    monkeypatch.setattr("app.services.batch_runner.create_provider", lambda req: fake)
    monkeypatch.setattr("app.services.generation.orchestrator.create_provider", lambda req: fake)
    return fake


def _start_job(client, monkeypatch, owner, request_body):
    calls = []
    monkeypatch.setattr(
        "app.api.routes_generate.run_questions_job", lambda *args, **kwargs: calls.append(args)
    )
    response = client.post("/api/generate", json=request_body, headers=owner["headers"])
    assert response.status_code == 200, response.text
    return calls[0]


async def _run(db_session, db_session_factory, job_args):
    db_session.close()
    await run_questions_job(*job_args, session_factory=db_session_factory)


def _request(count, **extra):
    return {
        "topic": "Relationale Datenbanken", "language": "de", "count": count,
        "types": ["SCQ"], "difficulty_distribution": {"easy": 100, "medium": 0, "hard": 0},
        **extra,
    }


def _job_result(client, owner, job_id):
    body = client.get(f"/api/jobs/{job_id}", headers=owner["headers"]).json()
    assert body["status"] == "completed", body
    assert body["progress"] == 100
    return body["result_data"]


async def test_job_with_context_stores_and_returns_fact_check(
    client, db_session, db_session_factory, two_users, fact_check_template, fake_llm, monkeypatch
):
    owner = two_users[0]
    ids, skeleton, content, improved = _batch(2)
    for r in (json.dumps(skeleton), json.dumps(content), json.dumps(improved), _fact_check(ids)):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(2, context_text=CONTEXT))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    assert [_stage_of(p) for p in fake_llm.prompts] == ["SKELETON", "CONTENT", "IMPROVE", "FACT_CHECK"]
    assert CONTEXT in fake_llm.prompts[-1]
    for q in result["questions"]:
        assert q["fact_check"] == {"status": "supported", "evidence": [QUOTE_SQL], "note": "Belegt."}

    request_id = UUID(result["request_id"])
    db_session.expire_all()
    stored = db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == request_id)
    ).all()
    assert len(stored) == 2
    assert {q.fact_check["status"] for q in stored} == {"supported"}
    prompts = db_session.scalars(select(PromptEntry).where(PromptEntry.request_id == request_id)).all()
    assert Counter(p.stage for p in prompts) == {"SKELETON": 1, "CONTENT": 1, "IMPROVE": 1, "FACT_CHECK": 1}

    # Nach dem Übernehmen steht das Ergebnis auch im Archiv.
    res = client.post("/api/finalize", json={
        "request_id": str(request_id),
        "questions": [{"generated_question_id": str(q.id)} for q in stored],
    }, headers=owner["headers"])
    assert res.status_code == 200, res.text
    archive = client.get(f"/api/archive/{request_id}/questions", headers=owner["headers"]).json()
    assert {q["fact_check"]["status"] for q in archive["questions"]} == {"supported"}


async def test_job_with_invented_quotes_completes_with_not_checked(
    client, db_session, db_session_factory, two_users, fact_check_template, fake_llm, monkeypatch
):
    owner = two_users[0]
    ids, skeleton, content, improved = _batch(1)
    invented = _fact_check(ids, quote="SQL ist eine Programmiersprache für Spiele.")
    for r in (json.dumps(skeleton), json.dumps(content), json.dumps(improved), invented, invented, invented):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(1, upload_context=CONTEXT))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    assert [_stage_of(p) for p in fake_llm.prompts].count("FACT_CHECK") == 3
    assert "FEHLER:" in fake_llm.prompts[-1]
    assert result["questions"][0]["fact_check"] == {
        "status": "not_checked", "evidence": [], "note": NOT_CHECKED_NOTE,
    }


async def test_job_without_fact_check_template_completes_with_not_checked(
    client, db_session, db_session_factory, two_users, question_prompt_templates, fake_llm, monkeypatch
):
    """Datenbank ohne Migration 003: der Auftrag läuft trotzdem durch."""
    owner = two_users[0]
    _, skeleton, content, improved = _batch(1)
    for r in (json.dumps(skeleton), json.dumps(content), json.dumps(improved)):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(1, context_text=CONTEXT))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    assert result["questions"][0]["fact_check"]["status"] == "not_checked"
    assert fake_llm.call_count == 3


async def test_job_without_context_has_no_fact_check(
    client, db_session, db_session_factory, two_users, fact_check_template, fake_llm, monkeypatch
):
    owner = two_users[0]
    _, skeleton, content, improved = _batch(1)
    for r in (json.dumps(skeleton), json.dumps(content), json.dumps(improved)):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(1))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    assert [_stage_of(p) for p in fake_llm.prompts] == ["SKELETON", "CONTENT", "IMPROVE"]
    assert result["questions"][0]["fact_check"] is None


async def test_each_batch_checks_its_own_questions(
    client, db_session, db_session_factory, two_users, fact_check_template, fake_llm, monkeypatch
):
    owner = two_users[0]
    ids_1, s1, c1, i1 = _batch(10)
    ids_2, s2, c2, i2 = _batch(2)
    for r in (
        json.dumps(s1), json.dumps(c1), json.dumps(i1), _fact_check(ids_1, QUOTE_SQL),
        json.dumps(s2), json.dumps(c2), json.dumps(i2), _fact_check(ids_2, QUOTE_PK),
    ):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(12, context_text=CONTEXT))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    assert len(result["questions"]) == 12
    fact_check_prompts = [p for p in fake_llm.prompts if _stage_of(p) == "FACT_CHECK"]
    assert len(fact_check_prompts) == 2
    assert all(i in fact_check_prompts[0] for i in ids_1)
    assert not any(i in fact_check_prompts[0] for i in ids_2)
    assert all(i in fact_check_prompts[1] for i in ids_2)
    evidence = [q["fact_check"]["evidence"] for q in result["questions"]]
    assert evidence == [[QUOTE_SQL]] * 10 + [[QUOTE_PK]] * 2


async def test_job_keeps_valid_results_when_one_quote_stays_wrong(
    client, db_session, db_session_factory, two_users, fact_check_template, fake_llm, monkeypatch
):
    owner = two_users[0]
    ids, skeleton, content, improved = _batch(2)
    mixed = json.dumps([
        {"id": ids[0], "status": "supported", "evidence": [QUOTE_PK], "note": "Belegt."},
        {"id": ids[1], "status": "supported", "evidence": ["SQL ist eine Programmiersprache für Spiele."],
         "note": "Erfunden."},
    ], ensure_ascii=False)
    for r in (json.dumps(skeleton), json.dumps(content), json.dumps(improved), mixed, mixed, mixed):
        fake_llm.add_response(r)
    job_args = _start_job(client, monkeypatch, owner, _request(2, context_text=CONTEXT))

    await _run(db_session, db_session_factory, job_args)

    result = _job_result(client, owner, job_args[0])
    statuses = [q["fact_check"]["status"] for q in result["questions"]]
    assert statuses == ["supported", "not_checked"]
    assert result["questions"][0]["fact_check"]["evidence"] == [QUOTE_PK]

    db_session.expire_all()
    stored = db_session.scalars(
        select(GeneratedQuestion).where(GeneratedQuestion.request_id == UUID(result["request_id"]))
    ).all()
    assert sorted(q.fact_check["status"] for q in stored) == ["not_checked", "supported"]
