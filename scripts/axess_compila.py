#!/usr/bin/env python3
#-------------------------------python-------------axess_compila.py--#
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
"""Compile every .tex file of the current directory with lualatex.

For each `name.tex` it writes:
  name.pdf            the PDF;
  name.txt            text extracted with `pdftotext -raw` (PDF stream order;
                      it breaks lines after tall formulas, which is normal);
  name-formulas.txt   the ActualText strings stored in the PDF, one per line:
                      the real content of the formulas, without the
                      approximations of pdftotext.

Temporary files go to `_build_name`; if every compilation succeeds they are
deleted, otherwise the program stops at the first error and keeps them.

The package is searched in the current directory, then in the parent
directory of this script (so the tests run from the source tree); if it is
in neither, the installed one is used.

--check   compare name-formulas.txt with expected/name-formulas.txt
--update  write expected/name-formulas.txt from the current result

Usage: axess_compila.py [--passes N] [--check | --update] [file.tex ...]
"""
from __future__ import annotations

import argparse
import difflib
import os
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

STY = "axessibilitylua.sty"
EXPECTED = Path("expected")


def is_document(tex: Path) -> bool:
    """True if the file looks like a document that compiles on its own."""
    text = tex.read_text(encoding="utf-8", errors="ignore")
    return re.search(r"^\s*\\documentclass", text, re.M) is not None


def package_dir() -> Path | None:
    """Directory containing the package source, if not installed."""
    for d in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if (d / STY).exists():
            return d
    return None


def environment() -> dict:
    """Environment with TEXINPUTS and LUAINPUTS pointing at the package."""
    env = os.environ.copy()
    d = package_dir()
    if d is not None:
        for var in ("TEXINPUTS", "LUAINPUTS"):
            env[var] = f"{d}{os.pathsep}{env.get(var, '')}"
            if not env[var].endswith(os.pathsep):
                env[var] += os.pathsep
    return env


def actual_texts(pdf: Path) -> list[str]:
    """The ActualText strings stored in the PDF, in file order."""
    data = pdf.read_bytes()
    texts = []
    # `(?<!end)` avoids matching the "stream" inside "endstream"; only the
    # final newline before "endstream" is the end-of-line marker, any other
    # byte (even \r) may belong to the compressed data.
    for m in re.finditer(rb"(?<!end)stream\r?\n(.*?)endstream", data, re.S):
        try:
            content = zlib.decompressobj().decompress(m.group(1))
        except zlib.error:
            continue
        for h in re.findall(rb"/ActualText<([0-9A-F]+)>", content):
            texts.append(bytes.fromhex(h.decode())
                         .decode("utf-16-be").lstrip("\ufeff"))
    return texts


def extract_text(pdf: Path) -> Path:
    """Write name-formulas.txt and name.txt; return the first one."""
    formulas = pdf.with_name(f"{pdf.stem}-formulas.txt")
    formulas.write_text("\n".join(actual_texts(pdf)) + "\n", encoding="utf-8")
    if shutil.which("pdftotext") is None:
        print("  (pdftotext not found: skipping the .txt file)")
        return formulas
    r = subprocess.run(["pdftotext", "-raw", "-enc", "UTF-8", str(pdf),
                        str(pdf.with_suffix(".txt"))],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, errors="replace")
    if r.returncode != 0:
        print(f"  Warning: pdftotext failed:\n{r.stdout}")
    return formulas


def compile_tex(tex: Path, passes: int) -> tuple[Path, Path] | None:
    """Compile; return (temporary dir, formulas file), or None on failure."""
    build = Path(f"_build_{tex.stem}")
    build.mkdir(exist_ok=True)
    cmd = ["lualatex", "-interaction=nonstopmode", "-halt-on-error",
           "-file-line-error", f"-output-directory={build}", tex.name]
    env = environment()
    for n in range(1, passes + 1):
        print(f"  lualatex: pass {n}/{passes} ...", flush=True)
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace")
        if r.returncode != 0:
            print(f"\nERROR compiling {tex.name}.")
            print("--- last lines of the output ---")
            print("\n".join(r.stdout.splitlines()[-25:]))
            print(f"Full log and temporary files in: {build}/")
            return None
    pdf = build / f"{tex.stem}.pdf"
    if not pdf.exists():
        print(f"ERROR: {pdf} was not produced.")
        return None
    shutil.move(str(pdf), pdf.name)
    return build, extract_text(Path(pdf.name))


def check(formulas: Path, update: bool) -> bool:
    """Compare with (or update) the expected formulas; True if they agree."""
    expected = EXPECTED / formulas.name
    if update:
        EXPECTED.mkdir(exist_ok=True)
        shutil.copyfile(formulas, expected)
        print(f"  updated {expected}")
        return True
    if not expected.exists():
        print(f"  no {expected}: nothing to compare")
        return True
    old = expected.read_text(encoding="utf-8").splitlines()
    new = formulas.read_text(encoding="utf-8").splitlines()
    if old == new:
        print("  formulas: OK")
        return True
    print(f"  formulas DIFFER from {expected}:")
    for line in difflib.unified_diff(old, new, "expected", "current",
                                     lineterm="", n=0):
        print("   ", line)
    return False


def main() -> int:
    if shutil.which("lualatex") is None:
        print("lualatex not found.")
        return 1
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="the .tex files (default: all)")
    ap.add_argument("-p", "--passes", type=int, default=2,
                    help="passes per file (default 2)")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true",
                       help="compare with expected/name-formulas.txt")
    group.add_argument("--update", action="store_true",
                       help="rewrite expected/name-formulas.txt")
    args = ap.parse_args()

    paths = [Path(f) for f in args.files] or sorted(Path(".").glob("*.tex"))
    docs = []
    for t in paths:
        if is_document(t):
            docs.append(t)
        else:
            print(f"Skipping {t.name}: no \\documentclass.")
    if not docs:
        print("No .tex file to compile.")
        return 1

    temporary = []
    differences = []
    for tex in docs:
        print(f"== {tex.name}")
        result = compile_tex(tex, args.passes)
        if result is None:
            return 1
        build, formulas = result
        temporary.append(build)
        if (args.check or args.update) and not check(formulas, args.update):
            differences.append(tex.name)

    for b in temporary:
        shutil.rmtree(b, ignore_errors=True)
    print("\nDone. Temporary files deleted.")
    if differences:
        print("Differences in: " + ", ".join(differences))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
