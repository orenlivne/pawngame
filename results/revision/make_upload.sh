#!/bin/bash
# Assemble submission/upload/: the files to load into ScholarOne for the revision.
set -e
cd "$(dirname "$0")/../.."
S=submission; U=$S/upload
python3 results/revision/make_tables.py > /dev/null
(cd $S && for f in pawngame_sage pawngame_sage_marked; do
   for i in 1 2 3; do pdflatex -interaction=nonstopmode -halt-on-error $f.tex > /dev/null; done; done)
mkdir -p $U/latex_source
rm -f $U/latex_source/* $U/latex_source.zip
cp $S/pawngame_sage.pdf $S/pawngame_sage_marked.pdf $U/
[ -f $S/response_to_reviewers.md ] && python3 results/revision/make_letter.py $U
cp $S/pawngame_sage.tex $S/sagej.cls $S/mslapa.sty $U/latex_source/
for f in $(grep -o 'diag-[a-z0-9-]*\.pdf' $S/pawngame_sage.tex | sort -u); do cp $S/$f $U/latex_source/; done
# the source must compile on its own, in an empty directory
T=$(mktemp -d); cp $U/latex_source/* "$T"/
(cd "$T" && for i in 1 2 3; do pdflatex -interaction=nonstopmode -halt-on-error pawngame_sage.tex > /dev/null; done
 ! grep -E "undefined|Citation .* undefined" pawngame_sage.log)
echo "standalone compile: OK ($(pdfinfo "$T"/pawngame_sage.pdf | awk '/Pages/{print $2}') pages)"
rm -rf "$T"
(cd $U/latex_source && zip -q ../latex_source.zip *)
python3 - <<'PY'
import re, subprocess
t = open('submission/pawngame_sage.tex').read()
a = t[t.index(r'\begin{abstract}'):t.index(r'\end{abstract}')]
a = re.sub(r'\\(begin|end)\{abstract\}|\\revstart|\\revend', '', a)
for k, v in re.findall(r'\\newcommand\{\\(ABS\w+)\}\{(.*)\}', t):
    a = a.replace('\\%s{}' % k, v).replace('\\%s' % k, v)
a = a.replace(r'$8\times 8$', '8 x 8').replace(r'$2.5\times10^{12}$', '2.5 x 10^12')
a = a.replace(r'\le', '<=').replace(r'\dots', '...').replace('--', '-')
a = ' '.join(re.sub(r'[$\\{}]', '', a).split()).replace('<= ', '<=')
open('submission/upload/form_fields.txt', 'w').write("""TITLE
Exact Solution of the Pawn Game for up to Eight Pawns per Side

RUNNING HEAD
Livne

ABSTRACT (%d words)
%s

KEYWORDS
pawn game; solved games; game complexity; passed-pawn race; en passant; alpha-beta search; transposition table; chess endgames

AUTHOR (corresponding, sole)
Oren Livne
Pine Birch Analytics, LLC, Penn Valley, PA, USA
528 Sprague Rd, Penn Valley, PA 19072-1235, USA
ORCID 0000-0001-6700-483X

DECLARATION OF CONFLICTING INTERESTS
The author declares no potential conflicts of interest with respect to the research, authorship, and/or publication of this article.

FUNDING
The author received no financial support for the research, authorship, and/or publication of this article.

DATA AVAILABILITY
The solver, the reference implementation, the raw result files and the manuscript source are openly available at https://github.com/orenlivne/pawngame
""" % (len(a.split()), a))
PY
