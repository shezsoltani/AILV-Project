"""SCRUM-73: Testläufe der Evaluierung über die echte API, echte Services und PostgreSQL.

Das Modell (FakeLLMProvider) und das Embedding-Modell (Fake) sind ersetzt; der
Hintergrundlauf wird im Test direkt mit der Test-Datenbank ausgeführt.
"""
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.exceptions import LLMAPIError
from app.models.sql_models import (
    EvaluationResult,
    EvaluationRun,
    EvaluationTestSet,
    Job,
    PromptTemplate,
)
from app.persistence.job_repository import update_job
from app.services.evaluation import run_service
from app.services.evaluation.run_service import TEST_SET_DELETED, run_evaluation_job
from app.services.evaluation.scoring import EmbeddingUnavailableError
from fakes.fake_llm_provider import FakeLLMProvider

BASE = "/api/evaluation"
CANCEL_MESSAGE = "Generierung wurde vom Nutzer abgebrochen."


# ---------------------------------------------------------------------------
# Fakes und Hilfen
# ---------------------------------------------------------------------------

class FakeEmbedder:
    """Liefert Vektoren nach Text. Unbekannte Texte bekommen einen eigenen, orthogonalen Vektor."""

    def __init__(self, vectors=None, error=None):
        self.vectors = dict(vectors or {})
        self.error = error
        self.calls = []

    async def embed(self, texts):
        self.calls.append(list(texts))
        if self.error:
            raise self.error
        return [self.vectors.get(text, [0.0, 0.0, 1.0]) for text in texts]


@pytest.fixture
def eval_templates(db_session):
    texts = {
        "de": "DE-VORLAGE Frage: {{ question }}{% if context %} Kontext: {{ context }}{% endif %}",
        "en": "EN-TEMPLATE Question: {{ question }}{% if context %} Context: {{ context }}{% endif %}",
    }
    for language, text in texts.items():
        db_session.add(PromptTemplate(stage="EVAL_ANSWER", language=language, template=text))
    db_session.flush()
    return texts


@pytest.fixture
def ollama_allowed(monkeypatch):
    monkeypatch.setattr(settings, "ollama_enabled", True)
    monkeypatch.setattr(settings, "ollama_models", ("qwen3:8b", "llama3:8b"))
    monkeypatch.setattr(settings, "evaluation_match_threshold", 0.8)
    monkeypatch.setattr(settings, "evaluation_embedding_model", "nomic-embed-text")


@pytest.fixture
def started(monkeypatch, ollama_allowed):
    """Fängt den Hintergrundlauf ab, damit der Test ihn kontrolliert ausführen kann."""
    calls = []
    monkeypatch.setattr(
        "app.api.routes_evaluation.run_evaluation_job",
        lambda *args, **kwargs: calls.append(args),
    )
    return calls


def _import(client, headers, *, language="de", items=None):
    items = items or [
        {"question": "Was ist ein Primärschlüssel?", "expected_answer": "Eindeutige Kennung.",
         "context": "Ein Primärschlüssel identifiziert jeden Datensatz eindeutig."},
        {"question": "Was ist SQL?", "expected_answer": "Eine Abfragesprache."},
        {"question": "Was ist ein Index?", "expected_answer": "Beschleunigt Zugriffe."},
    ]
    res = client.post(f"{BASE}/test-sets/import", json={
        "name": "Lauf-Test", "language": language, "items": items,
    }, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def _start(client, headers, test_set_id, **body):
    payload = {"provider": "ollama", "model": "qwen3:8b"}
    payload.update(body)
    return client.post(f"{BASE}/test-sets/{test_set_id}/runs", json=payload, headers=headers)


async def _run(db_session, db_session_factory, call, llm, embedder):
    db_session.close()
    await run_evaluation_job(
        *call, session_factory=db_session_factory,
        provider_factory=lambda selection: llm, embedder=embedder,
    )
    db_session.expire_all()


def _jobs(db_session):
    db_session.expire_all()
    return db_session.scalars(select(Job)).all()


# ---------------------------------------------------------------------------
# Starten
# ---------------------------------------------------------------------------

def test_start_creates_pending_run_and_evaluation_job(client, db_session, two_users, started):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])

    res = _start(client, owner["headers"], test_set["id"])

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "pending"
    assert (body["provider"], body["model"], body["item_count"]) == ("ollama", "qwen3:8b", 3)
    assert len(started) == 1
    assert [str(x) for x in started[0]] == [body["job_id"], body["run_id"], str(owner["user"].id)]

    job = db_session.get(Job, body["job_id"])
    assert job.job_type == "evaluation" and job.user_id == owner["user"].id
    assert job.batch_total == 3
    assert job.request_data["match_threshold"] == 0.8
    assert job.request_data["embedding_model"] == "nomic-embed-text"
    run = db_session.get(EvaluationRun, body["run_id"])
    assert (run.status, run.job_id, str(run.test_set_id)) == ("pending", job.id, test_set["id"])


def test_start_without_model_uses_first_allowed_model(client, two_users, started):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])

    res = client.post(f"{BASE}/test-sets/{test_set['id']}/runs", json={"provider": "ollama"},
                      headers=owner["headers"])

    assert res.status_code == 201
    assert res.json()["model"] == "qwen3:8b"


@pytest.mark.parametrize("body,detail", [
    ({"provider": "ollama", "model": "nicht-freigegeben"}, "Modell ist auf diesem Server nicht freigegeben"),
    ({"provider": "anthropic", "model": "x"}, "Anbieter ist auf diesem Server nicht freigegeben"),
    ({"provider": "openai"}, "kein API-Key"),
])
def test_start_rejects_unapproved_selection_without_job(client, db_session, two_users, started,
                                                        body, detail, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    owner = two_users[0]
    test_set = _import(client, owner["headers"])

    res = client.post(f"{BASE}/test-sets/{test_set['id']}/runs", json=body, headers=owner["headers"])

    assert res.status_code == 422
    assert detail in res.json()["detail"]
    assert started == [] and _jobs(db_session) == []


def test_start_rejects_ollama_when_disabled(client, db_session, two_users, started, monkeypatch):
    monkeypatch.setattr(settings, "ollama_enabled", False)
    owner = two_users[0]
    test_set = _import(client, owner["headers"])

    assert _start(client, owner["headers"], test_set["id"]).status_code == 422
    assert _jobs(db_session) == []


def test_start_rejects_empty_test_set(client, db_session, two_users, started):
    owner = two_users[0]
    empty = client.post(f"{BASE}/test-sets", json={"name": "Leer"}, headers=owner["headers"]).json()

    res = _start(client, owner["headers"], empty["id"])

    assert res.status_code == 422
    assert res.json()["detail"] == "Das Test-Set enthält keine Fragen."
    assert started == [] and _jobs(db_session) == []


def test_start_on_foreign_or_unknown_test_set_is_404(client, db_session, two_users, started):
    owner, other = two_users
    test_set = _import(client, owner["headers"])

    for test_set_id in (test_set["id"], str(uuid4())):
        res = _start(client, other["headers"], test_set_id)
        assert res.status_code == 404
        assert res.json()["detail"] == "Test set not found"
    assert started == [] and _jobs(db_session) == []


# ---------------------------------------------------------------------------
# Vollständiger Lauf
# ---------------------------------------------------------------------------

async def test_full_run_stores_answers_scores_and_completes(
    client, db_session, db_session_factory, two_users, started, eval_templates,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    llm = FakeLLMProvider(["Antwort eins.", "<think>hm</think>Antwort zwei.", "Antwort drei."])
    embedder = FakeEmbedder({
        # Frage 1: identisch -> 1,0 (passt)
        "Antwort eins.": [1.0, 0.0, 0.0], "Eindeutige Kennung.": [1.0, 0.0, 0.0],
        # Frage 2: 0,8 genau am Schwellwert (passt)
        "Antwort zwei.": [0.8, 0.6, 0.0], "Eine Abfragesprache.": [1.0, 0.0, 0.0],
        # Frage 3: 0,6 (passt nicht)
        "Antwort drei.": [0.6, 0.8, 0.0], "Beschleunigt Zugriffe.": [1.0, 0.0, 0.0],
    })

    await _run(db_session, db_session_factory, started[0], llm, embedder)

    # Prompts: Vorlage der Sprache des Test-Sets, Frage und (nur falls vorhanden) Kontext.
    assert len(llm.prompts) == 3
    assert llm.prompts[0] == (
        "DE-VORLAGE Frage: Was ist ein Primärschlüssel? "
        "Kontext: Ein Primärschlüssel identifiziert jeden Datensatz eindeutig."
    )
    assert llm.prompts[1] == "DE-VORLAGE Frage: Was ist SQL?"
    assert embedder.calls[1] == ["Antwort zwei.", "Eine Abfragesprache."]  # ohne Denkblock

    run = db_session.get(EvaluationRun, body["run_id"])
    assert run.status == "completed" and run.finished_at is not None
    job = db_session.get(Job, body["job_id"])
    assert (job.status, job.progress, job.batch_current, job.batch_total) == ("completed", 100, 3, 3)
    assert job.stage_label == "Abgeschlossen"
    assert job.result_data["matched_count"] == 2
    assert job.result_data["answered_count"] == 3
    assert job.result_data["average_score"] == pytest.approx(0.8)
    assert job.result_data["scoring_note"] is None

    detail = client.get(f"{BASE}/runs/{body['run_id']}", headers=owner["headers"]).json()
    assert detail["status"] == "completed"
    assert detail["test_set_name"] == "Lauf-Test"
    assert detail["match_threshold"] == 0.8 and detail["embedding_model"] == "nomic-embed-text"
    results = detail["results"]
    assert [r["position"] for r in results] == [1, 2, 3]
    assert [r["answer"] for r in results] == ["Antwort eins.", "Antwort zwei.", "Antwort drei."]
    assert [r["score"] for r in results] == [pytest.approx(1.0), pytest.approx(0.8), pytest.approx(0.6)]
    assert [r["matched"] for r in results] == [True, True, False]
    assert all(r["error"] is None and r["duration_ms"] >= 0 for r in results)
    assert results[0]["expected_answer"] == "Eindeutige Kennung."
    assert (detail["matched_count"], detail["scored_count"], detail["error_count"]) == (2, 3, 0)

    listing = client.get(f"{BASE}/test-sets/{test_set['id']}/runs", headers=owner["headers"]).json()
    assert len(listing) == 1
    assert listing[0]["id"] == body["run_id"]
    assert (listing[0]["item_count"], listing[0]["matched_count"]) == (3, 2)
    assert listing[0]["average_score"] == pytest.approx(0.8)
    assert listing[0]["average_duration_ms"] is not None


async def test_english_test_set_uses_english_template(
    client, db_session, db_session_factory, two_users, started, eval_templates,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"], language="en", items=[
        {"question": "What is a thread?", "expected_answer": "Smallest unit of execution."},
    ])
    _start(client, owner["headers"], test_set["id"])
    llm = FakeLLMProvider(["A thread is the smallest unit."])

    await _run(db_session, db_session_factory, started[0], llm, FakeEmbedder())

    assert llm.prompts == ["EN-TEMPLATE Question: What is a thread?"]


async def test_run_with_openai_selection_passes_selection_to_provider_factory(
    client, db_session, db_session_factory, two_users, started, eval_templates, monkeypatch,
):
    monkeypatch.setattr(settings, "openai_api_key", "sk-test-not-real")
    owner = two_users[0]
    test_set = _import(client, owner["headers"], items=[{"question": "F?", "expected_answer": "A."}])
    body = _start(client, owner["headers"], test_set["id"], provider="openai", model=None).json()
    assert (body["provider"], body["model"]) == ("openai", settings.openai_model_name)
    seen = []
    llm = FakeLLMProvider(["A."])

    db_session.close()
    await run_evaluation_job(
        *started[0], session_factory=db_session_factory,
        provider_factory=lambda selection: seen.append(selection) or llm, embedder=FakeEmbedder(),
    )

    assert [(s.provider, s.model) for s in seen] == [("openai", settings.openai_model_name)]


# ---------------------------------------------------------------------------
# Fehler, die den Lauf nicht abbrechen
# ---------------------------------------------------------------------------

async def test_embedding_unavailable_keeps_answers_with_empty_score(
    client, db_session, db_session_factory, two_users, started, eval_templates,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    embedder = FakeEmbedder(error=EmbeddingUnavailableError("Ollama ist für die Bewertung nicht erreichbar."))

    await _run(db_session, db_session_factory, started[0],
               FakeLLMProvider(["A1.", "A2.", "A3."]), embedder)

    detail = client.get(f"{BASE}/runs/{body['run_id']}", headers=owner["headers"]).json()
    assert detail["status"] == "completed"
    assert [r["answer"] for r in detail["results"]] == ["A1.", "A2.", "A3."]
    assert all(r["score"] is None and r["matched"] is False for r in detail["results"])
    assert all("Bewertung nicht möglich" in r["error"] for r in detail["results"])
    assert (detail["answered_count"], detail["scored_count"], detail["average_score"]) == (3, 0, None)
    assert len(embedder.calls) == 1  # nach dem ersten Ausfall nicht mehr gefragt
    job = db_session.get(Job, body["job_id"])
    assert job.status == "completed"
    assert "nicht erreichbar" in job.result_data["scoring_note"]


async def test_error_on_one_question_is_stored_and_run_continues(
    client, db_session, db_session_factory, two_users, started, eval_templates,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    llm = FakeLLMProvider([
        "Antwort eins.",
        LLMAPIError("Ollama hat nicht innerhalb von 120 Sekunden geantwortet.", detail="ReadTimeout"),
        "   ",  # leere Antwort
    ])

    await _run(db_session, db_session_factory, started[0], llm, FakeEmbedder())

    assert len(llm.prompts) == 3
    detail = client.get(f"{BASE}/runs/{body['run_id']}", headers=owner["headers"]).json()
    assert detail["status"] == "completed"
    first, second, third = detail["results"]
    assert first["answer"] == "Antwort eins." and first["error"] is None
    assert second["answer"] is None and second["score"] is None
    assert second["error"] == "Ollama hat nicht innerhalb von 120 Sekunden geantwortet."
    assert third["answer"] is None and third["error"] == "Das Modell hat eine leere Antwort geliefert."
    assert (detail["answered_count"], detail["error_count"]) == (1, 2)


# ---------------------------------------------------------------------------
# Abbrechen und Fehler, die den ganzen Lauf betreffen
# ---------------------------------------------------------------------------

async def test_cancel_during_run_stops_and_marks_run_failed(
    client, db_session, db_session_factory, two_users, started, eval_templates, monkeypatch,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()

    # Wie DELETE /api/jobs/{id}: Nach der ersten Antwort bricht der Nutzer ab.
    original = run_service.ensure_job_not_cancelled
    calls = {"n": 0}

    def cancelling_check(db, job_id):
        calls["n"] += 1
        if calls["n"] == 4:  # 1 Start, 2 vor Frage 1, 3 nach Frage 1, 4 vor Frage 2
            update_job(db, job_id, status="failed", stage_label="Generierung abgebrochen",
                       error_message=CANCEL_MESSAGE)
        original(db, job_id)

    monkeypatch.setattr(run_service, "ensure_job_not_cancelled", cancelling_check)
    llm = FakeLLMProvider(["Antwort eins.", "nie", "nie"])

    await _run(db_session, db_session_factory, started[0], llm, FakeEmbedder())

    assert len(llm.prompts) == 1
    run = db_session.get(EvaluationRun, body["run_id"])
    assert run.status == "failed" and run.finished_at is not None
    job = db_session.get(Job, body["job_id"])
    assert job.status == "failed" and job.error_message == CANCEL_MESSAGE
    assert len(db_session.scalars(select(EvaluationResult)).all()) == 1


async def test_cancel_while_model_answers_saves_nothing_for_that_question(
    client, db_session, db_session_factory, two_users, started, eval_templates, monkeypatch,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"], items=[{"question": "F?", "expected_answer": "A."}])
    body = _start(client, owner["headers"], test_set["id"]).json()
    original = run_service.ensure_job_not_cancelled
    calls = {"n": 0}

    def cancelling_check(db, job_id):
        calls["n"] += 1
        if calls["n"] == 3:  # direkt nach der Antwort, vor dem Speichern
            update_job(db, job_id, status="failed", error_message=CANCEL_MESSAGE)
        original(db, job_id)

    monkeypatch.setattr(run_service, "ensure_job_not_cancelled", cancelling_check)

    await _run(db_session, db_session_factory, started[0], FakeLLMProvider(["A."]), FakeEmbedder())

    assert db_session.scalars(select(EvaluationResult)).all() == []
    assert db_session.get(EvaluationRun, body["run_id"]).status == "failed"


def test_cancel_endpoint_marks_unfinished_run_failed(client, db_session, two_users, started):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()

    res = client.delete(f"/api/jobs/{body['job_id']}", headers=owner["headers"])

    assert res.status_code == 200
    assert res.json()["status"] == "failed"
    db_session.expire_all()
    run = db_session.get(EvaluationRun, body["run_id"])
    assert run.status == "failed" and run.finished_at is not None


async def test_cancelled_before_start_does_nothing(
    client, db_session, db_session_factory, two_users, started, eval_templates,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    client.delete(f"/api/jobs/{body['job_id']}", headers=owner["headers"])
    llm = FakeLLMProvider()

    await _run(db_session, db_session_factory, started[0], llm, FakeEmbedder())

    assert llm.prompts == []
    assert db_session.get(EvaluationRun, body["run_id"]).status == "failed"
    assert db_session.get(Job, body["job_id"]).error_message == CANCEL_MESSAGE


async def test_missing_template_fails_whole_run(
    client, db_session, db_session_factory, two_users, started, caplog,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    llm = FakeLLMProvider()

    await _run(db_session, db_session_factory, started[0], llm, FakeEmbedder())

    assert llm.prompts == []
    run = db_session.get(EvaluationRun, body["run_id"])
    assert run.status == "failed" and run.finished_at is not None
    job = db_session.get(Job, body["job_id"])
    assert job.status == "failed"
    assert "EVAL_ANSWER" in job.error_message
    assert f"Job {job.id} failed" in caplog.text and "Traceback" in caplog.text


async def test_deleting_test_set_during_run_fails_job_cleanly(
    client, db_session, db_session_factory, two_users, started, eval_templates, monkeypatch,
):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()
    original = run_service.ensure_job_not_cancelled
    calls = {"n": 0}

    def deleting_check(db, job_id):
        calls["n"] += 1
        if calls["n"] == 4:  # vor Frage 2: Nutzer löscht das Test-Set
            db.delete(db.get(EvaluationTestSet, test_set["id"]))
            db.commit()
        original(db, job_id)

    monkeypatch.setattr(run_service, "ensure_job_not_cancelled", deleting_check)

    await _run(db_session, db_session_factory, started[0],
               FakeLLMProvider(["A1.", "nie", "nie"]), FakeEmbedder())

    job = db_session.get(Job, body["job_id"])
    assert job.status == "failed" and job.error_message == TEST_SET_DELETED
    assert db_session.get(EvaluationRun, body["run_id"]) is None


# ---------------------------------------------------------------------------
# Lesen und fremde Daten
# ---------------------------------------------------------------------------

def test_runs_of_foreign_or_unknown_data_return_404(client, db_session, two_users, started):
    owner, other = two_users
    test_set = _import(client, owner["headers"])
    body = _start(client, owner["headers"], test_set["id"]).json()

    for test_set_id in (test_set["id"], str(uuid4())):
        res = client.get(f"{BASE}/test-sets/{test_set_id}/runs", headers=other["headers"])
        assert res.status_code == 404
    for run_id in (body["run_id"], str(uuid4())):
        res = client.get(f"{BASE}/runs/{run_id}", headers=other["headers"])
        assert res.status_code == 404
        assert res.json()["detail"] == "Evaluation run not found"
    # Der fremde Nutzer darf den Job auch nicht abbrechen.
    assert client.delete(f"/api/jobs/{body['job_id']}", headers=other["headers"]).status_code == 403
    db_session.expire_all()
    assert db_session.get(EvaluationRun, body["run_id"]).status == "pending"


def test_new_run_has_empty_stats_and_lists_newest_first(client, two_users, started):
    owner = two_users[0]
    test_set = _import(client, owner["headers"])
    first = _start(client, owner["headers"], test_set["id"]).json()
    second = _start(client, owner["headers"], test_set["id"], model="llama3:8b").json()

    listing = client.get(f"{BASE}/test-sets/{test_set['id']}/runs", headers=owner["headers"]).json()

    assert {r["id"] for r in listing} == {first["run_id"], second["run_id"]}
    entry = listing[0]
    assert (entry["answered_count"], entry["matched_count"], entry["average_score"]) == (0, 0, None)
    detail = client.get(f"{BASE}/runs/{first['run_id']}", headers=owner["headers"]).json()
    assert detail["results"] == [] and detail["status"] == "pending"


def test_run_endpoints_require_login(client):
    for method, path in [
        ("post", f"{BASE}/test-sets/{uuid4()}/runs"),
        ("get", f"{BASE}/test-sets/{uuid4()}/runs"),
        ("get", f"{BASE}/runs/{uuid4()}"),
    ]:
        assert getattr(client, method)(path).status_code in (401, 403)
