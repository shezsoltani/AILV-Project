"""Unit-Tests für den PPTX-Export (T8.3).

Geprüft werden unterschiedliche Folientypen, erneutes Öffnen mit python-pptx
sowie Reihenfolge, Titel und Folienanzahl. Exporte bleiben im Speicher bzw.
in temporären Verzeichnissen; das Projektverzeichnis bleibt unverändert.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.enum.dml import MSO_FILL
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches

from app.models.slides_models import FREETEXT_MAX_WORDS

from app.services.pptx_export_service import build_slides_pptx

TOPIC = "Relationale Datenbanken"


def _title_slide(**overrides) -> dict:
    base = {
        "position": 1,
        "slide_type": "title",
        "title": "Einfuehrung in Datenbanken",
        "bullets": ["Ueberblick", "Lernziele"],
        "examples": [],
    }
    base.update(overrides)
    return base


def _content_slide(position: int = 2, **overrides) -> dict:
    base = {
        "position": position,
        "slide_type": "content",
        "title": "Primaerschluessel",
        "bullets": ["Eindeutig", "Nicht NULL"],
        "examples": ["id in der Tabelle students"],
    }
    base.update(overrides)
    return base


def _closing_slide(**overrides) -> dict:
    base = {
        "position": 3,
        "slide_type": "closing",
        "title": "Zusammenfassung",
        "bullets": ["Schluesselkonzepte", "Naechste Schritte"],
        "examples": [],
    }
    base.update(overrides)
    return base


def _open_pptx(pptx_bytes: bytes) -> Presentation:
    assert isinstance(pptx_bytes, (bytes, bytearray))
    assert len(pptx_bytes) > 0
    # PPTX ist ein ZIP; beginnt mit PK
    assert pptx_bytes[:2] == b"PK"
    return Presentation(io.BytesIO(pptx_bytes))


def _slide_texts(slide) -> list[str]:
    texts: list[str] = []
    for shape in slide.shapes:
        if not shape.has_text_frame:
            continue
        for paragraph in shape.text_frame.paragraphs:
            combined = "".join(run.text for run in paragraph.runs).strip()
            if combined:
                texts.append(combined)
    return texts


def _slide_titles(prs: Presentation) -> list[str]:
    """Erster nicht-leerer Text einer Folie gilt als Titel."""
    titles: list[str] = []
    for slide in prs.slides:
        texts = _slide_texts(slide)
        titles.append(texts[0] if texts else "")
    return titles


# ---------------------------------------------------------------------------
# Öffnen und Folientypen
# ---------------------------------------------------------------------------


class TestPptxOpenAndTypes:
    def test_empty_slides_yield_openable_presentation(self):
        pptx_bytes = build_slides_pptx([], TOPIC)
        prs = _open_pptx(pptx_bytes)
        assert len(prs.slides) == 0

    def test_title_content_closing_export(self):
        slides = [_title_slide(), _content_slide(), _closing_slide()]
        prs = _open_pptx(build_slides_pptx(slides, TOPIC))
        assert len(prs.slides) == 3
        titles = _slide_titles(prs)
        assert titles[0] == "Einfuehrung in Datenbanken"
        assert titles[1] == "Primaerschluessel"
        assert titles[2] == "Zusammenfassung"

    def test_content_includes_bullets_and_examples(self):
        slide = _content_slide(
            title="Normalisierung",
            bullets=["1NF", "2NF"],
            examples=["Studenten-Tabelle"],
        )
        prs = _open_pptx(build_slides_pptx([slide], TOPIC))
        all_text = "\n".join(_slide_texts(prs.slides[0]))
        assert "Normalisierung" in all_text
        assert "1NF" in all_text
        assert "2NF" in all_text
        assert "Studenten-Tabelle" in all_text
        assert "Bsp.:" in all_text

    @pytest.mark.parametrize("build", [_content_slide, _closing_slide])
    @pytest.mark.parametrize("bullets", [["Punkt"], []])
    def test_body_does_not_start_with_empty_line(self, build, bullets):
        slide = build(bullets=bullets, examples=["Beispiel"])
        shapes = _open_pptx(build_slides_pptx([slide], TOPIC)).slides[0].shapes
        body = next(s for s in shapes if s.has_text_frame and "Beispiel" in s.text)
        assert len(body.text_frame.paragraphs) == len(bullets) + 1


# ---------------------------------------------------------------------------
# Reihenfolge und Anzahl
# ---------------------------------------------------------------------------


class TestPptxOrderAndCount:
    def test_slides_are_sorted_by_position(self):
        slides = [
            _closing_slide(position=3, title="Ende"),
            _title_slide(position=1, title="Start"),
            _content_slide(position=2, title="Mitte"),
        ]
        prs = _open_pptx(build_slides_pptx(slides, TOPIC))
        assert _slide_titles(prs) == ["Start", "Mitte", "Ende"]

    def test_slide_count_matches_input(self):
        slides = [
            _title_slide(position=1),
            _content_slide(position=2, title="Kapitel 1"),
            _content_slide(position=3, title="Kapitel 2"),
            _content_slide(position=4, title="Kapitel 3"),
            _closing_slide(position=5),
        ]
        prs = _open_pptx(build_slides_pptx(slides, TOPIC))
        assert len(prs.slides) == 5
        assert _slide_titles(prs) == [
            "Einfuehrung in Datenbanken",
            "Kapitel 1",
            "Kapitel 2",
            "Kapitel 3",
            "Zusammenfassung",
        ]

    def test_unknown_slide_type_falls_back_to_content(self):
        slide = {
            "position": 1,
            "slide_type": "section",
            "title": "Sonderfolie",
            "bullets": ["Punkt"],
            "examples": [],
        }
        prs = _open_pptx(build_slides_pptx([slide], TOPIC))
        assert len(prs.slides) == 1
        assert _slide_titles(prs)[0] == "Sonderfolie"


# ---------------------------------------------------------------------------
# Keine Dateien im Projektverzeichnis
# ---------------------------------------------------------------------------


class TestPptxNoProjectFiles:
    def test_export_in_memory_and_optional_tmp(self, tmp_path: Path):
        before = {p.name for p in Path.cwd().iterdir()}
        pptx_bytes = build_slides_pptx(
            [_title_slide(), _content_slide(), _closing_slide()],
            TOPIC,
        )
        # Erneut im Speicher öffnen
        prs = _open_pptx(pptx_bytes)
        assert len(prs.slides) == 3

        # Optional in tmp_path schreiben (nicht Projektverzeichnis)
        target = tmp_path / "folien.pptx"
        target.write_bytes(pptx_bytes)
        reopened = Presentation(str(target))
        assert len(reopened.slides) == 3

        after = {p.name for p in Path.cwd().iterdir()}
        assert after == before


class TestFreetextExport:
    def test_freetext_and_examples_share_one_box_without_bullets(self):
        body = "Ein Primärschlüssel identifiziert einen Datensatz eindeutig.\nEr besteht aus einer oder mehreren Spalten."
        example = "id in der Tabelle students"
        prs = _open_pptx(build_slides_pptx([
            _content_slide(body_text=body, bullets=["Überholter Stichpunkt"], examples=[example]),
        ], TOPIC))
        slide = prs.slides[0]
        boxes = [shape for shape in slide.shapes if shape.has_text_frame and body in shape.text]
        assert len(boxes) == 1
        assert boxes[0].text == f"{body}\nBsp.: {example}"
        assert "Überholter Stichpunkt" not in "\n".join(_slide_texts(slide))

    def test_maximum_length_text_has_fixed_wrapped_area(self):
        sentence = "Relationale Datenbanken verbinden Tabellen über gemeinsame Schlüssel und sichern referenzielle Integrität."
        words = sentence.split() * FREETEXT_MAX_WORDS
        body = " ".join(words[:FREETEXT_MAX_WORDS])
        prs = _open_pptx(build_slides_pptx([_content_slide(body_text=body)], TOPIC))
        slide = prs.slides[0]
        box = next(shape for shape in slide.shapes if shape.has_text_frame and body in shape.text)
        footer = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text == TOPIC)

        assert box.text.startswith(body + "\nBsp.: ")
        assert box.text_frame.word_wrap is True
        assert box.text_frame.auto_size == MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        assert 0 < box.left < box.left + box.width <= prs.slide_width
        assert 0 < box.top < box.top + box.height <= footer.top < prs.slide_height

    def test_null_body_text_preserves_bullet_layout(self):
        original = _content_slide()
        with_null = {**original, "body_text": None}
        first = _open_pptx(build_slides_pptx([original], TOPIC)).slides[0]
        second = _open_pptx(build_slides_pptx([with_null], TOPIC)).slides[0]
        assert first.shapes._spTree.xml == second.shapes._spTree.xml


class TestTeachingSlides:
    def _slide(self, **overrides):
        return _open_pptx(build_slides_pptx([_content_slide(examples=[], **overrides)], TOPIC)).slides[0]

    def test_notes_end_up_in_the_speaker_notes_only(self):
        slide = self._slide(notes="Hier die Lösung erklären.")
        assert slide.notes_slide.notes_text_frame.text == "Hier die Lösung erklären."
        assert "Lösung" not in "\n".join(_slide_texts(slide))

    def test_slides_without_notes_have_no_notes_page(self):
        assert not self._slide(notes=None).has_notes_slide

    def test_title_uses_the_title_placeholder(self):
        prs = _open_pptx(build_slides_pptx([_title_slide(), _content_slide(), _closing_slide()], TOPIC))
        assert [s.shapes.title.text for s in prs.slides] == [
            "Einfuehrung in Datenbanken", "Primaerschluessel", "Zusammenfassung",
        ]
        assert prs.core_properties.title == TOPIC

    def test_comparison_becomes_a_table_with_equal_rows(self):
        slide = self._slide(layout="comparison", bullets=[], columns=[
            {"heading": "B-Baum", "points": ["Sortiert", "Bereiche möglich"]},
            {"heading": "Hash", "points": ["Unsortiert"]},
        ])
        table = next(shape for shape in slide.shapes if shape.has_table).table
        assert [[cell.text for cell in row.cells] for row in table.rows] == [
            ["B-Baum", "Hash"], ["Sortiert", "Unsortiert"], ["Bereiche möglich", ""],
        ]

    def test_process_steps_are_a_numbered_list_in_order(self):
        steps = ["Wurzel lesen", "Blatt suchen", "Datenseite laden"]
        body = self._slide(layout="process", bullets=steps).placeholders[1]
        assert body.text.split("\n") == steps
        assert body._element.xml.count('type="arabicPeriod"') == 3

    def test_question_shows_text_and_lettered_answers(self):
        slide = self._slide(layout="question", body_text="Welcher Index passt?", bullets=["B-Baum", "Hash"])
        question = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text == "Welcher Index passt?")
        answers = next(shape for shape in slide.shapes if shape.has_table)
        assert [[cell.text for cell in row.cells] for row in answers.table.rows] == [["A", "B-Baum"], ["B", "Hash"]]
        assert question.top + question.height <= answers.top

    @pytest.mark.parametrize(("layout", "markers"), [("objectives", ["✓"] * 8), ("agenda", list("12345678"))])
    def test_objectives_and_agenda_are_rows_that_fit_on_the_slide(self, layout, markers):
        texts = ["Den Aufbau eines Index erklären"] * 8
        slide = self._slide(layout=layout, bullets=texts)
        rows = next(shape for shape in slide.shapes if shape.has_table)
        assert [[cell.text for cell in row.cells] for row in rows.table.rows] == [list(row) for row in zip(markers, texts)]
        assert rows.top + sum(row.height for row in rows.table.rows) <= Inches(6.8)
        assert {cell.fill.type for row in rows.table.rows for cell in row.cells} == {MSO_FILL.BACKGROUND}

    @pytest.mark.parametrize("layout", ["definition", "example"])
    def test_definition_and_case_stand_in_a_coloured_box_above_the_points(self, layout):
        slide = self._slide(layout=layout, body_text="Mara sucht.\n\nWie geht es schneller?", bullets=["Nutzt einen Index"])
        box = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text.startswith("Mara"))
        assert box.text == "Mara sucht.\nWie geht es schneller?"
        assert box.fill.type is not None
        assert slide.placeholders[1].text == "Nutzt einen Index"
        assert box.top + box.height <= slide.placeholders[1].top

    @pytest.mark.parametrize("fields", [
        {"layout": "definition", "body_text": "Ein Index ist eine sortierte Zusatzstruktur. " * 9},
        {"layout": "code", "body_text": "\n".join(["print(1)"] * 15)},
    ])
    def test_text_above_the_points_shrinks_when_there_are_many(self, fields):
        few = self._slide(**fields, bullets=["Nutzt einen Index"])
        many = self._slide(**fields, bullets=["Nutzt einen Index", "- Kostet zusätzlichen Speicher"] * 4)
        assert many.placeholders[1].top < few.placeholders[1].top
        assert many.placeholders[1].height > few.placeholders[1].height

    def test_discussion_is_centered_and_separates_its_parts(self):
        text = "Zeit: 10 Minuten\n\nDiskutieren Sie in Gruppen:\nWann lohnt sich ein Index?\n\nStellen Sie Ihre Ergebnisse vor."
        slide = self._slide(layout="discussion", body_text=text, bullets=[])
        title, body = slide.placeholders[0], slide.placeholders[1]
        paragraphs = body.text_frame.paragraphs
        assert [p.text for p in paragraphs] == [line for line in text.split("\n") if line]
        assert {p.alignment for p in [*title.text_frame.paragraphs, *paragraphs]} == {PP_ALIGN.CENTER}
        assert paragraphs[0].space_after > paragraphs[1].space_after
        assert title.top + title.height <= body.top

    def test_code_keeps_lines_and_indentation_in_a_fixed_width_font(self):
        code = "def quadrat(x):\n\treturn x * x\n\nprint(quadrat(3))"
        slide = self._slide(layout="code", body_text=code, bullets=["Gibt 9 aus"])
        box = next(shape for shape in slide.shapes if shape.has_text_frame and "quadrat" in shape.text)
        assert box.text == "def quadrat(x):\n    return x * x\n\nprint(quadrat(3))"
        assert {run.font.name for p in box.text_frame.paragraphs for run in p.runs} == {"Consolas"}
        assert slide.placeholders[1].text == "Gibt 9 aus"
        assert box.top + box.height <= slide.placeholders[1].top

    def test_formulas_are_editable_and_broken_ones_stay_text(self):
        slide = self._slide(bullets=[r"$\frac{a}{b}$", r"Fehler $\frac{1}$ hier"])
        body = slide.placeholders[1]
        assert len(body.text_frame.paragraphs) == 2
        assert body._element.xml.count("<m:f>") == 1
        assert body.text_frame.paragraphs[1].text == r"Fehler $\frac{1}$ hier"

    @pytest.mark.parametrize("fields", [
        {"layout": "question", "body_text": "Was spricht gegen viele Indizes?"},
        {"layout": "section"},
        {"layout": "discussion"},
        {"layout": "comparison", "columns": [{"heading": "A", "points": ["x"]}, {"heading": "B", "points": ["y"]}]},
        {"slide_type": "title"},
        {"slide_type": "closing"},
    ])
    def test_no_empty_placeholder_remains(self, fields):
        slide = self._slide(bullets=[], **fields)
        assert all(placeholder.text for placeholder in slide.placeholders)

    def test_sub_points_are_indented_bullets_without_their_prefix(self):
        body = self._slide(layout="bullets", bullets=["Vorteile", "- Sucht schnell", "Kostet Speicher"]).placeholders[1]
        paragraphs = body.text_frame.paragraphs
        assert [(p.text, p.level) for p in paragraphs] == [("Vorteile", 0), ("Sucht schnell", 1), ("Kostet Speicher", 0)]
        assert paragraphs[1].runs[0].font.size < paragraphs[0].runs[0].font.size
        assert int(paragraphs[1]._p.pPr.get("marL")) > int(paragraphs[0]._p.pPr.get("marL"))

    def test_full_slide_with_sub_points_uses_a_smaller_font(self):
        long_point = "Dichter Verkehr erhöht Lärm und Emissionen in den Städten und schadet der Gesundheit vieler Menschen dort sehr"
        bullets = [point for _ in range(6) for point in (long_point, f"- {long_point}")]
        size = self._slide(layout="bullets", bullets=bullets).placeholders[1].text_frame.paragraphs[0].runs[0].font.size.pt
        assert 12 <= size < 20

    def test_content_slides_carry_logo_and_deck_title(self):
        prs = _open_pptx(build_slides_pptx([
            _title_slide(), _content_slide(2), _content_slide(3, layout="section", bullets=[]), _closing_slide(position=4),
        ], TOPIC))
        assert [TOPIC in _slide_texts(slide) for slide in prs.slides] == [False, True, False, True]
        assert [sum(hasattr(shape, "image") for shape in slide.shapes) for slide in prs.slides] == [1, 1, 1, 1]

    def test_long_deck_title_is_shortened_in_the_footer(self):
        slide = _open_pptx(build_slides_pptx([_content_slide()], "Datenbanken " * 16)).slides[0]
        footer = next(text for text in _slide_texts(slide) if text.endswith("…"))
        assert len(footer) <= 90

    def test_title_text_lies_above_the_photo(self):
        slide = _open_pptx(build_slides_pptx([_title_slide()], TOPIC)).slides[0]
        assert hasattr(slide.shapes[0], "image")
        assert slide.shapes[0].width == pytest.approx(slide.part.package.presentation_part.presentation.slide_width, rel=0.001)

    @pytest.mark.parametrize("layout", ["process", "comparison"])
    def test_removing_all_points_still_exports(self, layout):
        assert self._slide(layout=layout, bullets=[], columns=[]).shapes.title.text == "Primaerschluessel"

    def test_long_words_are_not_split_in_narrow_columns(self):
        word = "Gewichtsaktualisierungsverfahren"
        columns = [{"heading": str(i), "points": [word, "Kurz"]} for i in range(3)]
        table = next(s for s in self._slide(layout="comparison", bullets=[], columns=columns).shapes if s.has_table).table
        size = table.cell(1, 0).text_frame.paragraphs[0].runs[0].font.size.pt
        assert len(word) * size * 0.55 <= table.columns[0].width.pt
