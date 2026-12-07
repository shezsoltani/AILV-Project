"""SCRUM-19: Test-Sets und Testfragen der Evaluierung über die API verwalten.

Regeln (Epic SCRUM-72):
- Jeder sieht und ändert nur eigene Test-Sets und Fragen; fremde oder unbekannte IDs ergeben 404.
- Name, Frage und erwartete Antwort dürfen nicht leer sein, Kontext höchstens 5000 Zeichen,
  höchstens 100 Fragen pro Test-Set. Verstöße ergeben 422.
- Löschen eines Test-Sets löscht Fragen, Testläufe und Ergebnisse mit (ON DELETE CASCADE).
- Import legt ein Test-Set samt Fragen an (Format SCRUM-74), alles oder nichts.

Echte Routen, echte Services und PostgreSQL; keine KI-Aufrufe.
"""
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models.sql_models import (
    EvaluationItem,
    EvaluationResult,
    EvaluationRun,
    EvaluationTestSet,
    Job,
)

BASE = "/api/evaluation"


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------

def _create(client, headers, **body):
    payload = {"name": "Grundlagen KI", "language": "de"}
    payload.update(body)
    return client.post(f"{BASE}/test-sets", json=payload, headers=headers)


def _add_item(client, headers, test_set_id, question="Was ist ein Neuron?",
              expected="Eine Recheneinheit im Netz.", context=None):
    body = {"question": question, "expected_answer": expected}
    if context is not None:
        body["context"] = context
    return client.post(f"{BASE}/test-sets/{test_set_id}/items", json=body, headers=headers)


def _import_payload(count=3, **overrides):
    payload = {
        "name": "Testset Grundlagen",
        "language": "de",
        "description": "Erstes Test-Set",
        "items": [
            {
                "question": f"Frage {i}?",
                "expected_answer": f"Antwort {i}.",
                "context": f"Kontext {i}." if i % 2 else None,
            }
            for i in range(1, count + 1)
        ],
    }
    payload.update(overrides)
    return payload


def _count(db_session, model, *where):
    db_session.expire_all()
    return db_session.scalar(select(func.count()).select_from(model).where(*where))


# ---------------------------------------------------------------------------
# Test-Sets anlegen, lesen, ändern
# ---------------------------------------------------------------------------

def test_create_and_list_test_sets_with_item_count(client, two_users):
    owner = two_users[0]["headers"]

    res = _create(client, owner, name="  Grundlagen KI  ", description="  Kurz  ")
    assert res.status_code == 201, res.text
    created = res.json()
    assert created["name"] == "Grundlagen KI"
    assert created["description"] == "Kurz"
    assert created["language"] == "de"
    assert created["item_count"] == 0
    assert created["items"] == []

    _add_item(client, owner, created["id"])
    _add_item(client, owner, created["id"], question="Zweite Frage?")
    empty = _create(client, owner, name="Leer", language="en").json()

    listing = client.get(f"{BASE}/test-sets", headers=owner)
    assert listing.status_code == 200
    counts = {entry["id"]: entry["item_count"] for entry in listing.json()}
    assert counts == {created["id"]: 2, empty["id"]: 0}
    # Liste enthält keine Fragen, nur die Anzahl.
    assert all("items" not in entry for entry in listing.json())


def test_create_defaults_language_to_de_and_empty_description_to_null(client, two_users):
    owner = two_users[0]["headers"]

    res = client.post(f"{BASE}/test-sets", json={"name": "Ohne Sprache", "description": "   "},
                      headers=owner)

    assert res.status_code == 201
    assert res.json()["language"] == "de"
    assert res.json()["description"] is None


def test_get_test_set_returns_items_in_order(client, two_users):
    owner = two_users[0]["headers"]
    test_set = _create(client, owner).json()
    for i in range(1, 4):
        _add_item(client, owner, test_set["id"], question=f"Frage {i}?", context=f"K{i}")

    res = client.get(f"{BASE}/test-sets/{test_set['id']}", headers=owner)

    assert res.status_code == 200
    body = res.json()
    assert body["item_count"] == 3
    assert [item["position"] for item in body["items"]] == [1, 2, 3]
    assert [item["question"] for item in body["items"]] == ["Frage 1?", "Frage 2?", "Frage 3?"]
    assert body["items"][0]["context"] == "K1"
    assert all(item["test_set_id"] == test_set["id"] for item in body["items"])


def test_update_renames_and_keeps_unsent_fields(client, two_users):
    owner = two_users[0]["headers"]
    test_set = _create(client, owner, language="en", description="Bleibt").json()

    res = client.put(f"{BASE}/test-sets/{test_set['id']}", json={"name": "Neuer Name"},
                     headers=owner)

    assert res.status_code == 200, res.text
    assert res.json()["name"] == "Neuer Name"
    assert res.json()["language"] == "en"
    assert res.json()["description"] == "Bleibt"


def test_update_can_change_language_and_remove_description(client, two_users):
    owner = two_users[0]["headers"]
    test_set = _create(client, owner, description="Weg damit").json()

    res = client.put(
        f"{BASE}/test-sets/{test_set['id']}",
        json={"name": "Englisch", "language": "en", "description": None},
        headers=owner,
    )

    assert res.status_code == 200
    assert res.json()["language"] == "en"
    assert res.json()["description"] is None


# ---------------------------------------------------------------------------
# Testfragen
# ---------------------------------------------------------------------------

def test_add_update_and_delete_item(client, db_session, two_users):
    owner = two_users[0]["headers"]
    test_set = _create(client, owner).json()
    first = _add_item(client, owner, test_set["id"], question="Eins?").json()
    second = _add_item(client, owner, test_set["id"], question="Zwei?").json()
    third = _add_item(client, owner, test_set["id"], question="Drei?").json()
    assert [first["position"], second["position"], third["position"]] == [1, 2, 3]

    res = client.put(
        f"{BASE}/items/{second['id']}",
        json={"question": " Zwei neu? ", "expected_answer": "Neu.", "context": "Mit Kontext"},
        headers=owner,
    )
    assert res.status_code == 200, res.text
    assert res.json()["question"] == "Zwei neu?"
    assert res.json()["expected_answer"] == "Neu."
    assert res.json()["context"] == "Mit Kontext"
    assert res.json()["position"] == 2

    # Kontext lässt sich wieder entfernen.
    res = client.put(f"{BASE}/items/{second['id']}",
                     json={"question": "Zwei neu?", "expected_answer": "Neu."}, headers=owner)
    assert res.json()["context"] is None

    res = client.delete(f"{BASE}/items/{first['id']}", headers=owner)
    assert res.status_code == 200
    assert res.json() == {"success": True, "item_id": first["id"], "test_set_id": test_set["id"]}

    # Die übrigen Fragen rücken nach, ohne Lücke.
    detail = client.get(f"{BASE}/test-sets/{test_set['id']}", headers=owner).json()
    assert [(i["question"], i["position"]) for i in detail["items"]] == [("Zwei neu?", 1), ("Drei?", 2)]

    # Neue Frage kommt ans Ende.
    fourth = _add_item(client, owner, test_set["id"], question="Vier?").json()
    assert fourth["position"] == 3
    assert _count(db_session, EvaluationItem, EvaluationItem.test_set_id == test_set["id"]) == 3


def test_item_limit_of_100(client, db_session, two_users):
    owner = two_users[0]["headers"]
    test_set = client.post(f"{BASE}/test-sets/import",
                           json=_import_payload(count=100), headers=owner).json()
    assert test_set["item_count"] == 100

    res = _add_item(client, owner, test_set["id"])

    assert res.status_code == 422
    assert "100" in res.json()["detail"]
    assert _count(db_session, EvaluationItem, EvaluationItem.test_set_id == test_set["id"]) == 100

    # Nach dem Löschen einer Frage ist wieder Platz.
    client.delete(f"{BASE}/items/{test_set['items'][0]['id']}", headers=owner)
    assert _add_item(client, owner, test_set["id"]).status_code == 201


# ---------------------------------------------------------------------------
# Import (Format SCRUM-74)
# ---------------------------------------------------------------------------

def test_import_creates_test_set_with_items(client, db_session, two_users):
    owner_user, owner = two_users[0]["user"], two_users[0]["headers"]

    res = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=3), headers=owner)

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["name"] == "Testset Grundlagen"
    assert body["description"] == "Erstes Test-Set"
    assert body["item_count"] == 3
    assert [i["position"] for i in body["items"]] == [1, 2, 3]
    assert [i["context"] for i in body["items"]] == ["Kontext 1.", None, "Kontext 3."]
    stored = db_session.get(EvaluationTestSet, body["id"])
    assert stored.user_id == owner_user.id


def test_import_accepts_items_without_context_and_without_description(client, two_users):
    owner = two_users[0]["headers"]
    payload = {
        "name": "Minimal",
        "language": "en",
        "items": [{"question": "What is AI?", "expected_answer": "Artificial intelligence."}],
    }

    res = client.post(f"{BASE}/test-sets/import", json=payload, headers=owner)

    assert res.status_code == 201, res.text
    assert res.json()["description"] is None
    assert res.json()["items"][0]["context"] is None


@pytest.mark.parametrize("payload", [
    _import_payload(items=[]),
    _import_payload(count=101),
    _import_payload(name="   "),
    _import_payload(language="fr"),
    _import_payload(items=[{"question": "Frage?", "expected_answer": "  "}]),
    _import_payload(items=[{"question": "", "expected_answer": "Antwort."}]),
    _import_payload(items=[{"question": "Frage?"}]),
    _import_payload(items=[{"question": "Frage?", "expected_answer": "A.", "context": "x" * 5001}]),
], ids=["no-items", "101-items", "blank-name", "bad-language", "blank-answer",
        "blank-question", "missing-answer", "context-too-long"])
def test_import_rejects_invalid_files_and_saves_nothing(client, db_session, two_users, payload):
    owner_user, owner = two_users[0]["user"], two_users[0]["headers"]

    res = client.post(f"{BASE}/test-sets/import", json=payload, headers=owner)

    assert res.status_code == 422
    assert _count(db_session, EvaluationTestSet, EvaluationTestSet.user_id == owner_user.id) == 0


def test_import_route_is_not_mistaken_for_an_id(client, two_users):
    owner = two_users[0]["headers"]
    # GET auf /test-sets/import ist keine gültige ID -> 422 (UUID-Prüfung), nicht 500.
    assert client.get(f"{BASE}/test-sets/import", headers=owner).status_code == 422


def test_import_accepts_the_example_file_format(client, two_users):
    """Das Format, das SCRUM-74 als JSON-Datei ablegt (Zusatzfelder werden ignoriert)."""
    owner = two_users[0]["headers"]
    payload = {
        "name": "Grundlagen KI und Datenbanken",
        "language": "de",
        "description": "Beispiel",
        "items": [
            {
                "question": "Was beschreibt die Normalisierung?",
                "expected_answer": "Das Aufteilen von Tabellen, um Redundanz zu vermeiden.",
                "context": "Normalisierung reduziert Redundanz in relationalen Datenbanken.",
            },
            {
                "question": "What is overfitting?",
                "expected_answer": "The model learns the training data too closely.",
                "context": "",
            },
        ],
    }

    res = client.post(f"{BASE}/test-sets/import", json=payload, headers=owner)

    assert res.status_code == 201, res.text
    assert res.json()["items"][1]["context"] is None


# ---------------------------------------------------------------------------
# Löschen mit Folgedaten
# ---------------------------------------------------------------------------

def test_delete_test_set_removes_items_runs_and_results(client, db_session, two_users, job_factory):
    owner_user, owner = two_users[0]["user"], two_users[0]["headers"]
    keep = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=2), headers=owner).json()
    doomed = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=3), headers=owner).json()

    # Testläufe und Ergebnisse, wie sie SCRUM-73 später anlegt.
    job = job_factory(owner_user, job_type="evaluation")
    for test_set in (keep, doomed):
        run = EvaluationRun(test_set_id=test_set["id"], provider="ollama", model="qwen3:8b",
                            status="completed", job_id=job.id)
        db_session.add(run)
        db_session.flush()
        for item in test_set["items"]:
            db_session.add(EvaluationResult(run_id=run.id, item_id=item["id"], answer="A",
                                            score=0.9, matched=True, duration_ms=120))
    db_session.commit()

    res = client.delete(f"{BASE}/test-sets/{doomed['id']}", headers=owner)

    assert res.status_code == 200, res.text
    assert res.json() == {"success": True, "test_set_id": doomed["id"],
                          "removed_items": 3, "removed_runs": 1}
    assert _count(db_session, EvaluationTestSet, EvaluationTestSet.id == doomed["id"]) == 0
    assert _count(db_session, EvaluationItem, EvaluationItem.test_set_id == doomed["id"]) == 0
    assert _count(db_session, EvaluationRun, EvaluationRun.test_set_id == doomed["id"]) == 0
    # Das andere Test-Set und der Job bleiben unberührt.
    assert _count(db_session, EvaluationItem, EvaluationItem.test_set_id == keep["id"]) == 2
    assert _count(db_session, EvaluationRun, EvaluationRun.test_set_id == keep["id"]) == 1
    assert _count(db_session, EvaluationResult) == 2
    assert _count(db_session, Job, Job.id == job.id) == 1
    assert client.get(f"{BASE}/test-sets/{doomed['id']}", headers=owner).status_code == 404


def test_delete_item_removes_its_results(client, db_session, two_users):
    owner = two_users[0]["headers"]
    test_set = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=2), headers=owner).json()
    run = EvaluationRun(test_set_id=test_set["id"], provider="openai", model="gpt-4o-mini")
    db_session.add(run)
    db_session.flush()
    for item in test_set["items"]:
        db_session.add(EvaluationResult(run_id=run.id, item_id=item["id"], answer="A"))
    db_session.commit()

    client.delete(f"{BASE}/items/{test_set['items'][0]['id']}", headers=owner)

    assert _count(db_session, EvaluationResult, EvaluationResult.run_id == run.id) == 1
    assert _count(db_session, EvaluationRun, EvaluationRun.id == run.id) == 1


def test_deleting_job_keeps_run_without_job(client, db_session, two_users, job_factory):
    owner_user, owner = two_users[0]["user"], two_users[0]["headers"]
    test_set = _create(client, owner).json()
    job = job_factory(owner_user, job_type="evaluation")
    run = EvaluationRun(test_set_id=test_set["id"], provider="ollama", model="qwen3:8b", job_id=job.id)
    db_session.add(run)
    db_session.commit()

    db_session.delete(db_session.get(Job, job.id))
    db_session.commit()

    db_session.expire_all()
    assert db_session.get(EvaluationRun, run.id).job_id is None


# ---------------------------------------------------------------------------
# Fremde Daten und ungültige Eingaben
# ---------------------------------------------------------------------------

def test_foreign_and_unknown_ids_return_404(client, db_session, two_users):
    owner, other = two_users[0]["headers"], two_users[1]["headers"]
    test_set = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=1), headers=owner).json()
    item_id = test_set["items"][0]["id"]
    item_body = {"question": "Gekapert?", "expected_answer": "Ja."}

    for test_set_id in (test_set["id"], str(uuid4())):
        assert client.get(f"{BASE}/test-sets/{test_set_id}", headers=other).status_code == 404
        assert client.put(f"{BASE}/test-sets/{test_set_id}", json={"name": "X"},
                          headers=other).status_code == 404
        assert client.delete(f"{BASE}/test-sets/{test_set_id}", headers=other).status_code == 404
        res = _add_item(client, other, test_set_id)
        assert res.status_code == 404
        assert res.json()["detail"] == "Test set not found"

    for some_item_id in (item_id, str(uuid4())):
        res = client.put(f"{BASE}/items/{some_item_id}", json=item_body, headers=other)
        assert res.status_code == 404
        assert res.json()["detail"] == "Evaluation item not found"
        assert client.delete(f"{BASE}/items/{some_item_id}", headers=other).status_code == 404

    # Der andere Nutzer sieht das Test-Set nicht in seiner Liste.
    assert client.get(f"{BASE}/test-sets", headers=other).json() == []

    # Beim Eigentümer ist alles unverändert.
    detail = client.get(f"{BASE}/test-sets/{test_set['id']}", headers=owner).json()
    assert detail["name"] == "Testset Grundlagen"
    assert detail["item_count"] == 1
    assert detail["items"][0]["question"] == "Frage 1?"


@pytest.mark.parametrize("body", [
    {"name": ""},
    {"name": "   "},
    {"name": "x" * 256},
    {"name": "Gut", "language": "fr"},
    {},
], ids=["empty", "blank", "too-long", "bad-language", "missing"])
def test_create_and_update_reject_invalid_test_sets(client, two_users, body):
    owner = two_users[0]["headers"]
    existing = _create(client, owner).json()

    assert client.post(f"{BASE}/test-sets", json=body, headers=owner).status_code == 422
    assert client.put(f"{BASE}/test-sets/{existing['id']}", json=body, headers=owner).status_code == 422
    assert client.get(f"{BASE}/test-sets/{existing['id']}", headers=owner).json()["name"] == "Grundlagen KI"


@pytest.mark.parametrize("body", [
    {"question": "", "expected_answer": "A."},
    {"question": "   ", "expected_answer": "A."},
    {"question": "Frage?", "expected_answer": ""},
    {"question": "Frage?"},
    {"expected_answer": "A."},
    {"question": "Frage?", "expected_answer": "A.", "context": "x" * 5001},
], ids=["empty-question", "blank-question", "empty-answer", "missing-answer",
        "missing-question", "context-too-long"])
def test_add_and_update_reject_invalid_items(client, db_session, two_users, body):
    owner = two_users[0]["headers"]
    test_set = client.post(f"{BASE}/test-sets/import", json=_import_payload(count=1), headers=owner).json()
    item_id = test_set["items"][0]["id"]

    assert client.post(f"{BASE}/test-sets/{test_set['id']}/items", json=body,
                       headers=owner).status_code == 422
    assert client.put(f"{BASE}/items/{item_id}", json=body, headers=owner).status_code == 422
    assert _count(db_session, EvaluationItem, EvaluationItem.test_set_id == test_set["id"]) == 1


def test_context_of_exactly_5000_characters_is_allowed(client, two_users):
    owner = two_users[0]["headers"]
    test_set = _create(client, owner).json()

    res = _add_item(client, owner, test_set["id"], context="x" * 5000)

    assert res.status_code == 201
    assert len(res.json()["context"]) == 5000


def test_invalid_uuid_in_path_returns_422(client, two_users):
    owner = two_users[0]["headers"]
    assert client.get(f"{BASE}/test-sets/keine-uuid", headers=owner).status_code == 422
    assert client.delete(f"{BASE}/items/keine-uuid", headers=owner).status_code == 422


def test_requires_login(client):
    # Ohne Token lehnt die App ab (HTTPBearer antwortet in dieser App mit 403).
    for method, path in [
        ("get", f"{BASE}/test-sets"),
        ("post", f"{BASE}/test-sets"),
        ("post", f"{BASE}/test-sets/import"),
        ("get", f"{BASE}/test-sets/{uuid4()}"),
        ("delete", f"{BASE}/items/{uuid4()}"),
    ]:
        assert getattr(client, method)(path).status_code in (401, 403)


# ---------------------------------------------------------------------------
# Datenbank-Regeln (Absicherung zusätzlich zur API-Prüfung)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("field,value", [
    ("question", "   "),
    ("expected_answer", ""),
    ("context", "x" * 5001),
    ("position", 0),
])
def test_database_rejects_invalid_items(db_session, user_factory, field, value):
    user = user_factory()
    test_set = EvaluationTestSet(user_id=user.id, name="DB-Regeln")
    db_session.add(test_set)
    db_session.flush()
    values = {"test_set_id": test_set.id, "position": 1, "question": "F?", "expected_answer": "A."}
    values[field] = value
    db_session.add(EvaluationItem(**values))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


@pytest.mark.parametrize("model,values", [
    ("run", {"status": "unknown"}),
    ("result", {"score": 1.5}),
    ("result", {"score": -0.1}),
    ("result", {"duration_ms": -1}),
    ("set", {"language": "fr"}),
])
def test_database_rejects_invalid_runs_results_and_sets(db_session, user_factory, model, values):
    user = user_factory()
    test_set = EvaluationTestSet(user_id=user.id, name="DB-Regeln")
    db_session.add(test_set)
    db_session.flush()
    if model == "set":
        db_session.add(EvaluationTestSet(user_id=user.id, name="X", **values))
    else:
        item = EvaluationItem(test_set_id=test_set.id, position=1, question="F?", expected_answer="A.")
        run = EvaluationRun(test_set_id=test_set.id, provider="ollama", model="m",
                            **(values if model == "run" else {}))
        db_session.add_all([item, run])
        if model == "result":
            db_session.flush()
            db_session.add(EvaluationResult(run_id=run.id, item_id=item.id, **values))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_database_rejects_duplicate_result_per_run_and_item(db_session, user_factory):
    user = user_factory()
    test_set = EvaluationTestSet(user_id=user.id, name="Doppelt")
    db_session.add(test_set)
    db_session.flush()
    item = EvaluationItem(test_set_id=test_set.id, position=1, question="F?", expected_answer="A.")
    run = EvaluationRun(test_set_id=test_set.id, provider="ollama", model="m")
    db_session.add_all([item, run])
    db_session.flush()
    db_session.add(EvaluationResult(run_id=run.id, item_id=item.id))
    db_session.flush()
    db_session.add(EvaluationResult(run_id=run.id, item_id=item.id))

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_run_and_result_defaults(db_session, user_factory):
    user = user_factory()
    test_set = EvaluationTestSet(user_id=user.id, name="Defaults")
    db_session.add(test_set)
    db_session.flush()
    item = EvaluationItem(test_set_id=test_set.id, position=1, question="F?", expected_answer="A.")
    run = EvaluationRun(test_set_id=test_set.id, provider="ollama", model="m")
    db_session.add_all([item, run])
    db_session.flush()
    result = EvaluationResult(run_id=run.id, item_id=item.id)
    db_session.add(result)
    db_session.flush()
    db_session.refresh(run)
    db_session.refresh(result)
    db_session.refresh(test_set)

    assert test_set.language == "de"
    assert run.status == "pending"
    assert run.finished_at is None
    assert run.created_at is not None
    assert result.score is None
    assert result.matched is False
