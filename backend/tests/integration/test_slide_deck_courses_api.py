"""SCRUM-85: Foliendecks optional Lehrveranstaltungen (LV) zuordnen.

Gleiche Regeln wie bei den Fragen (SCRUM-43, SCRUM-11, SCRUM-49):
- POST /api/slides/finalize nimmt optional course_ids an (leer = keine LV).
  Unbekannte, gelöschte oder fremde LVs ergeben 404; dann wird nichts gespeichert.
- GET /api/slides/archive und /api/slides/archive/{id} liefern course_ids.
  Filter: course_id (mehrfach) oder unassigned=true, nicht beides (422).
- PUT/PATCH /api/slides/archive/{id}/courses ersetzt die Zuordnung.
- Löschen einer LV entfernt nur die Zuordnung, Löschen eines Decks nur seine Zuordnungen.

Echte Route, echte Services und PostgreSQL; keine KI-Aufrufe.
"""
from uuid import uuid4

from sqlalchemy import select

from app.models.sql_models import (
    Course,
    GeneratedSlide,
    GenerationRequest,
    PromptEntry,
    Slide,
    SlideDeck,
    SlideDeckCourse,
)
from app.persistence.slides_repo import create_slide_deck


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------

def _course(db_session, user, name):
    course = Course(user_id=user.id, name=name)
    db_session.add(course)
    db_session.flush()
    return course


def _slide_drafts(db_session, user, count=3):
    """Ein Folien-Auftrag mit `count` generierten, noch nicht gespeicherten Folien."""
    request = GenerationRequest(
        user_id=user.id, topic="Neuronale Netze", language="de", count=1,
        types=["SCQ"], request_type="slides", slide_count=count,
    )
    db_session.add(request)
    db_session.flush()
    prompt = PromptEntry(request_id=request.id, stage="SLIDES_IMPROVE", prompt_text="Testprompt")
    db_session.add(prompt)
    db_session.flush()
    for position in range(1, count + 1):
        db_session.add(GeneratedSlide(
            request_id=request.id, prompt_id=prompt.id, stage="SLIDES_IMPROVE",
            position=position, slide_type="content", title=f"Folie {position}",
            bullets=["Punkt"], examples=[],
        ))
    db_session.flush()
    return request


def _deck(db_session, user, name="Deck", course_ids=None):
    return create_slide_deck(
        db_session, user_id=user.id, name=name,
        slides_data=[{"position": 1, "title": "Titel", "bullets": ["a"]}],
        course_ids=course_ids,
    )


def _assignments(db_session, deck_id):
    db_session.expire_all()
    return set(db_session.scalars(
        select(SlideDeckCourse.course_id).where(SlideDeckCourse.deck_id == deck_id)
    ).all())


def _list(client, headers, **params):
    return client.get("/api/slides/archive", params=params, headers=headers)


# ---------------------------------------------------------------------------
# Speichern (POST /api/slides/finalize)
# ---------------------------------------------------------------------------

def test_finalize_without_course_ids_works_like_before(client, db_session, two_users):
    owner = two_users[0]
    request = _slide_drafts(db_session, owner["user"])

    res = client.post("/api/slides/finalize", json={
        "request_id": str(request.id), "name": "Ohne LV",
    }, headers=owner["headers"])

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saved_slides_count"] == 3
    assert body["course_ids"] == []
    assert _assignments(db_session, body["deck_id"]) == set()
    detail = client.get(f"/api/slides/archive/{body['deck_id']}", headers=owner["headers"]).json()
    assert detail["course_ids"] == []
    assert [s["title"] for s in detail["slides"]] == ["Folie 1", "Folie 2", "Folie 3"]


def test_finalize_with_courses_stores_assignments_without_duplicates(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    dbs = _course(db_session, owner["user"], "Datenbanken")
    request = _slide_drafts(db_session, owner["user"])

    res = client.post("/api/slides/finalize", json={
        "request_id": str(request.id), "name": "Mit LV",
        "course_ids": [str(algo.id), str(dbs.id), str(algo.id)],
    }, headers=owner["headers"])

    assert res.status_code == 200, res.text
    deck_id = res.json()["deck_id"]
    assert res.json()["course_ids"] == [str(algo.id), str(dbs.id)]
    assert _assignments(db_session, deck_id) == {algo.id, dbs.id}
    detail = client.get(f"/api/slides/archive/{deck_id}", headers=owner["headers"]).json()
    assert set(detail["course_ids"]) == {str(algo.id), str(dbs.id)}


def test_finalize_with_foreign_or_unknown_course_saves_nothing(client, db_session, two_users):
    owner, other = two_users
    foreign = _course(db_session, other["user"], "Fremde LV")
    request = _slide_drafts(db_session, owner["user"])

    for course_id in (str(foreign.id), str(uuid4())):
        res = client.post("/api/slides/finalize", json={
            "request_id": str(request.id), "name": "Darf nicht entstehen",
            "course_ids": [course_id],
        }, headers=owner["headers"])
        assert res.status_code == 404
        assert res.json()["detail"] == "Course not found"

    db_session.expire_all()
    assert db_session.scalars(select(SlideDeck).where(SlideDeck.user_id == owner["user"].id)).all() == []
    # Die Entwürfe bleiben erhalten, das Speichern kann wiederholt werden.
    drafts = db_session.scalars(select(GeneratedSlide).where(GeneratedSlide.request_id == request.id)).all()
    assert len(drafts) == 3


def test_finalize_rejects_invalid_course_id_format(client, db_session, two_users):
    owner = two_users[0]
    request = _slide_drafts(db_session, owner["user"])

    res = client.post("/api/slides/finalize", json={
        "request_id": str(request.id), "name": "Falsch", "course_ids": ["keine-uuid"],
    }, headers=owner["headers"])

    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Archiv: Liste, Filter und Detail
# ---------------------------------------------------------------------------

def test_archive_list_shows_course_ids_per_deck(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    with_course = _deck(db_session, owner["user"], "Mit LV", [algo.id])
    without = _deck(db_session, owner["user"], "Ohne LV")

    res = _list(client, owner["headers"])

    assert res.status_code == 200
    by_id = {d["id"]: d for d in res.json()["decks"]}
    assert by_id[str(with_course.id)]["course_ids"] == [str(algo.id)]
    assert by_id[str(without.id)]["course_ids"] == []
    assert by_id[str(with_course.id)]["slide_count"] == 1


def test_archive_filter_by_one_or_more_courses(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    dbs = _course(db_session, owner["user"], "Datenbanken")
    net = _course(db_session, owner["user"], "Netzwerke")
    deck_algo = _deck(db_session, owner["user"], "A", [algo.id])
    deck_both = _deck(db_session, owner["user"], "AB", [algo.id, dbs.id])
    deck_dbs = _deck(db_session, owner["user"], "B", [dbs.id])
    _deck(db_session, owner["user"], "ohne")

    only_algo = {d["id"] for d in _list(client, owner["headers"], course_id=str(algo.id)).json()["decks"]}
    assert only_algo == {str(deck_algo.id), str(deck_both.id)}

    res = client.get(
        f"/api/slides/archive?course_id={algo.id}&course_id={dbs.id}", headers=owner["headers"]
    )
    assert {d["id"] for d in res.json()["decks"]} == {str(deck_algo.id), str(deck_both.id), str(deck_dbs.id)}

    assert _list(client, owner["headers"], course_id=str(net.id)).json()["decks"] == []


def test_archive_filter_unassigned(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    _deck(db_session, owner["user"], "Mit LV", [algo.id])
    without = _deck(db_session, owner["user"], "Ohne LV")

    res = _list(client, owner["headers"], unassigned="true")

    assert [d["id"] for d in res.json()["decks"]] == [str(without.id)]


def test_archive_filter_course_and_unassigned_together_is_rejected(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")

    res = _list(client, owner["headers"], course_id=str(algo.id), unassigned="true")

    assert res.status_code == 422


def test_archive_filter_with_foreign_or_unknown_course_is_404(client, db_session, two_users):
    owner, other = two_users
    foreign = _course(db_session, other["user"], "Fremde LV")
    _deck(db_session, other["user"], "Fremdes Deck", [foreign.id])

    assert _list(client, owner["headers"], course_id=str(foreign.id)).status_code == 404
    assert _list(client, owner["headers"], course_id=str(uuid4())).status_code == 404


def test_other_users_decks_are_never_listed(client, db_session, two_users):
    owner, other = two_users
    _deck(db_session, other["user"], "Fremdes Deck")

    assert _list(client, owner["headers"]).json()["decks"] == []
    assert _list(client, owner["headers"], unassigned="true").json()["decks"] == []


# ---------------------------------------------------------------------------
# Zuordnung ändern (PUT/PATCH /api/slides/archive/{id}/courses)
# ---------------------------------------------------------------------------

def test_change_assignment_replaces_and_clears(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    dbs = _course(db_session, owner["user"], "Datenbanken")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id])
    url = f"/api/slides/archive/{deck.id}/courses"

    res = client.put(url, json={"course_ids": [str(dbs.id), str(dbs.id)]}, headers=owner["headers"])
    assert res.status_code == 200, res.text
    assert res.json() == {"deck_id": str(deck.id), "course_ids": [str(dbs.id)]}
    assert _assignments(db_session, deck.id) == {dbs.id}

    res = client.patch(url, json={"course_ids": [str(algo.id), str(dbs.id)]}, headers=owner["headers"])
    assert res.status_code == 200
    assert _assignments(db_session, deck.id) == {algo.id, dbs.id}

    res = client.put(url, json={"course_ids": []}, headers=owner["headers"])
    assert res.status_code == 200
    assert res.json()["course_ids"] == []
    assert _assignments(db_session, deck.id) == set()


def test_change_assignment_with_foreign_course_keeps_old_assignment(client, db_session, two_users):
    owner, other = two_users
    algo = _course(db_session, owner["user"], "Algorithmen")
    foreign = _course(db_session, other["user"], "Fremde LV")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id])

    res = client.put(
        f"/api/slides/archive/{deck.id}/courses",
        json={"course_ids": [str(algo.id), str(foreign.id)]}, headers=owner["headers"],
    )

    assert res.status_code == 404
    assert res.json()["detail"] == "Course not found"
    assert _assignments(db_session, deck.id) == {algo.id}


def test_change_assignment_of_foreign_or_unknown_deck_is_404(client, db_session, two_users):
    owner, other = two_users
    own_course = _course(db_session, owner["user"], "Eigene LV")
    foreign_deck = _deck(db_session, other["user"], "Fremdes Deck")

    for deck_id in (foreign_deck.id, uuid4()):
        res = client.put(
            f"/api/slides/archive/{deck_id}/courses",
            json={"course_ids": [str(own_course.id)]}, headers=owner["headers"],
        )
        assert res.status_code == 404
        assert res.json()["detail"] == "Deck not found"
    assert _assignments(db_session, foreign_deck.id) == set()


def test_editing_slides_keeps_the_assignment(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id])

    res = client.put(f"/api/slides/archive/{deck.id}", json={"slides": [
        {"position": 1, "title": "Neu", "bullets": ["x"], "examples": []},
    ]}, headers=owner["headers"])

    assert res.status_code == 200, res.text
    assert res.json()["course_ids"] == [str(algo.id)]
    assert [s["title"] for s in res.json()["slides"]] == ["Neu"]


def test_assignment_requires_login(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id])

    # Ohne Token lehnt die App ab (HTTPBearer antwortet in dieser App mit 403).
    res = client.put(f"/api/slides/archive/{deck.id}/courses", json={"course_ids": []})
    assert res.status_code in (401, 403)
    assert _assignments(db_session, deck.id) == {algo.id}


# ---------------------------------------------------------------------------
# Löschen von LV und Deck, Anzahl pro LV
# ---------------------------------------------------------------------------

def test_deleting_a_course_keeps_the_deck(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    dbs = _course(db_session, owner["user"], "Datenbanken")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id, dbs.id])
    other_deck = _deck(db_session, owner["user"], "Deck 2", [algo.id])

    res = client.delete(f"/api/courses/{algo.id}", headers=owner["headers"])

    assert res.status_code == 200, res.text
    assert res.json()["removed_deck_assignments"] == 2
    assert res.json()["removed_assignments"] == 0  # keine Fragen-Zuordnungen
    assert _assignments(db_session, deck.id) == {dbs.id}
    assert _assignments(db_session, other_deck.id) == set()
    detail = client.get(f"/api/slides/archive/{deck.id}", headers=owner["headers"])
    assert detail.status_code == 200
    assert detail.json()["course_ids"] == [str(dbs.id)]


def test_deleting_a_deck_removes_only_its_assignments(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    deck = _deck(db_session, owner["user"], "Deck", [algo.id])

    res = client.delete(f"/api/slides/archive/{deck.id}", headers=owner["headers"])

    assert res.status_code == 200
    assert _assignments(db_session, deck.id) == set()
    assert db_session.scalars(select(Slide).where(Slide.deck_id == deck.id)).all() == []
    assert db_session.get(Course, algo.id) is not None


def test_course_list_counts_assigned_decks(client, db_session, two_users):
    owner = two_users[0]
    algo = _course(db_session, owner["user"], "Algorithmen")
    dbs = _course(db_session, owner["user"], "Datenbanken")
    _deck(db_session, owner["user"], "A", [algo.id])
    _deck(db_session, owner["user"], "AB", [algo.id, dbs.id])

    courses = {c["name"]: c for c in client.get("/api/courses", headers=owner["headers"]).json()}

    assert courses["Algorithmen"]["deck_count"] == 2
    assert courses["Datenbanken"]["deck_count"] == 1
    assert courses["Algorithmen"]["question_count"] == 0
    single = client.get(f"/api/courses/{algo.id}", headers=owner["headers"]).json()
    assert single["deck_count"] == 2
