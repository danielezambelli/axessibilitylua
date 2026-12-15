#!/usr/bin/python3
# -*- coding: utf-8 -*-
#-------------------------------python-------------convert_math_env.py--#
#                                                                       #
#    Convert math env from $$...$$ and $...$ to \[...\] and \(...\)     #
#                                                                       #
# Created on 2019 / 06 / 16
# Rewritten on 2026 / 12 / 15 (scanner instead of regular expressions)
#
# @author: Daniele Zambelli <daniele.zambelli@gmail.com>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License version 3 as
# published by the Free Software Foundation
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#

"""Convert $$...$$ and $...$ to \\[...\\] and \\(...\\) in LaTeX files.

The text is scanned once, so the conversion leaves alone:
  - escaped dollars (\\$) and every other control symbol (\\\\, \\%, ...);
  - comments (a % up to the end of the line);
  - verbatim-like environments and \\verb;
  - the inside of formulas already written with \\(...\\), \\[...\\] or
    with an amsmath environment (equation, align, ...);
  - the TikZ calc expressions, such as ($(a)!0.5!(b)$): inside a
    tikzpicture every ($...$) is kept; elsewhere it is kept when it looks
    like a coordinate computation.
A dollar that has no partner before the end of the paragraph is reported
and left unchanged.

Usage: convert_math_env.py [-n] [-d] [-b] [-a] [-t] [file.tex ...]
Without files it converts every .tex file below the current directory.
Files rejected by is_excluded() (see below) are skipped, also when they are
named on the command line; -a converts them anyway.
  -n  only report what would change (dry run)
  -d  print the differences
  -b  keep the original of each changed file as file.tex.bak
  -a  ignore the file filter and convert every file
  -t  run the self test
"""
import argparse
import difflib
import os
import re
import sys

VERBATIM_ENVS = {"verbatim", "verbatim*", "Verbatim", "Verbatim*",
                 "BVerbatim", "LVerbatim", "lstlisting", "minted",
                 "comment", "Piton", "piton"}
MATH_ENV = re.compile(r"(?:equation|align|alignat|xalignat|xxalignat|"
                      r"flalign|gather|multline|eqnarray|displaymath|"
                      r"math)\*?$")
BEGIN = re.compile(r"\\begin\{([A-Za-z*]+)\}")
BLANK_LINE = re.compile(r"\n[ \t]*\n")
LETTERS = re.compile(r"\\[A-Za-z]+")
# Body of a TikZ calc expression found outside a tikzpicture: it starts
# with a coordinate (possibly after a factor) and combines coordinates.
CALC_BODY = re.compile(r"^[\s\d.+\-*]*\(.*(?:!|\|-|-\||\)\s*[+\-]|[+\-]\s*\()",
                       re.S)


#---------------------------------------------------------------------
# File filter: edit this part to choose the files that are NOT converted.
#---------------------------------------------------------------------
EXCLUDED_SUFFIXES = ("_grafici.tex",)


def is_excluded(path):
    """True if the file at `path` must not be converted.

    Edit the body to change the rule; `path` is the path as found or
    as given on the command line. Examples:
        name = os.path.basename(path)
        return name.endswith(EXCLUDED_SUFFIXES)           # by suffix
        return name.startswith("fig_")                    # by prefix
        return "grafici" in path.split(os.sep)            # by directory
        return re.search(r"_(grafici|tikz)\\.tex$", name)   # by pattern
    >>> is_excluded("cap1/esercizi_grafici.tex")
    True
    >>> is_excluded("cap1/esercizi.tex")
    False
    """
    name = os.path.basename(path)
    return name.endswith(EXCLUDED_SUFFIXES)


def find_close(text, j, delim):
    """Index of the first `delim` at or after j, or None.

    Escapes and comments are skipped; a blank line ends the search,
    since math in `$` cannot contain a paragraph break.
    """
    n = len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "%":
            j = text.find("\n", j)
            if j < 0:
                return None
            continue
        if c == "\n" and BLANK_LINE.match(text, j):
            return None
        if text.startswith(delim, j):
            return j
        j += 1
    return None


def is_calc(body, in_tikz):
    """True if `body` is the inside of a TikZ calc expression."""
    return in_tikz or CALC_BODY.match(body) is not None


def convert(text):
    """Return (converted text, list of notes).

    The notes tell about unpaired dollars and about calc expressions that
    were kept.
    """
    out = []
    notes = []
    n = len(text)
    i = 0
    in_tikz = False

    def line(k):
        return text.count("\n", 0, k) + 1

    def copy_through(start, end_marker, from_pos):
        """Copy text[start:] up to and including end_marker."""
        k = text.find(end_marker, from_pos)
        if k < 0:
            return None
        return k + len(end_marker)

    while i < n:
        c = text[i]
        if c == "%":
            k = text.find("\n", i)
            k = n if k < 0 else k
            out.append(text[i:k])
            i = k
        elif c == "\\":
            m = BEGIN.match(text, i)
            word = LETTERS.match(text, i)
            nxt = text[i + 1:i + 2]
            if m:
                name = m.group(1)
                if name == "tikzpicture":
                    in_tikz = True
                if name in VERBATIM_ENVS or MATH_ENV.match(name):
                    k = copy_through(i, "\\end{%s}" % name, m.end())
                    if k is not None:
                        out.append(text[i:k])
                        i = k
                        continue
                    notes.append("line %d: \\begin{%s} without \\end"
                                 % (line(i), name))
                out.append(m.group(0))
                i = m.end()
            elif text.startswith("\\end{tikzpicture}", i):
                in_tikz = False
                out.append("\\end{tikzpicture}")
                i += len("\\end{tikzpicture}")
            elif word and word.group(0) in ("\\verb",):
                k = i + len("\\verb")
                if text[k:k + 1] == "*":
                    k += 1
                delim = text[k:k + 1]
                e = text.find(delim, k + 1) if delim else -1
                k = e + 1 if e >= 0 else k
                out.append(text[i:k])
                i = k
            elif nxt in ("(", "["):
                close = "\\)" if nxt == "(" else "\\]"
                k = copy_through(i, close, i + 2)
                if k is None:
                    out.append(text[i:i + 2])
                    i += 2
                else:
                    out.append(text[i:k])
                    i = k
            elif word:
                out.append(word.group(0))
                i = word.end()
            else:
                out.append(text[i:i + 2])
                i += 2
        elif c == "$":
            display = text.startswith("$$", i)
            delim = "$$" if display else "$"
            start = i + len(delim)
            close = find_close(text, start, delim)
            if close is None:
                notes.append("line %d: unpaired %s, left unchanged"
                             % (line(i), delim))
                out.append(delim)
                i = start
                continue
            body = text[start:close]
            after = text[close + len(delim):close + len(delim) + 1]
            if (not display and text[i - 1:i] == "(" and after == ")"
                    and is_calc(body, in_tikz)):
                notes.append("line %d: calc expression kept: ($%s$)"
                             % (line(i), body.strip()))
                out.append(text[i:close + 1])
            elif display:
                out.append("\\[" + body + "\\]")
            else:
                out.append("\\(" + body + "\\)")
            i = close + len(delim)
        else:
            k = i + 1
            while k < n and text[k] not in "%\\$":
                k += 1
            out.append(text[i:k])
            i = k
    return "".join(out), notes


def translate(input_text):
    r"""translate:
"$$<formula>$$"  ---->  "\[<formula>\]"
"$<formula>$"  ---->  "\(<formula>\)"
>>> print(translate(r'$$<formula>$$'))
\[<formula>\]
>>> print(translate(r'$<formula>$'))
\(<formula>\)
>>> print(translate(r'$$a^2=b^2+c^2$$'))
\[a^2=b^2+c^2\]
>>> print(translate(r'$\frac{3+x}{x}$'))
\(\frac{3+x}{x}\)
>>> print(translate(r'''$$
... a^2=b^2+c^2
... $$'''))
\[
a^2=b^2+c^2
\]
>>> print(translate(r'primo:~$2$; secondo: $5$; terzo:~$7$'))
primo:~\(2\); secondo: \(5\); terzo:~\(7\)
>>> print(translate(r'dollaro: \$ espressione senza dollaro:~$3^2+4^2=5^2$'))
dollaro: \$ espressione senza dollaro:~\(3^2+4^2=5^2\)
>>> print(translate(r'''dollaro: \$, espressione senza \$:
... $$a^2=b^2+c^2$$'''))
dollaro: \$, espressione senza \$:
\[a^2=b^2+c^2\]
>>> print(translate(r'''dollaro: \$, espressione con \$:
... $$a^2=\$b^2+c^2$$'''))
dollaro: \$, espressione con \$:
\[a^2=\$b^2+c^2\]
>>> print(translate(r'dollaro: \$ espressione con dollaro:~$3^2+4^2=\$5^2$'))
dollaro: \$ espressione con dollaro:~\(3^2+4^2=\$5^2\)
>>> print(translate(r'$(-1;1;-1)$, $(1;-1;-1)$, \protect\\$(-1;-1;-1)$'))
\((-1;1;-1)\), \((1;-1;-1)\), \protect\\\((-1;-1;-1)\)
>>> print(translate('costa 5\\$ % e questo $ e` un commento\n$x$'))
costa 5\$ % e questo $ e` un commento
\(x\)
>>> print(translate(r'\verb|$x$| e \(a $b$\) e $c$'))
\verb|$x$| e \(a $b$\) e \(c\)
>>> print(translate('\\begin{verbatim}\n$x$\n\\end{verbatim}\n$y$'))
\begin{verbatim}
$x$
\end{verbatim}
\(y\)
>>> print(translate(r'\begin{align*} a &= \text{se $x$} \end{align*} $y$'))
\begin{align*} a &= \text{se $x$} \end{align*} \(y\)
>>> print(translate(r'\node at ($(A)!0.5!(B)$) {$x^2$};'))
\node at ($(A)!0.5!(B)$) {\(x^2\)};
>>> print(translate(r'\begin{tikzpicture}\draw ($(a)$) -- ($ (b) + (1,0) $);\end{tikzpicture} ($x$)'))
\begin{tikzpicture}\draw ($(a)$) -- ($ (b) + (1,0) $);\end{tikzpicture} (\(x\))
>>> print(translate('un dollaro $ solo\n\nnuovo paragrafo $x$'))
un dollaro $ solo
<BLANKLINE>
nuovo paragrafo \(x\)
"""
    return convert(input_text)[0]


def tex_files(root="."):
    """The .tex files below root, without hidden and build directories."""
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns
                  if not d.startswith(".") and not d.startswith("_build")]
        for f in sorted(fns):
            if f.endswith(".tex"):
                yield os.path.join(dp, f)


def translatefile(nfile, dry_run=False, show_diff=False, backup=False):
    """Convert nfile; return the number of notes. Only changed files are
    rewritten."""
    with open(nfile, encoding="utf-8", newline="") as f:
        old = f.read()
    new, notes = convert(old)
    for note in notes:
        print("  %s: %s" % (nfile, note))
    if new == old:
        return len(notes)
    print(nfile + (" (would change)" if dry_run else ""))
    if show_diff:
        sys.stdout.writelines(difflib.unified_diff(
            old.splitlines(True), new.splitlines(True),
            nfile, nfile + " (converted)"))
    if not dry_run:
        if backup:
            with open(nfile + ".bak", "w", encoding="utf-8",
                      newline="") as f:
                f.write(old)
        with open(nfile, "w", encoding="utf-8", newline="") as f:
            f.write(new)
    return len(notes)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*",
                    help="the .tex files (default: all below '.')")
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="do not write anything")
    ap.add_argument("-d", "--diff", action="store_true",
                    help="print the differences")
    ap.add_argument("-b", "--backup", action="store_true",
                    help="keep file.tex.bak")
    ap.add_argument("-a", "--all", action="store_true",
                    help="ignore the file filter")
    ap.add_argument("-t", "--test", action="store_true",
                    help="run the self test")
    args = ap.parse_args(argv)
    if args.test:
        import doctest
        return 0 if doctest.testmod(
            optionflags=doctest.NORMALIZE_WHITESPACE).failed == 0 else 1
    for filename in args.files or tex_files():
        if not args.all and is_excluded(filename):
            print("%s (excluded by the file filter)" % filename)
            continue
        translatefile(filename, args.dry_run, args.diff, args.backup)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
