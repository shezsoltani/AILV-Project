"""Formeln im Folientext erkennen und LaTeX aus KI-Antworten lesen."""

import json

import pytest

from app.core.exceptions import LLMJSONError
from app.services.json_utils import parse_json_with_formulas
from app.services.slide_text import count_characters, count_words, split_formulas


def test_formula_is_separated_from_text():
    assert split_formulas("Es gilt $E = mc^2$ immer") == [("Es gilt ", False), ("E = mc^2", True), (" immer", False)]


@pytest.mark.parametrize("formula", ["x", "5", "O(n)", "2x + 3 = 7", r"0{,}01 \cdot 0{,}99"])
def test_short_and_numeric_formulas_are_recognised(formula):
    assert split_formulas(f"${formula}$") == [(formula, True)]


@pytest.mark.parametrize("text", [
    "Karten kosten $20 und $30", "Der Preis steigt von $20-$30", "Von $10 bis US$ 20", "Ein Dollar: $", "$ x $", "$a\nb$",
])
def test_money_and_single_dollar_signs_are_text(text):
    assert split_formulas(text) == [(text, False)]


def test_formula_counts_as_three_words():
    assert count_words(r"Ergebnis: $\frac{a + b}{c + d} = e + f + g$") == 4


@pytest.mark.parametrize("latex", [
    r"\frac{a}{b}", r"\times \beta \rho \text{Zeit}", r"\sum \mid \cdot \alpha", r"\nu \neq \nabla", r"\upsilon",
])
def test_single_backslashes_in_formulas_are_repaired(latex):
    assert parse_json_with_formulas('[{"title": "$' + latex + '$"}]') == [{"title": f"${latex}$"}]


def test_correct_json_stays_unchanged():
    slides = [{"body_text": 'def f():\n\treturn "a\\nb"', "bullets": [r"$\frac{a}{b}$ und $\nu$", "50 °C", "C:\\temp"]}]
    assert parse_json_with_formulas(json.dumps(slides)) == slides
    assert parse_json_with_formulas(json.dumps(slides, ensure_ascii=False)) == slides


def test_line_break_between_dollar_signs_in_code_is_kept():
    slides = [{"body_text": "echo $HOME\nneu=$PATH"}]
    assert parse_json_with_formulas(json.dumps(slides)) == slides


def test_broken_json_is_still_an_error():
    with pytest.raises(LLMJSONError):
        parse_json_with_formulas('[{"title": ')


@pytest.mark.parametrize("text", [r"\frac{P(A \cap B)}{P(B)}", r"P(A) \cdot P(B)", r"\begin{pmatrix} a \\ b \end{pmatrix}"])
def test_formula_without_dollar_signs_is_recognised(text):
    assert split_formulas(text) == [(text, True)]


@pytest.mark.parametrize("text", [r"C:\log\in", r"\d+\w", r"Der Befehl \frac setzt einen Bruch"])
def test_text_with_backslash_is_no_formula(text):
    assert split_formulas(text) == [(text, False)]


def test_long_latex_counts_as_few_characters():
    assert count_characters(r"Es gilt $\frac{a}{b} = \frac{c}{d}$") == len("Es gilt  x x x ")
