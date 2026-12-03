"""Unit tests for the reply-letter typesetter (make_letter.py)."""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_letter as ml  # noqa: E402


def test_escape_specials_unicode_and_powers():
    assert ml.escape("50% & a_b") == r"50\% \& a\_b"
    assert ml.escape("n ≤ 5") == r"n \ensuremath{\le} 5"
    assert ml.escape("10^12 positions") == r"10\textsuperscript{12} positions"
    assert ml.escape("b < c_w") == r"b \textless{} c\textsubscript{w}"


def test_inline_bold_italic_code_and_quotes():
    t = ml.inline('**Reply.** the *new* file `a_b.pdf` says "yes"')
    assert r"\textbf{Reply.}" in t and r"\emph{new}" in t
    assert r"\texttt{a\_b.pdf}" in t and "``yes''" in t


def test_blocks_headings_quote_lists_and_table():
    md = ["## Reviewer 1", "", "> quoted", "> text", "", "- one", "  more", "", "- two",
          "", "| A | B |", "|---|---|", "| 1 | 2 |"]
    out = ml.blocks(md)
    assert out[0] == r"\subsection*{Reviewer 1}"
    assert "quoted text" in out[1] and r"\begin{quote}" in out[1]
    assert out[2].count(r"\item") == 2 and "one more" in out[2]
    assert "1 & 2" in out[3] and r"\midrule" in out[3]


def test_signature_keeps_its_line_break():
    assert ml.blocks(["Sincerely,", "Oren Livne"]) == ["Sincerely,\\\\\nOren Livne"]


# the reply letter quotes the reviewers and is not kept on the public main branch
needs_letter = pytest.mark.skipif(not os.path.exists(ml.SRC), reason="reply letter not in this checkout")


@needs_letter
def test_letter_is_addressed_to_the_editor_only():
    text = open(ml.SRC).read()
    assert "\nDear Dr. Winands,\n" in text and "Hartisch" not in text


@needs_letter
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_letter_builds(tmp_path):
    pdf = ml.build(str(tmp_path))
    assert os.path.getsize(pdf) > 30000
