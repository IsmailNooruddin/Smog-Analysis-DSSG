"""Checks the decimal numbers of the final paper, its supplement, its figures and the poster against
docs/tables/*.csv, m4_params.json and m5_params.json (same rule as check_numbers_m5.py).

A number matches when some table value, raw or times 100 (percentages), lies within half a unit of its last
shown digit. The known constants below are not results (index weights, cut-offs, the CAMS grid and similar),
so they are listed with their source. Anything else that does not match is printed, and the script exits with 1.
Whole numbers, dates and the venue facts of Section VIII are outside this rule and are checked by hand.

Run from the repository root, after the builders:
    python docs/manuscript/check_numbers_m6.py
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "manuscript"
POSTER = ROOT / "submission" / "milestone6" / "Poster_A1.pptx"
sys.stdout.reconfigure(encoding="utf-8")

# Constants that are definitions or settings, not results: number -> where it comes from
CONSTANTS = {
    "0.40": "index weight of PM2.5 (aq_params.json, air_quality.ipynb)",
    "0.12": "index weight of the other pollutants (aq_params.json)",
    "0.4": "CAMS grid spacing in degrees (CAMS documentation)",
    "0.005": "tie rule of the final-model choice (DECISIONS.md, P rows)",
    "0.10": "PSI cut-off, rule of thumb",
    "0.25": "PSI cut-off, rule of thumb",
    "0.05": "significance level, or the equalized-odds band epsilon",
    "1.25": "upper bound of the two-sided 80% rule",
    "0.8": "lower bound of the two-sided 80% rule",
    "3.9": "UN SDG target 3.9",
    "11.6": "UN SDG target 11.6",
    "2.5": "PM2.5 in plain text",
}


def walk(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from walk(x)
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        yield float(v)


vals = []
for f in sorted((ROOT / "docs" / "tables").glob("*.csv")):
    d = pd.read_csv(f)
    for c in d.columns:
        vals.append(pd.to_numeric(d[c], errors="coerce").dropna().to_numpy(dtype=float))
for name in ["m4_params.json", "m5_params.json"]:
    vals.append(np.array(list(walk(json.loads((ROOT / "Dataset" / "clean" / name).read_text(encoding="utf-8"))))))
vals = np.concatenate(vals)
vals = vals[np.isfinite(vals)]
pool = np.sort(np.abs(np.concatenate([vals, 100 * vals])))


def in_pool(x, tol):
    i = np.searchsorted(pool, abs(x) - tol)
    return i < len(pool) and pool[i] <= abs(x) + tol


def doc_texts(path):
    out = []
    for b in json.loads(path.read_text(encoding="utf-8"))["blocks"]:
        if b["t"] in ("ieee_refs", "section"):
            continue
        out += [b[k] for k in ["text", "caption", "note", "alt"] if b.get(k)]
        out += b.get("items", [])
        out += [" | ".join(r) for r in b.get("rows", [])]
    return out


def poster_texts(path):
    from pptx import Presentation

    def shapes(group):
        for sh in group:
            if sh.shape_type == 6:                      # group
                yield from shapes(sh.shapes)
            else:
                yield sh

    out = []
    for slide in Presentation(str(path)).slides:
        for sh in shapes(slide.shapes):
            if sh.has_text_frame:
                out += ["".join(r.text for r in p.runs) for p in sh.text_frame.paragraphs]
            if getattr(sh, "has_chart", False) and sh.has_chart:      # series names, axis titles and data labels
                xml = sh.chart._chartSpace
                out += [t.text for t in xml.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}t") if t.text]
                out += [s.name for plot in sh.chart.plots for s in plot.series]
            if getattr(sh, "has_table", False) and sh.has_table:
                out += [" | ".join(c.text for c in row.cells) for row in sh.table.rows]
    return out


sources = {"manuscript": doc_texts(DOCS / "manuscript_m6.json"), "supplement": doc_texts(DOCS / "supplement_m6.json")}
fig = json.loads((DOCS / "figure_text_m6.json").read_text(encoding="utf-8"))["text"]
sources["figures"] = [t for texts in fig.values() for t in texts]
if POSTER.exists():
    sources["poster"] = poster_texts(POSTER)
else:
    print("poster: not built yet, so it was not checked")

num = re.compile(r"(?<![\w.])[−-]?\d{1,3}(?:,\d{3})*\.\d+")
failed = False
for name, texts in sources.items():
    checked, constants, missing = 0, {}, []
    for t in texts:
        for m in num.finditer(t):
            s = m.group(0)
            dec = len(s.split(".")[1])
            x = float(s.replace("−", "-").replace(",", ""))
            checked += 1
            if in_pool(x, 0.5 * 10 ** -dec + 1e-9):
                continue
            if s in CONSTANTS:
                constants[s] = constants.get(s, 0) + 1
            else:
                missing.append((s, t[max(0, m.start() - 60): m.end() + 30].replace("\n", " ")))
    print(f"{name}: {checked} decimal numbers checked, {len(missing)} not found" + (f", constants {constants}" if constants else ""))
    for s, ctx in missing:
        failed = True
        print(f"  {s:>10}  …{ctx}…")
sys.exit(1 if failed else 0)
