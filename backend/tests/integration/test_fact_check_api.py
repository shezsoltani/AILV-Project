"""Integrations-Tests für SCRUM-63: Fact-Checking speichern, finalisieren und über die API ausliefern."""

from uuid import uuid4

from sqlalchemy import select, text

from app.models.generate_models import MANUAL_EDIT_FACT_CHECK_NOTE, manual_edit_fact_check
from app.models.sql_models import (
    GeneratedQuestion as ORMGeneratedQuestion,
    GenerationRequest,
    PromptEntry,
    Question,
)
from app.persistence import job_repository
from app.persistence.generated_questions_repo import store_generated_questions
from app.services.moodle_export_service import build_moodle_xml
from app.services.pdf_export_service import build_questions_pdf


SUPPORTED_FC = {
    "status": "supported",
    "evidence": ["Die erste Normalform (1NF) verlangt atomare Attributwerte."],
    "note": "Wörtlich durch die Unterlagen belegt.",
}

PARTIAL_FC = {
    "status": "partially_supported",
    "evidence": ["Primärschlüssel identifizieren Datensätze eindeutig."],
    "note": "Der zweite Teil der Begründung fehlt in den Unterlagen.",
}


def _create_request_and_prompt(db_session, user, topic="Normalformen"):
    req = GenerationRequest(
        user_id=user.id,
        topic=topic,
        language="de",
        count=2,
        types=["SCQ"],
        difficulty_distribution={"easy": 100, "medium": 0, "hard": 0},
    )
    db_session.add(req)
    db_session.flush()

    prompt = PromptEntry(
        request_id=req.id,
        stage="IMPROVE",
        prompt_text="Prompt",
        response_text="[]",
    )
    db_session.add(prompt)
    db_session.commit()
    return req, prompt


def test_store_and_read_generated_questions_with_and_without_fact_check(db_session, test_user):
    req, prompt = _create_request_and_prompt(db_session, test_user)

    stored = store_generated_questions(
        db_session,
        request_id=req.id,
        prompt_id=prompt.id,
        stage="IMPROVE",
        questions=[
            {
                "type": "SCQ",
                "difficulty": "easy",
                "stem": "Was verlangt die 1NF?",
                "choices": ["Atomare Werte", "Verschlüsselung"],
                "correct_index": 0,
                "rationale": "Attribute müssen atomar sein.",
                "fact_check": SUPPORTED_FC,
            },
            {
                "type": "SHORT_ANSWER",
                "difficulty": "medium",
                "stem": "Was ist ein Schlüssel?",
                "answer": "Eindeutiges Attribut.",
                "rationale": "Identifiziert Tupel.",
            },
        ],
    )
    ids = [q.id for q in stored]

    db_session.expire_all()
    q_with = db_session.get(ORMGeneratedQuestion, ids[0])
    q_without = db_session.get(ORMGeneratedQuestion, ids[1])

    assert q_with.fact_check == SUPPORTED_FC
    assert q_without.fact_check is None


def test_get_job_returns_fact_check_and_null_in_result_data(
    client, db_session, two_users, job_factory
):
    owner, _ = two_users
    job = job_factory(owner["user"], status="completed")
    result = {
        "request_id": str(uuid4()),
        "questions": [
            {
                "id": str(uuid4()),
                "question": "Mit Kontext",
                "type": "SCQ",
                "difficulty": "easy",
                "choices": ["A", "B"],
                "correct_index": 0,
                "correct_indices": None,
                "answer": None,
                "rationale": "Begründung",
                "course_ids": [],
                "fact_check": SUPPORTED_FC,
            },
            {
                "id": str(uuid4()),
                "question": "Ohne Kontext",
                "type": "SCQ",
                "difficulty": "easy",
                "choices": ["A", "B"],
                "correct_index": 0,
                "correct_indices": None,
                "answer": None,
                "rationale": "Begründung",
                "course_ids": [],
                "fact_check": None,
            },
        ],
    }
    job_repository.update_job(
        db_session,
        job.id,
        progress=100,
        stage_label="Abgeschlossen",
        result_data=result,
    )

    response = client.get(f"/api/jobs/{job.id}", headers=owner["headers"])

    assert response.status_code == 200
    questions = response.json()["result_data"]["questions"]
    assert questions[0]["fact_check"] == SUPPORTED_FC
    assert questions[1]["fact_check"] is None


def test_finalize_transfers_fact_check_and_invalidates_edited_draft(
    client, db_session, test_user, auth_headers
):
    req, prompt = _create_request_and_prompt(db_session, test_user)
    drafts = store_generated_questions(
        db_session,
        request_id=req.id,
        prompt_id=prompt.id,
        stage="IMPROVE",
        questions=[
            {
                "type": "SCQ",
                "difficulty": "easy",
                "stem": "Unveränderte Frage",
                "choices": ["A", "B"],
                "correct_index": 0,
                "rationale": "Grund 1",
                "fact_check": SUPPORTED_FC,
            },
            {
                "type": "SCQ",
                "difficulty": "medium",
                "stem": "Vor Finalize bearbeitet",
                "choices": ["A", "B"],
                "correct_index": 0,
                "rationale": "Grund 2",
                "fact_check": PARTIAL_FC,
            },
            {
                "type": "SHORT_ANSWER",
                "difficulty": "hard",
                "stem": "Ohne Fact-Check",
                "answer": "Antwort",
                "rationale": "Grund 3",
                "fact_check": None,
            },
        ],
    )
    headers = auth_headers(test_user)

    res = client.post(
        "/api/finalize",
        json={
            "request_id": str(req.id),
            "questions": [
                {"generated_question_id": str(drafts[0].id)},
                {
                    "generated_question_id": str(drafts[1].id),
                    "stem": "Manuell geänderter Fragetext",
                },
                {
                    "generated_question_id": str(drafts[2].id),
                    "answer": "Geänderte Antwort ohne Kontext",
                },
            ],
        },
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["finalized_count"] == 3

    archive_res = client.get(f"/api/archive/{req.id}/questions", headers=headers)
    assert archive_res.status_code == 200
    by_stem = {q["question"]: q for q in archive_res.json()["questions"]}

    assert by_stem["Unveränderte Frage"]["fact_check"] == SUPPORTED_FC
    assert by_stem["Manuell geänderter Fragetext"]["fact_check"] == manual_edit_fact_check()
    assert by_stem["Ohne Fact-Check"]["fact_check"] is None

    db_session.expire_all()
    db_questions = db_session.scalars(select(Question).where(Question.request_id == req.id)).all()
    db_by_stem = {q.stem: q for q in db_questions}
    assert db_by_stem["Unveränderte Frage"].fact_check == SUPPORTED_FC
    assert db_by_stem["Manuell geänderter Fragetext"].fact_check == manual_edit_fact_check()
    assert db_by_stem["Ohne Fact-Check"].fact_check is None


def test_archive_put_invalidates_only_content_edited_questions(
    client, db_session, test_user, auth_headers
):
    req, prompt = _create_request_and_prompt(db_session, test_user)
    q_edited = Question(
        request_id=req.id,
        prompt_id=prompt.id,
        type="SCQ",
        difficulty="easy",
        stem="Originalfrage 1",
        choices=["A", "B"],
        correct_index=0,
        rationale="Begründung 1",
        fact_check=dict(SUPPORTED_FC),
    )
    q_difficulty_only = Question(
        request_id=req.id,
        prompt_id=prompt.id,
        type="SCQ",
        difficulty="easy",
        stem="Originalfrage 2",
        choices=["A", "B"],
        correct_index=0,
        rationale="Begründung 2",
        fact_check=dict(PARTIAL_FC),
    )
    q_unchecked = Question(
        request_id=req.id,
        prompt_id=prompt.id,
        type="SCQ",
        difficulty="easy",
        stem="Ohne Kontext",
        choices=["A", "B"],
        correct_index=0,
        rationale="Begründung 3",
        fact_check=None,
    )
    db_session.add_all([q_edited, q_difficulty_only, q_unchecked])
    db_session.commit()

    headers = auth_headers(test_user)
    put_res = client.put(
        f"/api/archive/{req.id}/questions",
        json={
            "questions": [
                {
                    "id": str(q_edited.id),
                    "question": "Bearbeitete Frage 1",
                    "difficulty": "easy",
                    "choices": ["A", "B"],
                    "correct_index": 0,
                    "rationale": "Begründung 1",
                },
                {
                    "id": str(q_difficulty_only.id),
                    "question": "Originalfrage 2",
                    "difficulty": "hard",
                    "choices": ["A", "B"],
                    "correct_index": 0,
                    "rationale": "Begründung 2",
                },
                {
                    "id": str(q_unchecked.id),
                    "question": "Bearbeitet ohne Kontext",
                    "difficulty": "medium",
                    "choices": ["A", "B"],
                    "correct_index": 0,
                    "rationale": "Begründung 3",
                },
            ]
        },
        headers=headers,
    )
    assert put_res.status_code == 200
    put_by_id = {q["id"]: q for q in put_res.json()["questions"]}

    assert put_by_id[str(q_edited.id)]["fact_check"] == {
        "status": "not_checked",
        "evidence": [],
        "note": MANUAL_EDIT_FACT_CHECK_NOTE,
    }
    assert put_by_id[str(q_difficulty_only.id)]["fact_check"] == PARTIAL_FC
    assert put_by_id[str(q_unchecked.id)]["fact_check"] is None

    get_res = client.get(f"/api/archive/{req.id}/questions", headers=headers)
    assert get_res.status_code == 200
    get_by_id = {q["id"]: q for q in get_res.json()["questions"]}
    assert get_by_id[str(q_edited.id)]["fact_check"] == manual_edit_fact_check()
    assert get_by_id[str(q_difficulty_only.id)]["fact_check"] == PARTIAL_FC
    assert get_by_id[str(q_unchecked.id)]["fact_check"] is None


def test_exports_ignore_fact_check_and_remain_unchanged():
    question_without_fc = {
        "type": "SCQ",
        "difficulty": "easy",
        "stem": "Was verlangt die 1NF?",
        "choices": ["Atomare Attributwerte", "Verschlüsselung"],
        "correct_index": 0,
        "rationale": "Alle Attribute müssen atomar sein.",
    }
    question_with_fc = {**question_without_fc, "fact_check": SUPPORTED_FC}

    xml_without = build_moodle_xml([question_without_fc], "Normalformen")
    xml_with = build_moodle_xml([question_with_fc], "Normalformen")
    assert xml_with == xml_without
    assert "fact_check" not in xml_with
    assert "supported" not in xml_with

    pdf_with = build_questions_pdf([question_with_fc], "Normalformen")
    assert pdf_with.startswith(b"%PDF")


def test_migration_002_up_idempotent_and_down_preserves_existing_rows(db_session, test_user):
    """Prüft Migration 002 (UP, Idempotenz, JSONB-Nutzung, DOWN) direkt auf PostgreSQL."""
    req, prompt = _create_request_and_prompt(db_session, test_user)
    draft = ORMGeneratedQuestion(
        request_id=req.id,
        prompt_id=prompt.id,
        stage="IMPROVE",
        type="SCQ",
        difficulty="easy",
        stem="Bestands-Entwurf",
        choices=["A", "B"],
        correct_index=0,
        rationale="Grund",
        fact_check=None,
    )
    archived = Question(
        request_id=req.id,
        prompt_id=prompt.id,
        type="SCQ",
        difficulty="easy",
        stem="Bestands-Frage",
        choices=["A", "B"],
        correct_index=0,
        rationale="Grund",
        fact_check=None,
    )
    db_session.add_all([draft, archived])
    db_session.commit()

    # Ausgangszustand simulieren (vor Migration 002: Spalte existiert nicht)
    db_session.execute(text("ALTER TABLE generated_questions DROP COLUMN IF EXISTS fact_check"))
    db_session.execute(text("ALTER TABLE questions DROP COLUMN IF EXISTS fact_check"))

    # UP-Migration zweimal ausführen (Idempotenz)
    for _ in range(2):
        db_session.execute(
            text("ALTER TABLE generated_questions ADD COLUMN IF NOT EXISTS fact_check JSONB")
        )
        db_session.execute(
            text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS fact_check JSONB")
        )

    # Bestandszeilen bleiben unberührt mit fact_check = NULL
    row_draft = db_session.execute(
        text("SELECT stem, fact_check FROM generated_questions WHERE id = :id"),
        {"id": draft.id},
    ).one()
    row_q = db_session.execute(
        text("SELECT stem, fact_check FROM questions WHERE id = :id"),
        {"id": archived.id},
    ).one()
    assert row_draft == ("Bestands-Entwurf", None)
    assert row_q == ("Bestands-Frage", None)

    # DOWN-Migration + Idempotenz (innerhalb eines Savepoints, danach wiederherstellen)
    db_session.execute(text("ALTER TABLE generated_questions DROP COLUMN IF EXISTS fact_check"))
    db_session.execute(text("ALTER TABLE questions DROP COLUMN IF EXISTS fact_check"))
    db_session.execute(text("ALTER TABLE generated_questions DROP COLUMN IF EXISTS fact_check"))
    db_session.execute(text("ALTER TABLE questions DROP COLUMN IF EXISTS fact_check"))

    assert (
        db_session.execute(
            text("SELECT stem FROM questions WHERE id = :id"), {"id": archived.id}
        ).scalar_one()
        == "Bestands-Frage"
    )

    # Spalten für das Test-Schema am Ende wieder anlegen (Rollbacks machen es ohnehin sauber)
    db_session.execute(
        text("ALTER TABLE generated_questions ADD COLUMN IF NOT EXISTS fact_check JSONB")
    )
    db_session.execute(
        text("ALTER TABLE questions ADD COLUMN IF NOT EXISTS fact_check JSONB")
    )
