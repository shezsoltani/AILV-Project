from unittest.mock import Mock, patch
from uuid import uuid4

from app.api.routes_slides_archive import get_slides_archive_deck, update_slides_archive_deck
from app.models.slides_archive_models import DeckUpdateRequest
from app.models.slides_finalize_models import FinalizeSlidesRequest
from app.models.sql_models import GeneratedSlide, Slide, SlideDeck, User
from app.persistence import slides_repo
from app.services.archive import slides_archive_service
from app.services.finalization import slides_finalize_service


def test_finalize_copies_draft_body_text_to_saved_slide():
    user_id, request_id = uuid4(), uuid4()
    db = Mock()
    db.query.return_value.filter.return_value.first.return_value = Mock(user_id=user_id)
    drafts = [
        GeneratedSlide(position=1, slide_type="content", title="Text", body_text="Aus der Vorschau"),
        GeneratedSlide(position=2, slide_type="closing", title="Ende"),
    ]
    deck_id = uuid4()
    db.flush.side_effect = lambda: setattr(db.add.call_args.args[0], "id", deck_id)

    with (
        patch.object(slides_finalize_service, "get_generated_slides_by_request", return_value=drafts),
        patch.object(slides_finalize_service, "delete_generated_slides_by_request") as delete_drafts,
    ):
        result = slides_finalize_service.finalize_slides(
            db=db, req=FinalizeSlidesRequest(request_id=request_id, name="Testdeck"), user_id=user_id,
        )

    saved = [call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], Slide)]
    assert result.deck_id == deck_id
    assert result.saved_slides_count == 2
    assert [slide.body_text for slide in saved] == ["Aus der Vorschau", None]
    delete_drafts.assert_called_once_with(db, request_id)


def test_archive_get_returns_saved_text_and_null():
    user = User(id=uuid4())
    deck = SlideDeck(
        id=uuid4(), name="Testdeck",
        slides=[
            Slide(id=uuid4(), position=1, body_text="Gespeicherter Freitext"),
            Slide(id=uuid4(), position=2),
        ],
    )
    with patch.object(slides_archive_service, "get_slide_deck_by_id", return_value=deck):
        result = get_slides_archive_deck(deck.id, Mock(), user)

    assert [slide["body_text"] for slide in result.model_dump()["slides"]] == [
        "Gespeicherter Freitext", None,
    ]


def test_archive_put_stores_and_returns_edited_body_text():
    user = User(id=uuid4())
    deck = SlideDeck(
        id=uuid4(), name="Testdeck",
        slides=[Slide(id=uuid4(), position=1, body_text="Alter Text")],
    )
    request = DeckUpdateRequest.model_validate({
        "slides": [{"position": 1, "body_text": "Bearbeiteter Text"}, {"position": 2}],
    })
    db = Mock()

    def refresh_deck(row):
        row.slides = [call.args[0] for call in db.add.call_args_list]
        for slide in row.slides:
            slide.id = uuid4()

    db.refresh.side_effect = refresh_deck
    with patch.object(slides_repo, "get_slide_deck_by_id", return_value=deck):
        result = update_slides_archive_deck(deck.id, request, db, user)

    assert [slide.body_text for slide in deck.slides] == ["Bearbeiteter Text", None]
    assert [slide.body_text for slide in result.slides] == ["Bearbeiteter Text", None]
    db.commit.assert_called_once()

