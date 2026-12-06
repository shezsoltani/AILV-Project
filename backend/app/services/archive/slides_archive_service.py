from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ...models.slides_archive_models import (
    DeckCoursesAssignmentResponse,
    DeckDeleteResponse,
    DeckDetailResponse,
    DeckListItem,
    DeckListResponse,
    DeckSlideItem,
)
from ...models.sql_models import SlideDeck
from ...persistence.slides_repo import (
    delete_slide_deck,
    get_course_ids_for_decks,
    get_slide_deck_by_id,
    get_slide_decks_by_user,
    set_deck_courses,
    update_slide_deck_slides,
)
from ..course_service import ensure_courses_belong_to_user


def list_user_decks(
    db: Session,
    user_id: UUID,
    course_ids: list[UUID] | None = None,
    unassigned: bool = False,
) -> DeckListResponse:
    """Decks des Nutzers; optional nur die einer LV (course_ids) oder nur die ohne LV (unassigned)."""
    if course_ids and unassigned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Parameters 'course_id' and 'unassigned' cannot be used together.",
        )
    # Wie im Fragenarchiv: Filter nach unbekannter oder fremder LV ergibt 404.
    unique_course_ids = ensure_courses_belong_to_user(db, user_id, course_ids or [])

    decks = get_slide_decks_by_user(
        db, user_id, course_ids=unique_course_ids, unassigned=unassigned
    )
    courses_map = get_course_ids_for_decks(db, [deck.id for deck in decks])
    return DeckListResponse(
        decks=[
            DeckListItem(
                id=deck.id,
                request_id=deck.request_id,
                name=deck.name,
                created_at=deck.created_at,
                slide_count=len(deck.slides or []),
                course_ids=courses_map.get(deck.id, []),
            )
            for deck in decks
        ]
    )


def _to_detail(db: Session, deck: SlideDeck) -> DeckDetailResponse:
    return DeckDetailResponse(
        id=deck.id,
        request_id=deck.request_id,
        name=deck.name,
        created_at=deck.created_at,
        course_ids=get_course_ids_for_decks(db, [deck.id]).get(deck.id, []),
        slides=[
            DeckSlideItem(
                id=slide.id,
                position=slide.position,
                slide_type=slide.slide_type,
                title=slide.title,
                bullets=slide.bullets or [],
                examples=slide.examples or [],
                created_at=slide.created_at,
            )
            for slide in deck.slides
        ],
    )


def get_deck_with_slides(db: Session, deck_id: UUID, user_id: UUID) -> DeckDetailResponse:
    deck = get_slide_deck_by_id(db, deck_id, user_id)
    if not deck:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found")
    return _to_detail(db, deck)


def remove_deck(db: Session, deck_id: UUID, user_id: UUID) -> DeckDeleteResponse:
    deleted = delete_slide_deck(db, deck_id, user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found")

    return DeckDeleteResponse(
        success=True,
        deck_id=deck_id,
        message="Deck deleted successfully",
    )


def modify_deck(db: Session, deck_id: UUID, user_id: UUID, slides_data: list[dict]) -> DeckDetailResponse:
    deck = update_slide_deck_slides(db, deck_id, user_id, slides_data)
    if not deck:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found")
    return _to_detail(db, deck)


def assign_courses_to_deck(
    db: Session, user_id: UUID, deck_id: UUID, course_ids: list[UUID]
) -> DeckCoursesAssignmentResponse:
    """Ersetzt die LV-Zuordnung eines eigenen Decks (SCRUM-85). Leere Liste = keine LV."""
    deck = get_slide_deck_by_id(db, deck_id, user_id)
    if not deck:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found")

    unique_course_ids = ensure_courses_belong_to_user(db, user_id, course_ids)
    updated_ids = set_deck_courses(db, deck_id, unique_course_ids)
    return DeckCoursesAssignmentResponse(deck_id=deck_id, course_ids=updated_ids)
