from uuid import UUID
from sqlalchemy.orm import Session

from ..models.sql_models import SlideDeck, Slide, SlideDeckCourse

def create_slide_deck(
    db: Session,
    user_id: UUID,
    name: str,
    slides_data: list[dict],
    request_id: UUID | None = None,
    course_ids: list[UUID] | None = None,
) -> SlideDeck:
    deck = SlideDeck(
        user_id=user_id,
        name=name,
        request_id=request_id,
    )
    db.add(deck)
    db.flush()  # deck.id verfügbar, noch kein commit

    for s in slides_data:
        slide = Slide(
            deck_id=deck.id,
            position=s["position"],
            slide_type=s.get("slide_type"),
            title=s.get("title"),
            bullets=s.get("bullets"),
            examples=s.get("examples", []),
        )
        db.add(slide)

    # LV-Zuordnungen in derselben Transaktion wie Deck und Folien (SCRUM-85).
    for course_id in dict.fromkeys(course_ids or []):
        db.add(SlideDeckCourse(deck_id=deck.id, course_id=course_id))

    db.commit()
    db.refresh(deck)
    return deck

def get_slide_decks_by_user(
    db: Session,
    user_id: UUID,
    course_ids: list[UUID] | None = None,
    unassigned: bool = False,
) -> list[SlideDeck]:
    """Decks eines Nutzers, optional gefiltert nach LVs (mind. eine passt) oder ohne LV."""
    query = db.query(SlideDeck).filter(SlideDeck.user_id == user_id)
    if course_ids:
        query = query.filter(
            SlideDeck.id.in_(
                db.query(SlideDeckCourse.deck_id).filter(SlideDeckCourse.course_id.in_(course_ids))
            )
        )
    elif unassigned:
        query = query.filter(~SlideDeck.id.in_(db.query(SlideDeckCourse.deck_id)))
    return query.order_by(SlideDeck.created_at.desc()).all()


def get_course_ids_for_decks(db: Session, deck_ids: list[UUID]) -> dict[UUID, list[UUID]]:
    if not deck_ids:
        return {}
    rows = (
        db.query(SlideDeckCourse.deck_id, SlideDeckCourse.course_id)
        .filter(SlideDeckCourse.deck_id.in_(deck_ids))
        .order_by(SlideDeckCourse.created_at.asc())
        .all()
    )
    result: dict[UUID, list[UUID]] = {deck_id: [] for deck_id in deck_ids}
    for deck_id, course_id in rows:
        result[deck_id].append(course_id)
    return result


def set_deck_courses(db: Session, deck_id: UUID, course_ids: list[UUID]) -> list[UUID]:
    """Ersetzt alle LV-Zuordnungen eines Decks (leere Liste = keine LV)."""
    db.query(SlideDeckCourse).filter(SlideDeckCourse.deck_id == deck_id).delete(
        synchronize_session=False
    )
    unique_course_ids = list(dict.fromkeys(course_ids))
    for course_id in unique_course_ids:
        db.add(SlideDeckCourse(deck_id=deck_id, course_id=course_id))
    db.commit()
    return unique_course_ids

def get_slide_deck_by_id(db: Session, deck_id: UUID, user_id: UUID) -> SlideDeck | None:
    return (
        db.query(SlideDeck)
        .filter(SlideDeck.id == deck_id, SlideDeck.user_id == user_id)
        .first()
    )

def delete_slide_deck(db: Session, deck_id: UUID, user_id: UUID) -> bool:
    deck = get_slide_deck_by_id(db, deck_id, user_id)
    if not deck:
        return False
    db.delete(deck)
    db.commit()
    return True

def update_slide_deck_slides(
    db: Session,
    deck_id: UUID,
    user_id: UUID,
    slides_data: list[dict],
) -> SlideDeck | None:
    deck = get_slide_deck_by_id(db, deck_id, user_id)
    if not deck:
        return None
    
    # Delete existing slides
    for slide in deck.slides:
        db.delete(slide)
        
    db.flush()
    
    # Add new slides
    for s in slides_data:
        new_slide = Slide(
            deck_id=deck.id,
            position=s["position"],
            slide_type=s.get("slide_type"),
            title=s.get("title"),
            bullets=s.get("bullets"),
            examples=s.get("examples", []),
        )
        db.add(new_slide)
        
    db.commit()
    db.refresh(deck)
    return deck