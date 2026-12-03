#!/usr/bin/env python3
"""Typeset submission/response_to_reviewers.md as a PDF.

Handles the subset of Markdown the letter uses: headings, paragraphs, block
quotes, bullet and numbered lists, pipe tables, horizontal rules, bold, italic
and inline code.

Usage:  python results/revision/make_letter.py [output_directory]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(REPO, "submission", "response_to_reviewers.md")
NAME = "response_to_reviewers"

UNICODE = {
    "§": r"\S{}", "×": r"\ensuremath{\times}", "ö": r"\"o", "α": r"\ensuremath{\alpha}",
    "β": r"\ensuremath{\beta}", "–": "--", "—": "---", "→": r"\ensuremath{\rightarrow}",
    "↔": r"\ensuremath{\leftrightarrow}", "−": r"\ensuremath{-}", "≤": r"\ensuremath{\le}",
    "≥": r"\ensuremath{\ge}",
}
SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
           "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
           "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}"}


def escape(text):
    text = re.sub(r"10\^(\d+)", "10\x00\\1\x00", text)
    text = re.sub(r"\bc_([wb])\b", "c\x05\\1\x05", text)   # the paper's c_w, c_b
    out = "".join(UNICODE.get(c) or SPECIAL.get(c) or c for c in text)
    out = re.sub("\x05([wb])\x05", r"\\textsubscript{\1}", out)
    return re.sub("\x00(\\d+)\x00", r"\\textsuperscript{\1}", out)


def inline(text):
    """Bold, italic, code and quotes within one block of text."""
    codes = []

    def keep(m):
        codes.append(r"\texttt{%s}" % escape(m.group(1)))
        return "\x01%d\x01" % (len(codes) - 1)

    text = re.sub(r"`([^`]*)`", keep, text)
    text = re.sub(r'(^|[\s(\[])"', "\\1\x02", text)
    text = text.replace('"', "\x03")
    text = escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text, flags=re.S)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<![\s*])\*(?![\w*])", r"\\emph{\1}", text, flags=re.S)
    text = text.replace("\x02", "``").replace("\x03", "''")
    return re.sub("\x01(\\d+)\x01", lambda m: codes[int(m.group(1))], text)


ITEM = re.compile(r"^(-|\d+\.) +(.*)$")


def blocks(lines):
    """Convert a list of Markdown lines to a list of LaTeX chunks."""
    out, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = re.match(r"^(#{1,3}) +(.*)$", line)
        if m:
            cmd = {1: "section", 2: "subsection", 3: "subsubsection"}[len(m.group(1))]
            out.append("\\%s*{%s}" % (cmd, inline(m.group(2))))
            i += 1
            continue
        if line.strip() == "---":
            out.append(r"\medskip\hrule\medskip")
            i += 1
            continue
        if line.startswith(">"):
            quote = []
            while i < n and lines[i].startswith(">"):
                quote.append(lines[i][1:].strip())
                i += 1
            out.append("\\begin{quote}\\itshape\\color{quotegray}\n%s\n\\end{quote}" % inline(" ".join(quote)))
            continue
        if line.startswith("|"):
            rows = []
            while i < n and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            cols = len(rows[0])
            spec = "".join([r">{\raggedright\arraybackslash}X"] * cols) if cols == 2 else \
                r">{\raggedright\arraybackslash}X" + "r" * (cols - 1)
            body = [" & ".join(inline(c) for c in rows[0]) + r" \\ \midrule"]
            body += [" & ".join(inline(c) for c in r) + r" \\" for r in rows[1:]]
            out.append("\\begin{center}\\small\n\\begin{tabularx}{\\linewidth}{%s}\n\\toprule\n%s\n"
                       "\\bottomrule\n\\end{tabularx}\n\\end{center}" % (spec, "\n".join(body)))
            continue
        m = ITEM.match(line)
        if m:
            env = "itemize" if m.group(1) == "-" else "enumerate"
            items = []
            while i < n:
                m = ITEM.match(lines[i])
                if m:
                    items.append([m.group(2)])
                    i += 1
                elif lines[i].startswith("  ") and lines[i].strip():
                    items[-1].append(lines[i].strip())
                    i += 1
                elif not lines[i].strip() and i + 1 < n and ITEM.match(lines[i + 1]):
                    i += 1
                else:
                    break
            out.append("\\begin{%s}\n%s\n\\end{%s}" % (
                env, "\n".join("\\item " + inline(" ".join(t)) for t in items), env))
            continue
        para = []
        while i < n and lines[i].strip() and not re.match(r"^(#|>|\||- |\d+\. |---$)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        if not para:  # a wrapped line that merely looks like a marker
            para, i = [lines[i].strip()], i + 1
        text = " ".join(para)
        # the two places where the source line break is meant to be kept
        if para[0] == "Sincerely,":
            text = "Sincerely,\x04" + " ".join(para[1:])
        if para[0].startswith("**Manuscript"):
            text = " ".join(para[:-1]) + "\x04" + para[-1]
        out.append(inline(text).replace("\x04", "\\\\\n"))
    return out


PREAMBLE = r"""\documentclass[11pt]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage[margin=1in]{geometry}
\usepackage{times,booktabs,tabularx,xcolor,enumitem,microtype}
\usepackage[hidelinks]{hyperref}
\definecolor{quotegray}{gray}{0.30}
\setlength{\parindent}{0pt}
\setlength{\parskip}{6pt}
\emergencystretch=2em
\begin{document}
"""


def to_latex(markdown):
    return PREAMBLE + "\n\n".join(blocks(markdown.split("\n"))) + "\n\\end{document}\n"


def build(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, NAME + ".tex"), "w") as f:
            f.write(to_latex(open(SRC).read()))
        for _ in range(2):
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", NAME + ".tex"],
                               cwd=tmp, capture_output=True, text=True, errors="replace")
            if r.returncode != 0:
                raise RuntimeError(r.stdout[-3000:])
        for line in r.stdout.splitlines():
            if "Overfull" in line:
                print(line)
        shutil.copy(os.path.join(tmp, NAME + ".pdf"), out_dir)
    return os.path.join(out_dir, NAME + ".pdf")


if __name__ == "__main__":
    print("wrote", build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "submission", "upload")))
