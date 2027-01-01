"""
Unit-Tests für die Folien-Validatoren.
Kein Datenbankzugriff, keine Netzwerkverbindung nötig.
"""

import pytest
from fastapi import HTTPException

from app.services.validators.slides_request_validator import SlidesGenerateRequestValidator
from app.services.validators.slides_outline_validator import find_structure_problems, validate_slide_outline
from app.services.validators.slides_content_validator import validate_slides_content
from app.services.validators.slides_improve_validator import validate_slides_improve
from app.core.exceptions import (
    ContextTextTooLongError,
    SlideOutlineValidationError,
    SlidesContentValidationError,
    SlidesImproveValidationError,
)
from app.models.generate_models import Language


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------

def _outline(n: int = 3) -> list[dict]:
    """Minimale, valide Outline mit n Folien (title + n-2 content + closing)."""
    slides = [{"position": 1, "slide_type": "title", "title": "Einleitung"}]
    for i in range(2, n):
        slides.append({"position": i, "slide_type": "content", "title": f"Kapitel {i}"})
    slides.append({"position": n, "slide_type": "closing", "title": "Zusammenfassung"})
    return slides

# Bullets mit ≥8 Wörtern (Minimum-Anforderung des Validators)
_LONG_BULLET = [
    "Photosynthese wandelt Lichtenergie in chemische Energie mithilfe von Chlorophyll um",
    "Pflanzen benötigen Kohlendioxid, Wasser und Sonnenlicht für den gesamten Prozess",
    "Das Ergebnis sind Glucose als Energiespeicher und Sauerstoff als Nebenprodukt",
]

def _content_slide(position: int, slide_type: str, title: str,
                   bullets: list[str] | None = None,
                   examples: list[str] | None = None) -> dict:
    """Erstellt ein valides Content-Slide-Dict."""
    if bullets is None:
        if slide_type == "title":
            bullets = ["Willkommen zur Präsentation über dieses wichtige Thema heute"]
        elif slide_type == "closing":
            bullets = ["Vielen Dank für Ihre Aufmerksamkeit und Ihre wertvollen Fragen",
                       "Fragen und Anmerkungen sind herzlich willkommen und erwünscht"]
        else:
            bullets = list(_LONG_BULLET)
    return {
        "position": position,
        "slide_type": slide_type,
        "title": title,
        "bullets": bullets,
        "examples": examples if examples is not None else [],
    }

def _valid_content(outline: list[dict]) -> list[dict]:
    """Erstellt valide Content-Slides passend zur Outline.

    Alle content-Slides erhalten ein Beispiel.
    """
    slides = []
    for o in outline:
        examples = ["Beispiel: Sonnenenergie in Algen"] if o["slide_type"] == "content" else []
        slides.append(_content_slide(o["position"], o["slide_type"], o["title"],
                                     examples=examples))
    return slides


# ===========================================================================
# SlidesGenerateRequestValidator
# ===========================================================================

class _FakeLanguage:
    """Stand-in für eine nicht unterstützte Sprache (Language-Enum kennt nur de/en)."""
    def __init__(self, value: str):
        self.value = value


class _FakeReq:
    """Minimales Fake-Request-Objekt, das Pydantic-Validierung umgeht."""
    def __init__(self, **kw):
        self.topic = kw.get("topic", "Klimawandel")
        self.slide_count = kw.get("slide_count", 5)
        self.language = kw.get("language", Language.de)
        self.context_text = kw.get("context_text", None)
        self.upload_context = kw.get("upload_context", None)
        self.custom_prompts = kw.get("custom_prompts", None)


class TestSlidesRequestValidator:
    v = SlidesGenerateRequestValidator()

    def test_valid_request(self):
        self.v.validate(_FakeReq())

    def test_topic_too_short_raises(self):
        with pytest.raises(HTTPException) as exc:
            self.v.validate(_FakeReq(topic="AB"))
        assert exc.value.status_code == 422

    def test_topic_too_long_raises(self):
        with pytest.raises(HTTPException) as exc:
            self.v.validate(_FakeReq(topic="x" * 201))
        assert exc.value.status_code == 422

    def test_slide_count_at_min_passes(self):
        self.v.validate(_FakeReq(slide_count=5))

    def test_slide_count_at_max_passes(self):
        self.v.validate(_FakeReq(slide_count=50))

    def test_slide_count_below_min_raises(self):
        with pytest.raises(HTTPException) as exc:
            self.v.validate(_FakeReq(slide_count=4))
        assert exc.value.status_code == 422

    def test_slide_count_above_max_raises(self):
        with pytest.raises(HTTPException) as exc:
            self.v.validate(_FakeReq(slide_count=51))
        assert exc.value.status_code == 422

    def test_supported_language_en_passes(self):
        self.v.validate(_FakeReq(language=Language.en))

    def test_unsupported_language_raises(self):
        with pytest.raises(HTTPException) as exc:
            self.v.validate(_FakeReq(language=_FakeLanguage("fr")))
        assert exc.value.status_code == 422

    def test_context_text_over_limit_raises(self):
        with pytest.raises(ContextTextTooLongError):
            self.v.validate(_FakeReq(context_text="x" * 50_001))

    def test_upload_context_over_limit_raises(self):
        with pytest.raises(ContextTextTooLongError):
            self.v.validate(_FakeReq(upload_context="x" * 50_001))


# ===========================================================================
# validate_slide_outline
# ===========================================================================

class TestSlideOutlineValidator:

    def test_valid_outline(self):
        validate_slide_outline(_outline(4), expected_count=4)

    def test_wrong_count_raises(self):
        with pytest.raises(SlideOutlineValidationError, match="Expected 5"):
            validate_slide_outline(_outline(4), expected_count=5)

    def test_missing_field_raises(self):
        data = [{"position": 1, "slide_type": "title"}]  # kein title
        with pytest.raises(SlideOutlineValidationError, match="title"):
            validate_slide_outline(data, expected_count=1)

    def test_first_slide_not_title_raises(self):
        data = _outline(3)
        data[0]["slide_type"] = "content"
        with pytest.raises(SlideOutlineValidationError, match="title"):
            validate_slide_outline(data, expected_count=3)

    def test_last_slide_not_closing_raises(self):
        data = _outline(3)
        data[-1]["slide_type"] = "content"
        with pytest.raises(SlideOutlineValidationError, match="closing"):
            validate_slide_outline(data, expected_count=3)

    def test_middle_slide_not_content_raises(self):
        data = _outline(4)
        data[1]["slide_type"] = "closing"
        with pytest.raises(SlideOutlineValidationError, match="content"):
            validate_slide_outline(data, expected_count=4)

    def test_wrong_position_raises(self):
        data = _outline(3)
        data[1]["position"] = 99
        with pytest.raises(SlideOutlineValidationError, match="position"):
            validate_slide_outline(data, expected_count=3)


# ===========================================================================
# validate_slides_content
# ===========================================================================

class TestSlidesContentValidator:

    def test_valid_content(self):
        outline = _outline(3)
        validate_slides_content(_valid_content(outline), outline)

    def test_wrong_slide_count_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        with pytest.raises(SlidesContentValidationError, match="Expected"):
            validate_slides_content(content[:1], outline)

    def test_missing_field_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        del content[0]["bullets"]
        with pytest.raises(SlidesContentValidationError, match="bullets"):
            validate_slides_content(content, outline)

    def test_title_mismatch_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[0]["title"] = "Falscher Titel"
        with pytest.raises(SlidesContentValidationError, match="title"):
            validate_slides_content(content, outline)

    def test_slide_type_mismatch_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[0]["slide_type"] = "content"
        with pytest.raises(SlidesContentValidationError, match="slide_type"):
            validate_slides_content(content, outline)

    def test_too_few_bullets_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        # content-Slide braucht 3–7 Bullets; leere Liste → zu wenig
        content[1]["bullets"] = []
        with pytest.raises(SlidesContentValidationError, match="bullets"):
            validate_slides_content(content, outline)

    def test_placeholder_bullet_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[1]["bullets"][0] = "..."
        with pytest.raises(SlidesContentValidationError, match="placeholder"):
            validate_slides_content(content, outline)

    def test_bullet_too_short_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[1]["bullets"][0] = "Zu kurz"
        with pytest.raises(SlidesContentValidationError, match="word"):
            validate_slides_content(content, outline)

    def test_examples_on_title_slide_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[0]["examples"] = ["Unerlaubtes Beispiel"]
        with pytest.raises(SlidesContentValidationError, match="examples"):
            validate_slides_content(content, outline)

    def test_slides_without_examples_are_accepted(self):
        """Ohne Pflichtquote muss die KI keine Füllbeispiele schreiben."""
        outline = _outline(5)
        content = _valid_content(outline)
        for slide in content:
            slide["examples"] = []
        validate_slides_content(content, outline)

    def test_overlong_example_raises(self):
        outline = _outline(3)
        content = _valid_content(outline)
        content[1]["examples"] = ["wort " * 60]
        validate_slides_content(content, outline)
        content[1]["examples"] = ["wort " * 61]
        with pytest.raises(SlidesContentValidationError, match="61 words"):
            validate_slides_content(content, outline)


# ===========================================================================
# validate_slides_improve
# ===========================================================================

class TestSlidesImproveValidator:

    def _original(self):
        outline = _outline(3)
        return _valid_content(outline)  # alle content-Slides haben Beispiele

    def _improved(self):
        """Kopie des Originals – behält Bullets (≥8 Wörter) und Beispiele."""
        return [
            _content_slide(s["position"], s["slide_type"], s["title"],
                           examples=list(s.get("examples", [])))
            for s in self._original()
        ]

    def test_valid_improve(self):
        orig = self._original()
        imp = self._improved()
        validate_slides_improve(imp, orig)

    def test_count_mismatch_raises(self):
        orig = self._original()
        with pytest.raises(SlidesImproveValidationError, match="same number"):
            validate_slides_improve(self._improved()[:1], orig)

    def test_position_change_raises(self):
        orig = self._original()
        imp = self._improved()
        imp[0]["position"] = 99
        with pytest.raises(SlidesImproveValidationError, match="position"):
            validate_slides_improve(imp, orig)

    def test_slide_type_change_raises(self):
        orig = self._original()
        imp = self._improved()
        imp[0]["slide_type"] = "content"
        with pytest.raises(SlidesImproveValidationError, match="slide_type"):
            validate_slides_improve(imp, orig)

    def test_empty_title_raises(self):
        orig = self._original()
        imp = self._improved()
        imp[0]["title"] = "   "
        with pytest.raises(SlidesImproveValidationError, match="title"):
            validate_slides_improve(imp, orig)

    def test_placeholder_bullet_raises(self):
        orig = self._original()
        imp = self._improved()
        imp[1]["bullets"][0] = "todo"
        with pytest.raises(SlidesImproveValidationError, match="placeholder"):
            validate_slides_improve(imp, orig)

    def test_bullet_count_change_too_large_raises(self):
        orig = self._original()
        imp = self._improved()
        # Mehr als ±1 Bullet hinzufügen
        imp[1]["bullets"] = imp[1]["bullets"] + [
            "Ein zusätzlicher langer Bullet über ein wichtiges Thema",
            "Noch ein weiterer Bullet mit ausreichend vielen Wörtern hier",
            "Und noch ein weiterer vollständiger deklarativer Satz mit Verb",
        ]
        with pytest.raises(SlidesImproveValidationError, match="bullet count"):
            validate_slides_improve(imp, orig)

    def test_unhelpful_examples_may_be_removed(self):
        orig = self._original()
        imp = self._improved()
        assert orig[1]["examples"], "Setup-Fehler: Original hat kein Beispiel"
        imp[1]["examples"] = []
        validate_slides_improve(imp, orig)

    def test_examples_null_raises(self):
        imp = self._improved()
        imp[1]["examples"] = None
        with pytest.raises(SlidesImproveValidationError, match="must be array"):
            validate_slides_improve(imp, self._original())


# ---------------------------------------------------------------------------
# Freitext-Modus
# ---------------------------------------------------------------------------

def _body(words: int = 50) -> str:
    return " ".join(f"wort{i}" for i in range(words))


def _freetext_content(body_words: int = 50) -> list[dict]:
    data = []
    for item in _outline(3):
        slide = dict(item)
        if item["slide_type"] == "content":
            slide.update(bullets=[], body_text=_body(body_words),
                         examples=["Ein Beispiel aus der Praxis."])
        elif item["slide_type"] == "title":
            slide.update(bullets=["Willkommen zur Praesentation ueber dieses wichtige Thema"], examples=[])
        else:
            slide.update(bullets=["Vielen Dank fuer Ihre Aufmerksamkeit", "Fragen sind willkommen"], examples=[])
        data.append(slide)
    return data


def test_freetext_content_valid():
    validate_slides_content(_freetext_content(), _outline(3), "freetext")


@pytest.mark.parametrize("mutate, fragment", [
    (lambda s: s.pop("body_text"), "body_text"),
    (lambda s: s.update(body_text="   "), "body_text"),
    (lambda s: s.update(body_text=_body(10)), "min."),
    (lambda s: s.update(body_text=_body(500)), "max."),
    (lambda s: s.update(bullets=["Ein Stichpunkt mit genug Woertern fuer die Pruefung hier"]), "empty 'bullets'"),
])
def test_freetext_content_invalid(mutate, fragment):
    data = _freetext_content()
    mutate(data[1])
    with pytest.raises(SlidesContentValidationError, match=fragment):
        validate_slides_content(data, _outline(3), "freetext")


def test_bullets_mode_unchanged_ignores_body_text_rules():
    data = [dict(s) for s in _freetext_content()]
    with pytest.raises(SlidesContentValidationError):
        validate_slides_content(data, _outline(3))  # leere Bullets sind im Stichpunkt-Modus ungueltig


def test_freetext_improve_valid():
    old = _freetext_content(50)
    new = _freetext_content(55)
    validate_slides_improve(new, old, "freetext")


def test_freetext_improve_missing_or_empty_body():
    old = _freetext_content()
    new = _freetext_content()
    new[1]["body_text"] = ""
    with pytest.raises(SlidesImproveValidationError, match="body_text"):
        validate_slides_improve(new, old, "freetext")


def test_freetext_improve_heavily_shortened():
    old = _freetext_content(100)
    new = _freetext_content(45)
    with pytest.raises(SlidesImproveValidationError, match="shortened"):
        validate_slides_improve(new, old, "freetext")


def test_freetext_improve_rejects_bullets():
    old = _freetext_content()
    new = _freetext_content()
    new[1]["bullets"] = ["Ein Stichpunkt mit genug Woertern fuer die Pruefung hier"]
    with pytest.raises(SlidesImproveValidationError, match="bullets"):
        validate_slides_improve(new, old, "freetext")


def test_both_stages_accept_middle_excerpt():
    outline = _outline(30)[10:20]
    content = _valid_content(outline)
    validate_slides_content(content, outline)
    validate_slides_improve(content, content)


@pytest.mark.parametrize("changes", [
    {"position": 1},
    {"position": 12},
    {"slide_type": "closing"},
])
def test_both_stages_reject_wrong_excerpt_positions_and_types(changes):
    outline = _outline(30)[10:20]
    content = _valid_content(outline)
    invalid = [{**content[0], **changes}, *content[1:]]
    with pytest.raises(SlidesContentValidationError):
        validate_slides_content(invalid, outline)
    with pytest.raises(SlidesImproveValidationError):
        validate_slides_improve(invalid, content)


def test_both_stages_accept_single_closing_slide():
    outline = _outline(11)[-1:]
    content = _valid_content(outline)
    validate_slides_content(content, outline)
    validate_slides_improve(content, content)


# ---------------------------------------------------------------------------
# Folienarten und Sprechernotizen
# ---------------------------------------------------------------------------

_POINTS = ["Sucht einzelne Werte schnell", "Liest sortierte Bereiche"]


def _layout_slide(layout: str) -> dict:
    slide = {
        "position": 2, "slide_type": "content", "title": "Indizes", "examples": ["Suche nach Matrikelnummer 4711"],
        "bullets": ["Beschleunigt die Suche", "Kostet zusätzlichen Speicher", "Bremst jeden Schreibzugriff"],
        "body_text": None, "columns": [], "notes": "Wort " * 60,
    }
    if layout in ("definition", "example", "question", "code"):
        slide["body_text"] = "Ein Index ist eine sortierte Hilfsstruktur."
    if layout == "discussion":
        slide["body_text"] = "Zeit: 10 Minuten\n\nDiskutieren Sie in Gruppen:\nWann lohnt sich ein Index?"
    if layout in ("section", "discussion"):
        slide["bullets"] = []
    if layout == "comparison":
        slide["bullets"] = []
        slide["columns"] = [{"heading": "B-Baum", "points": _POINTS}, {"heading": "Hash", "points": _POINTS}]
    return slide


def _layout_outline(layout: str) -> list[dict]:
    return [{"position": 2, "slide_type": "content", "title": "Indizes", "layout": layout}]


@pytest.mark.parametrize("layout", [
    "objectives", "agenda", "section", "bullets", "definition", "comparison", "process", "example", "question", "discussion",
    "code",
])
def test_every_layout_is_accepted_by_both_stages(layout):
    slide = _layout_slide(layout)
    validate_slides_content([slide], _layout_outline(layout))
    validate_slides_improve([slide], [{**slide, "layout": layout}])


@pytest.mark.parametrize(("layout", "changes", "message"), [
    ("bullets", {"bullets": ["Beschleunigt die Suche"]}, "3–6 bullets"),
    ("bullets", {"bullets": ["wort " * 19, "Kostet mehr Speicher", "Bremst jedes Schreiben"]}, "19 word"),
    ("bullets", {"bullets": ["- Sucht schnell", "Kostet mehr Speicher", "Bremst jedes Schreiben"]}, "main point"),
    ("bullets", {"bullets": ["Vorteile", "- ", "Bremst jedes Schreiben"]}, "sub-point is empty"),
    ("bullets", {"bullets": ["Vorteile", *["- Sucht schnell"] * 9]}, "9 sub-points"),
    ("bullets", {"bullets": ["Vorteile", "- " + "wort " * 19, "Bremst jedes Schreiben"]}, "19 word"),
    ("bullets", {"bullets": ["Vorteile", "- Sucht schnell", "Nachteile"]}, "1 word"),
    ("bullets", {"bullets": ["Bremst jedes Schreiben"] * 7}, "got 7"),
    ("section", {"bullets": ["Kostet mehr Speicher"]}, "0–0 bullets"),
    ("agenda", {"bullets": ["Grundlagen"]}, "2–8 bullets"),
    ("bullets", {"notes": None}, "notes"),
    ("bullets", {"notes": "Zu kurz"}, "got 2"),
    ("bullets", {"notes": "Wort " * 251}, "got 251"),
    ("definition", {"body_text": None}, "body_text"),
    ("definition", {"body_text": "Wort " * 61}, "max. 60"),
    ("question", {"body_text": "TODO"}, "placeholder"),
    ("example", {"body_text": "Wort " * 71}, "max. 70"),
    ("example", {"bullets": [], "body_text": "Wie findet Mara die Bestellung?"}, "at least 20 words"),
    ("discussion", {"body_text": None}, "body_text"),
    ("discussion", {"bullets": ["Ja", "Nein"]}, "0–0 bullets"),
    ("code", {"body_text": "```sql\nSELECT 1\n```"}, "without ```"),
    ("code", {"body_text": "SELECT 1\n" * 16}, "at most 15 lines"),
    ("code", {"body_text": "x" * 81}, "80 characters"),
    ("comparison", {"columns": []}, "2 or 3"),
    ("comparison", {"columns": [{"heading": "A", "points": _POINTS}, "B"]}, "must be an object"),
    ("comparison", {"columns": [{"heading": " ", "points": _POINTS}] * 2}, "heading"),
    ("comparison", {"columns": [{"heading": "A", "points": _POINTS[:1]}] * 2}, "2 to 5 points"),
    ("comparison", {"columns": [{"heading": "A"}] * 2}, "points"),
])
def test_both_stages_reject_content_that_does_not_fit_the_layout(layout, changes, message):
    original = _layout_slide(layout)
    slide = {**original, **changes}
    with pytest.raises(SlidesContentValidationError, match=message):
        validate_slides_content([slide], _layout_outline(layout))
    bullets = slide["bullets"]
    with pytest.raises(SlidesImproveValidationError, match=message):
        validate_slides_improve([slide], [{**original, "layout": layout, "bullets": bullets}])


@pytest.mark.parametrize("layout", ["bullets", "definition"])
def test_total_text_of_a_slide_is_limited(layout):
    slide = {**_layout_slide(layout), "bullets": ["Verwaltungsaufwand " * 15] * 4, "examples": []}
    outline = [{key: slide[key] for key in ("position", "slide_type", "title")} | {"layout": layout}]
    with pytest.raises(SlidesContentValidationError, match="characters of text"):
        validate_slides_content([slide], outline)

    slide["bullets"] = ["Verwaltungsaufwand " * 8] * 4
    validate_slides_content([slide], outline)


def test_sub_points_fill_a_slide_without_counting_as_main_points():
    bullets = ["Vorteile", "- Sucht schnell", "- Sortiert", "Nachteile", "- Kostet Speicher", "Bremst jedes Schreiben"]
    slide = {**_layout_slide("bullets"), "bullets": bullets}
    validate_slides_content([slide], _layout_outline("bullets"))
    validate_slides_improve([slide], [{**slide, "layout": "bullets"}])

    two_points = {**slide, "bullets": ["Vorteile", "- Sucht schnell", "- Sortiert"]}
    validate_slides_content([two_points], _layout_outline("bullets"))


def test_agenda_allows_single_word_chapters():
    slide = {**_layout_slide("agenda"), "bullets": ["Grundlagen", "Indexarten"], "examples": []}
    validate_slides_content([slide], _layout_outline("agenda"))


def test_question_allows_single_word_answers_and_open_questions():
    slide = _layout_slide("question")
    outline = _layout_outline("question")
    validate_slides_content([{**slide, "bullets": ["Ja", "Nein"], "examples": []}], outline)
    validate_slides_content([{**slide, "bullets": [], "examples": []}], outline)


def test_opening_problem_needs_no_bullets():
    slide = {**_layout_slide("example"), "bullets": [], "examples": []}
    slide["body_text"] = "Wort " * 20 + "\nWie findet Mara die Bestellung schneller?"
    validate_slides_content([slide], _layout_outline("example"))
    validate_slides_improve([slide], [{**slide, "layout": "example"}])


def test_long_formula_does_not_exceed_the_word_limit():
    formula = r"$P(K \mid T) = \frac{0{,}01 \cdot 0{,}99}{0{,}01 \cdot 0{,}99 + 0{,}99 \cdot 0{,}02 + 0 + 0 + 0 + 0} \approx 0{,}333$"
    slide = {**_layout_slide("process"), "bullets": [formula] * 3}
    validate_slides_content([slide], _layout_outline("process"))


def test_improve_keeps_the_number_of_columns():
    slide = {**_layout_slide("comparison"), "layout": "comparison"}
    changed = {**slide, "columns": [*slide["columns"], {"heading": "Bitmap", "points": _POINTS}]}
    with pytest.raises(SlidesImproveValidationError, match="columns"):
        validate_slides_improve([changed], [slide])


@pytest.mark.parametrize(("index", "layout", "mode"), [
    (1, "timeline", "bullets"),
    (1, ["process"], "bullets"),
    (0, "process", "bullets"),
    (1, "process", "freetext"),
])
def test_outline_rejects_unsuitable_layouts(index, layout, mode):
    outline = _outline(3)
    outline[index]["layout"] = layout
    with pytest.raises(SlideOutlineValidationError, match="layout"):
        validate_slide_outline(outline, 3, mode)


def test_outline_accepts_layouts_on_content_slides_only():
    outline = [{**item, "layout": "process" if item["slide_type"] == "content" else None} for item in _outline(4)]
    validate_slide_outline(outline, 4)


def _structure(*layouts, titles=None):
    return [
        {"position": i, "title": f"Thema {i}" if titles is None else titles[i - 1], "layout": layout}
        for i, layout in enumerate((None, *layouts, None), start=1)
    ]


START = ("objectives", "example", "definition")
LONG_START = ("objectives", "agenda", "example", "definition")


@pytest.mark.parametrize("layouts", [
    START,
    (*START, *["bullets"] * 4, "discussion"),
    (*LONG_START, *["bullets"] * 5, "discussion"),
    (*LONG_START, *["section", "bullets", "code", "process"] * 3, "discussion"),
])
def test_outline_following_the_template_has_no_structure_problems(layouts):
    assert find_structure_problems(_structure(*layouts)) == []


@pytest.mark.parametrize(("layouts", "expected"), [
    (("example", "objectives", "definition"), ["'objectives'", "'example'"]),
    (("objectives", "example", "bullets"), ["Slide 4 must have layout 'definition'"]),
    (("objectives", "example", "definition", "example"), ["'example' exactly once"]),
    ((*START, *["bullets"] * 5), ["'discussion' exactly once, at position 9"]),
    ((*START, "section", "bullets"), ["Do not use layout 'section' for 7 slides"]),
    ((*LONG_START, *["bullets"] * 12, "discussion"), ["at least 2; found 0"]),
    ((*LONG_START, "section", "section", *["bullets"] * 9, "discussion"), ["chapter at position 6 has no slides"]),
    ((*LONG_START, "section", *["bullets"] * 9, "section", "discussion"), ["chapter at position 16 has no slides"]),
])
def test_structure_problems_name_the_slide(layouts, expected):
    problems = find_structure_problems(_structure(*layouts))
    assert len(problems) == len(expected)
    for problem, text in zip(problems, expected):
        assert text in problem


def test_outline_without_any_layout_may_use_any_structure():
    assert find_structure_problems(_structure(None, None, None)) == []


@pytest.mark.parametrize("content_mode", ["bullets", "freetext"])
def test_duplicate_titles_are_a_structure_problem(content_mode):
    outline = _structure(*START, titles=["Indizes", "Lernziele", "Fall", "indizes ", "Ende"])
    problems = find_structure_problems(outline, content_mode)
    assert problems == ["Title 'indizes ' at position 4 is already used by another slide."]
