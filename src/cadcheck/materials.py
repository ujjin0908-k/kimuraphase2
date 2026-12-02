"""Material per part number from Kimura's instruction-sheet PDFs, run locally (no cloud).

  cadcheck materials --pdf <sheets.pdf or folder> --cad-dir <CAD> [--write]

Reads the PDF text layer page by page (pypdf), finds part numbers that have a CAD file and JIS material
codes on the same page (S45C, SS400, SCM435, SUS304, A5052, C3604, FC250 ...), and maps them to a density
class. Prints anonymous totals only. --write saves <CAD>/materials.csv (part numbers: stays local), which
weights / riskmap / bench / station then use instead of assuming steel.
A scanned PDF has no text layer: then it says so (the Phase 1 OCR would be needed).
"""
from __future__ import annotations

import csv
import glob
import os
import re
from collections import Counter, defaultdict

CODE = re.compile(r"(?<![A-Z0-9])(SUS\s?\d{3}[A-Z]?\d?|SCM\s?\d{3}|SNCM\s?\d{3}|SS\s?\d{3}|S\s?\d{2}C(?:K)?|SPC[CDE]|SPH[CD]|SK[S]?\d{1,2}|SKD\s?\d{1,2}|SUJ\s?\d|FCD?\s?\d{3}|A\s?\d{4}|C\s?\d{4}|STKM\s?\d{2}[A-C]?)(?![0-9])")
CLASS = [("stainless", r"^SUS"), ("cast_iron", r"^FC"), ("aluminium", r"^A\d{4}$"), ("brass", r"^C[2-4]\d{3}$"),
         ("steel", r"^(SCM|SNCM|SS|S\d{2}C|SPC|SPH|SK|SUJ|STKM)")]


def classify(code: str) -> str | None:
    c = code.replace(" ", "")
    for name, pat in CLASS:
        if re.match(pat, c):
            return name
    return None


def pages(path: str):
    from pypdf import PdfReader
    files = sorted(glob.glob(os.path.join(path, "*.pdf"))) if os.path.isdir(path) else [path]
    for f in files:
        for p in PdfReader(f).pages:
            yield p.extract_text() or ""


def main(pdf: str, cad_dir: str, write: bool = False):
    parts = sorted({os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(cad_dir, "*"))
                    if os.path.splitext(p)[1].lower() in (".step", ".stp", ".stl")})
    norm = {re.sub(r"[\s\-_]", "", p).upper(): p for p in parts}
    seen: dict[str, Counter] = defaultdict(Counter)
    n = text = 0
    unknown = Counter()
    for t in pages(pdf):
        n += 1
        if len(t.strip()) < 20:
            continue
        text += 1
        flat = re.sub(r"[\s\-_]", "", t).upper()
        here = [p for k, p in norm.items() if k and k in flat]
        codes = [m.group(1) for m in CODE.finditer(t.upper())]
        classes = [c for c in (classify(x) for x in codes) if c]
        unknown.update(x for x in codes if not classify(x))
        if len(here) == 1 and classes:
            seen[here[0]].update(classes)
    print(f"{n} pages read, {text} with a text layer" + ("" if text else ": scanned PDF, needs OCR (Phase 1)"))
    found = {p: c.most_common(1)[0][0] for p, c in seen.items()}
    mixed = sum(1 for c in seen.values() if len(c) > 1)
    print(f"{len(found)} of {len(parts)} CAD parts got a material from the sheets ({mixed} with more than one code; majority used)")
    tally = Counter(found.values())
    print("materials: " + (", ".join(f"{k} {v}" for k, v in tally.most_common()) or "none found"))
    if unknown:
        print(f"{sum(unknown.values())} codes not mapped (e.g. resin or other): check by hand")
    if write and found:
        out = os.path.join(cad_dir, "materials.csv")
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["part_no", "material"]); w.writerows(sorted(found.items()))
        print(f"wrote {out} ({len(found)} parts; the rest stay steel). Part numbers: keep local.")
    return found
