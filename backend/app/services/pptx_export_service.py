from __future__ import annotations

import io
import math
import re
import string
import textwrap
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Inches, Pt

from .formula_omml import latex_to_omml
from .slide_text import split_formulas, split_sub_point

_IMAGE_DIR = Path(__file__).resolve().parents[1] / "assets" / "images"
_LOGO = _IMAGE_DIR / "fh_logo.png"
# Foto mit Logo, 16:9
_TITLE_IMAGE = _IMAGE_DIR / "fh_title.jpg"

# Farben wie in slides.css, damit Export und Vorschau zusammenpassen
_BLUE = RGBColor(0x00, 0x65, 0x9C)
_GREY = RGBColor(0x71, 0x78, 0x7D)
_GREEN = RGBColor(0x5C, 0x7A, 0x00)
_TEXT = RGBColor(0x00, 0x00, 0x00)
_TEXT_SECONDARY = RGBColor(0x45, 0x4C, 0x55)
_LINE = RGBColor(0x9A, 0x9F, 0xA4)
_ROW_LINE = RGBColor(0xD5, 0xDA, 0xDE)
_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
# Kräftige Farbe und passende Fläche für Spalten, Zeilen und Textfelder
_COLORS = (
    (_BLUE, RGBColor(0xF2, 0xF7, 0xFA)),
    (_GREY, RGBColor(0xF4, 0xF5, 0xF5)),
    (_GREEN, RGBColor(0xF5, 0xF8, 0xEC)),
)

# Alle Maße in Zoll, Folie im Format 16:9
_SLIDE_WIDTH = 13.333
_SLIDE_HEIGHT = 7.5
_LEFT = 0.42
_WIDTH = 12.5
_TITLE_TOP = 0.2
_TITLE_HEIGHT = 1.0
_BODY_TOP = 1.3
_BODY_BOTTOM = 6.75
_FOOTER_TOP = 6.89
_NUMBER_LEFT = 12.45
_GAP = 0.3
_BULLET_INDENT = 0.32
_NUMBER_INDENT = 0.5
_SUB_POINT_INDENT = 0.82

_LAYOUT_TITLE_SLIDE = 0
_LAYOUT_TITLE_AND_CONTENT = 1
_LAYOUT_TITLE_ONLY = 5

_FONT = "Arial"
# Arial enthält kein Häkchen
_SYMBOL_FONT = "Segoe UI Symbol"
_BODY_SIZES = (24, 22, 20, 18, 16, 14, 12)
_SUB_POINT_SCALE = 0.84
_FOOTER_SIZE = 10
_MAX_FOOTER_TITLE = 90
_PARAGRAPH_SPACING = 8
_LINE_HEIGHT = 1.2
_FRACTION_EXTRA_LINES = 0.5
# Durchschnittliche Zeichenbreite von Arial im Verhältnis zur Schriftgröße
_CHAR_WIDTH = 0.52
# Einzelne Wörter können deutlich breiter als der Durchschnitt sein
_WORD_CHAR_WIDTH = 0.6

_CODE_FONT = "Consolas"
_CODE_CHAR_WIDTH = 0.55
_CODE_SIZES = (20, 18, 16, 14, 12, 11, 10)
_MAX_CODE_HEIGHT = 3.6
_MAX_PANEL_HEIGHT = 3.0
_MIN_PANEL_HEIGHT = 1.0
# So groß sollen Punkte unter einem Textfeld mindestens bleiben
_MIN_SIZE_BELOW_PANEL = 14


# Für die Größe zählt, was zu sehen ist: ohne LaTeX-Befehle, bei Brüchen nur etwa die Hälfte.
def _visible_text(text: str) -> str:
    return "".join(
        re.sub(r"\\[a-zA-Z]+|[\\{}^_]", "", part) if is_formula else part for part, is_formula in split_formulas(text)
    )


def _text_height(texts: list[str], size: int, width: float) -> float:
    height = 0.0
    for raw_text in texts:
        text, is_sub_point = split_sub_point(raw_text)
        text_size = size * _SUB_POINT_SCALE if is_sub_point else size
        text_width = width - _SUB_POINT_INDENT if is_sub_point else width
        chars_per_line = max(1, int(text_width * 72 / (text_size * _CHAR_WIDTH)))
        lines = sum(math.ceil(len(_visible_text(line)) / chars_per_line) or 1 for line in text.split("\n"))
        if "\\frac" in text:
            lines += _FRACTION_EXTRA_LINES
        height += lines * text_size * _LINE_HEIGHT + _PARAGRAPH_SPACING
    return height / 72


# PowerPoint passt Text erst beim Bearbeiten an, deshalb steht die passende Größe schon in der Datei.
def _fit_size(texts: list[str], sizes: tuple[int, ...], width: float, height: float) -> int:
    longest_word = max((len(word) for text in texts for word in _visible_text(text).split()), default=0)
    for size in sizes:
        word_fits = longest_word * size * _WORD_CHAR_WIDTH / 72 <= width
        if word_fits and _text_height(texts, size, width) <= height:
            return size
    return sizes[-1]


def _place(shape: Any, left: float, top: float, width: float, height: float) -> None:
    shape.left, shape.top, shape.width, shape.height = (Inches(v) for v in (left, top, width, height))


def _add_run(paragraph: Any, text: str, size: int, color: RGBColor, *, bold: bool = False, font: str = _FONT) -> None:
    run = paragraph.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold


# Setzt Formeln als bearbeitbare Formeln; nicht umwandelbare bleiben als Text stehen.
def _add_text(paragraph: Any, text: str, size: int, color: RGBColor, *, bold: bool = False) -> None:
    for part, is_formula in split_formulas(text):
        omml = latex_to_omml(part, size, str(color)) if is_formula else None
        if omml:
            paragraph._p.append(parse_xml(omml))
        else:
            _add_run(paragraph, f"${part}$" if is_formula else part, size, color, bold=bold)


# Ein neuer Textrahmen enthält bereits einen leeren Paragraph; dieser wird zuerst gefüllt
def _next_paragraph(tf: Any) -> Any:
    # tf.text kennt keine Formeln, deshalb zählen die Elemente.
    is_empty = len(tf.paragraphs) == 1 and len(tf.paragraphs[0]._p) == (tf.paragraphs[0]._p.pPr is not None)
    p = tf.paragraphs[0] if is_empty else tf.add_paragraph()
    p.space_before = Pt(0)
    p.space_after = Pt(_PARAGRAPH_SPACING)
    return p


def _remove_marker(paragraph: Any) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.set("marL", "0")
    p_pr.set("indent", "0")
    p_pr.append(parse_xml(f"<a:buNone {nsdecls('a')}/>"))


# Echte Aufzählung statt Zeichen im Text; numbering ist ein PowerPoint-Schema wie "arabicPeriod".
def _set_marker(paragraph: Any, is_sub_point: bool, numbering: str | None) -> None:
    is_numbered = numbering is not None and not is_sub_point
    hanging = _NUMBER_INDENT if is_numbered else _BULLET_INDENT
    if is_sub_point:
        # Nur mit eigener Ebene zählt PowerPoint eine Nummerierung nach Unterpunkten weiter.
        paragraph.level = 1
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.set("marL", str(Inches(_SUB_POINT_INDENT if is_sub_point else hanging)))
    p_pr.set("indent", str(-Inches(hanging)))
    if is_numbered:
        p_pr.append(parse_xml(f'<a:buClr {nsdecls("a")}><a:srgbClr val="{_BLUE}"/></a:buClr>'))
    p_pr.append(parse_xml(f'<a:buFont {nsdecls("a")} typeface="{_FONT}"/>'))
    marker = f'<a:buAutoNum {nsdecls("a")} type="{numbering}"/>' if is_numbered else f'<a:buChar {nsdecls("a")} char="•"/>'
    p_pr.append(parse_xml(marker))


def _add_example_paragraph(tf: Any, text: str, size: int) -> None:
    p = _next_paragraph(tf)
    _remove_marker(p)
    _add_run(p, "Bsp.: ", size, _BLUE, bold=True)
    _add_text(p, text, size, _TEXT_SECONDARY)


def _add_rectangle(slide: Any, left: float, top: float, width: float, height: float, fill: RGBColor) -> Any:
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *(Inches(v) for v in (left, top, width, height)))
    shape.shadow.inherit = False
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    return shape


def _add_picture(slide: Any, image: Path, left: float, top: float, width: float, description: str) -> Any:
    picture = slide.shapes.add_picture(str(image), Inches(left), Inches(top), width=Inches(width))
    picture._element.nvPicPr.cNvPr.set("descr", description)
    return picture


def _add_logo(slide: Any, left: float, top: float, width: float) -> None:
    _add_picture(slide, _LOGO, left, top, width, "Logo der FH Technikum Wien")


def _add_slide_number(slide: Any) -> None:
    box = slide.shapes.add_textbox(
        Inches(_NUMBER_LEFT), Inches(_FOOTER_TOP + 0.12), Inches(_SLIDE_WIDTH - _NUMBER_LEFT), Inches(0.35),
    )
    p = box.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    # Feld statt fester Zahl, damit die Nummer nach dem Umsortieren in PowerPoint stimmt
    p._p.append(parse_xml(
        f'<a:fld {nsdecls("a")} id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum">'
        f'<a:rPr lang="de-DE" sz="{_FOOTER_SIZE * 100}"><a:solidFill><a:srgbClr val="{_TEXT}"/></a:solidFill>'
        f'<a:latin typeface="{_FONT}"/></a:rPr><a:t>‹Nr.›</a:t></a:fld>'
    ))


def _add_footer(slide: Any, topic: str) -> None:
    _add_rectangle(slide, 0, _FOOTER_TOP, _SLIDE_WIDTH, 0.015, _LINE)
    _add_rectangle(slide, _NUMBER_LEFT, _FOOTER_TOP + 0.07, 0.015, 0.48, _LINE)
    _add_logo(slide, 0.15, _FOOTER_TOP + 0.09, 0.8)
    box = slide.shapes.add_textbox(Inches(4.2), Inches(_FOOTER_TOP + 0.12), Inches(8.1), Inches(0.35))
    p = box.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    _add_run(p, textwrap.shorten(topic, _MAX_FOOTER_TITLE, placeholder=" …"), _FOOTER_SIZE, _TEXT)
    _add_slide_number(slide)


def build_slides_pptx(slides: list[dict], topic: str) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(_SLIDE_WIDTH)
    prs.slide_height = Inches(_SLIDE_HEIGHT)
    prs.core_properties.title = topic
    prs.core_properties.author = ""

    for slide_data in sorted(slides, key=lambda s: s.get("position", 0)):
        if slide_data.get("slide_type") == "title":
            slide = _render_title(prs, slide_data)
        elif slide_data.get("layout") == "section":
            slide = _render_section(prs, slide_data)
        else:
            slide = _render_content(prs, slide_data)
            _add_footer(slide, topic)
        if slide_data.get("notes"):
            slide.notes_slide.notes_text_frame.text = slide_data["notes"]

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()


def _render_title(prs: Any, data: dict[str, Any]) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[_LAYOUT_TITLE_SLIDE])
    title, subtitle = slide.placeholders[0], slide.placeholders[1]
    picture = _add_picture(slide, _TITLE_IMAGE, 0, 0, _SLIDE_WIDTH, "FH Technikum Wien am Abend")
    # Hinter den Text legen; die ersten zwei Elemente sind keine Formen.
    slide.shapes._spTree.insert(2, picture._element)

    left, width = 4.7, 8.2
    text = data.get("title") or ""
    _place(title, left, 4.85, width, 1.1)
    tf = title.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.BOTTOM
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _add_text(p, text, _fit_size([text], (36, 32, 28, 24, 20, 16), width - 0.2, 1.1), _WHITE, bold=True)
    for run in p.runs:
        # python-pptx kennt keine Texthervorhebung; im Schema steht sie direkt hinter der Füllung.
        run.font._element.solidFill.addnext(
            parse_xml(f'<a:highlight {nsdecls("a")}><a:srgbClr val="{_GREY}"/></a:highlight>')
        )

    bullets = [split_sub_point(bullet)[0] for bullet in data.get("bullets") or []]
    if not bullets:
        subtitle._element.getparent().remove(subtitle._element)
        return slide
    _place(subtitle, left, 6.05, width, 1.2)
    tf = subtitle.text_frame
    tf.word_wrap = True
    size = _fit_size(bullets, (20, 18, 16, 14, 12), width - 0.2, 1.1)
    for bullet in bullets:
        p = _next_paragraph(tf)
        p.alignment = PP_ALIGN.LEFT
        _add_text(p, bullet, size, _WHITE)
    return slide


def _fill_centered_title(slide: Any, text: str, top: float, height: float, sizes: tuple[int, ...]) -> None:
    title = slide.placeholders[0]
    _place(title, 1, top, _SLIDE_WIDTH - 2, height)
    tf = title.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    _add_text(p, text, _fit_size([text], sizes, _SLIDE_WIDTH - 2.2, height), _BLUE, bold=True)


def _render_section(prs: Any, data: dict[str, Any]) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[_LAYOUT_TITLE_ONLY])
    height = 2.4
    _fill_centered_title(slide, data.get("title") or "", (_SLIDE_HEIGHT - height) / 2, height, (44, 40, 36, 32, 28, 24))
    _add_logo(slide, 0.4, 5.25, 3.6)
    _add_slide_number(slide)
    return slide


def _render_discussion(prs: Any, data: dict[str, Any]) -> Any:
    slide = prs.slides.add_slide(prs.slide_layouts[_LAYOUT_TITLE_AND_CONTENT])
    lines = [line.strip() for line in (data.get("body_text") or "").strip().split("\n")]
    title_height = 0.9
    max_height = _BODY_BOTTOM - title_height - _GAP
    size = _fit_size(lines, _BODY_SIZES, _SLIDE_WIDTH - 2.2, max_height - 0.1)
    height = min(_text_height(lines, size, _SLIDE_WIDTH - 2.2) + 0.1, max_height)
    top = (_FOOTER_TOP - title_height - height) / 2
    _fill_centered_title(slide, data.get("title") or "", top, title_height, (30, 28, 26, 24, 20, 18))

    body = slide.placeholders[1]
    if not any(lines):
        body._element.getparent().remove(body._element)
        return slide
    _place(body, 1, top + title_height, _SLIDE_WIDTH - 2, height)
    tf = body.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for line in lines:
        if not line:
            # Abstand statt Leerzeile, weil leere Absätze die Schriftgröße der Vorlage behalten.
            tf.paragraphs[-1].space_after = Pt(size * _LINE_HEIGHT)
            continue
        p = _next_paragraph(tf)
        _remove_marker(p)
        p.alignment = PP_ALIGN.CENTER
        _add_text(p, line, size, _TEXT)
    return slide


def _render_content(prs: Any, data: dict[str, Any]) -> Any:
    layout = data.get("layout")
    if layout == "discussion":
        return _render_discussion(prs, data)
    bullets: list[str] = data.get("bullets") or []
    examples: list[str] = data.get("examples") or []
    body_text: str = data.get("body_text") or ""
    columns: list[dict] = data.get("columns") or []

    is_comparison = layout == "comparison" and bool(columns)
    has_rows = layout in ("objectives", "agenda", "question") and bool(bullets)
    has_body = not is_comparison and not has_rows
    slide = prs.slides.add_slide(prs.slide_layouts[_LAYOUT_TITLE_AND_CONTENT if has_body else _LAYOUT_TITLE_ONLY])
    _fill_title(slide, data.get("title") or "")

    if is_comparison:
        _add_comparison(slide, columns, _add_example_box(slide, examples))
    elif has_rows:
        top = _add_text_panel(slide, body_text, None) if body_text else _BODY_TOP
        _add_rows(slide, layout, [split_sub_point(bullet)[0] for bullet in bullets], top, _add_example_box(slide, examples))
    elif layout in ("definition", "example") and body_text:
        fill = _COLORS[0 if layout == "definition" else 1][1]
        max_height = min(_MAX_PANEL_HEIGHT, _get_height_above(bullets, examples))
        _fill_body(slide, _add_text_panel(slide, body_text, fill, max_height), "", bullets, examples)
    elif layout == "code":
        max_height = min(_MAX_CODE_HEIGHT, _get_height_above(bullets, examples))
        _fill_body(slide, _add_code(slide, body_text, max_height), "", bullets, examples)
    elif layout is None and body_text:
        # Freitextfolien zeigen keine Stichpunkte.
        _fill_body(slide, _BODY_TOP, body_text, [], examples)
    else:
        numbering = "arabicPeriod" if layout == "process" else None
        _fill_body(slide, _BODY_TOP, body_text, bullets, examples, numbering)
    return slide


def _fill_title(slide: Any, text: str) -> None:
    title = slide.placeholders[0]
    _place(title, _LEFT, _TITLE_TOP, _WIDTH, _TITLE_HEIGHT)
    tf = title.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    _add_text(p, text, _fit_size([text], (30, 28, 26, 24, 20, 18), _WIDTH - 0.2, _TITLE_HEIGHT), _TEXT, bold=True)


def _fill_body(
    slide: Any, top: float, text: str, bullets: list[str], examples: list[str], numbering: str | None = None,
) -> None:
    body = slide.placeholders[1]
    if not (text or bullets or examples):
        body._element.getparent().remove(body._element)
        return

    height = _BODY_BOTTOM - top
    _place(body, _LEFT, top, _WIDTH, height)
    tf = body.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    tf.margin_left = 0
    texts = ([text] if text else []) + bullets + [f"Bsp.: {example}" for example in examples]
    size = _fit_size(texts, _BODY_SIZES, _WIDTH - 0.5, height - 0.3)

    if text:
        for line in text.split("\n"):
            p = _next_paragraph(tf)
            _remove_marker(p)
            _add_text(p, line, size, _TEXT)
        if bullets:
            tf.paragraphs[-1].space_after = Pt(2 * _PARAGRAPH_SPACING)
    for bullet in bullets:
        bullet_text, is_sub_point = split_sub_point(bullet)
        p = _next_paragraph(tf)
        _set_marker(p, is_sub_point, numbering)
        _add_text(p, bullet_text, round(size * _SUB_POINT_SCALE) if is_sub_point else size, _TEXT)
    for i, example in enumerate(examples):
        _add_example_paragraph(tf, example, max(size - 2, _BODY_SIZES[-1]))
        if i == 0 and (text or bullets):
            tf.paragraphs[-1].space_before = Pt(_PARAGRAPH_SPACING)


# Ein Textfeld oder Code darf den Punkten darunter nicht den Platz nehmen.
def _get_height_above(bullets: list[str], examples: list[str]) -> float:
    texts = bullets + [f"Bsp.: {example}" for example in examples]
    needed = _text_height(texts, _MIN_SIZE_BELOW_PANEL, _WIDTH - 0.5) + 0.3 if texts else 0
    return max(_MIN_PANEL_HEIGHT, _BODY_BOTTOM - _BODY_TOP - _GAP - 0.5 - needed)


def _add_code(slide: Any, code: str, max_height: float) -> float:
    lines = code.strip("\n").expandtabs(4).split("\n")
    longest = max(map(len, lines))
    size = next(
        (
            size for size in _CODE_SIZES
            if longest * size * _CODE_CHAR_WIDTH / 72 <= _WIDTH - 0.6
            and len(lines) * size * _LINE_HEIGHT / 72 <= max_height - 0.4
        ),
        _CODE_SIZES[-1],
    )
    height = len(lines) * size * _LINE_HEIGHT / 72 + 0.4
    box = _add_rectangle(slide, _LEFT, _BODY_TOP, _WIDTH, height, _TEXT)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.25)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        _add_run(p, line, size, _WHITE, font=_CODE_FONT)
    return _BODY_TOP + height + _GAP


def _add_text_panel(
    slide: Any, text: str, fill: RGBColor | None, max_height: float = _MAX_PANEL_HEIGHT,
) -> float:
    lines = [line for line in text.split("\n") if line.strip()]
    padding = 0.25 if fill else 0
    width = _WIDTH - 2 * padding - 0.2
    size = _fit_size(lines, _BODY_SIZES, width, max_height)
    height = min(_text_height(lines, size, width), max_height) + 2 * padding
    box = slide.shapes.add_textbox(*(Inches(v) for v in (_LEFT, _BODY_TOP, _WIDTH, height)))
    if fill:
        box.fill.solid()
        box.fill.fore_color.rgb = fill
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(padding)
    for line in lines:
        _add_text(_next_paragraph(tf), line, size, _TEXT)
    tf.paragraphs[-1].space_after = Pt(0)
    return _BODY_TOP + height + _GAP


def _get_row_marker(layout: str, row: int) -> tuple[str, str]:
    if layout == "objectives":
        return "✓", _SYMBOL_FONT
    if layout == "question":
        return string.ascii_uppercase[row], _FONT
    return str(row + 1), _FONT


# Eine Tabelle statt einzelner Formen, damit die Zeilen beim Bearbeiten mitwachsen
def _add_rows(slide: Any, layout: str, texts: list[str], top: float, bottom: float) -> None:
    marker_width = 0.55
    text_width = _WIDTH - marker_width
    row_height = min(0.95, (bottom - top) / len(texts))
    size = min(_fit_size([text], _BODY_SIZES, text_width - 0.6, row_height - 0.05) for text in texts)
    table = slide.shapes.add_table(
        len(texts), 2, *(Inches(v) for v in (_LEFT, top, _WIDTH, row_height * len(texts))),
    ).table
    table.columns[0].width = Inches(marker_width)
    table.columns[1].width = Inches(text_width)
    for row, text in enumerate(texts):
        table.rows[row].height = Inches(row_height)
        marker, font = _get_row_marker(layout, row)
        marker_cell, text_cell = table.rows[row].cells
        for cell in (marker_cell, text_cell):
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.background()
            _set_cell_borders(cell, _ROW_LINE if row else _WHITE, _ROW_LINE)
        marker_cell.margin_left = 0
        _add_run(marker_cell.text_frame.paragraphs[0], marker, size, _BLUE, bold=True, font=font)
        _add_text(text_cell.text_frame.paragraphs[0], text, size, _TEXT)


def _add_example_box(slide: Any, examples: list[str]) -> float:
    if not examples:
        return _BODY_BOTTOM
    texts = [f"Bsp.: {example}" for example in examples]
    size = _fit_size(texts, (20, 18, 16, 14, 12), _WIDTH - 0.2, 1.0)
    height = _text_height(texts, size, _WIDTH - 0.2) + 0.1
    box = slide.shapes.add_textbox(*(Inches(v) for v in (_LEFT, _BODY_BOTTOM - height, _WIDTH, height)))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    for example in examples:
        _add_example_paragraph(tf, example, size)
    return _BODY_BOTTOM - height - _GAP


# Ersetzt die Rahmen der Tabellenvorlage: weiße Fuge zwischen den Spalten, Linie zwischen den Zeilen.
def _set_cell_borders(cell: Any, top: RGBColor, bottom: RGBColor) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = (("lnL", 3, _WHITE), ("lnR", 3, _WHITE), ("lnT", 1, top), ("lnB", 1, bottom))
    # Im Schema stehen die Linien vor der Füllung der Zelle.
    for i, (tag, width, color) in enumerate(borders):
        tc_pr.insert(i, parse_xml(
            f'<a:{tag} {nsdecls("a")} w="{Pt(width)}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:{tag}>'
        ))


# Eine Tabelle, weil der n-te Punkt jeder Spalte dasselbe Kriterium behandelt
def _add_comparison(slide: Any, columns: list[dict], bottom: float) -> None:
    headings = [column.get("heading") or "" for column in columns]
    points = [column.get("points") or [] for column in columns]
    row_count = max(len(column_points) for column_points in points)
    header_height = 0.75
    row_height = min(0.9, (bottom - _BODY_TOP - header_height) / max(row_count, 1))
    cell_width = _WIDTH / len(columns)
    cells = [point for column_points in points for point in column_points]
    sizes = (22, 20, 18, 16, 14, 12)
    size = min((_fit_size([cell], sizes, cell_width - 0.5, row_height) for cell in cells), default=18)
    heading_size = min(_fit_size([heading], sizes, cell_width - 0.5, header_height) for heading in headings)

    table = slide.shapes.add_table(
        row_count + 1, len(columns), Inches(_LEFT), Inches(_BODY_TOP), Inches(_WIDTH),
        Inches(header_height + row_count * row_height),
    ).table
    table.rows[0].height = Inches(header_height)
    for row in range(1, row_count + 1):
        table.rows[row].height = Inches(row_height)

    for c, heading in enumerate(headings):
        head_color, row_color = _COLORS[c % len(_COLORS)]
        for r in range(row_count + 1):
            cell = table.cell(r, c)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Inches(0.25)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_color if r else head_color
            line = _ROW_LINE if r else head_color
            _set_cell_borders(cell, line, line)
            p = cell.text_frame.paragraphs[0]
            if r == 0:
                _add_text(p, heading, heading_size, _WHITE, bold=True)
            else:
                _add_text(p, points[c][r - 1] if r <= len(points[c]) else "", size, _TEXT)
