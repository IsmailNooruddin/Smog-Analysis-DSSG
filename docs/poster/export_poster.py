"""Exports the poster to PDF with PowerPoint and checks it against the brief.

PowerPoint (Windows) opens Poster_A1.pptx read-only, measures the text of every text box and table, and exports
the PDF. The script then checks: one page of 841 x 594 mm (landscape), under 10 MB, every font embedded, every image at
300 dpi or more (gradients must be vector shadings), and the font sizes of the brief. If PowerPoint downsampled the map, the full-resolution image
goes back into the PDF. It stops with a message when a check fails.

The same script re-exports the PDF after hand edits in PowerPoint (do not rerun build_poster.py then, because
it would overwrite the edits).

Needs pywin32, python-pptx and PyMuPDF. Run from the repository root:
    python docs/poster/export_poster.py
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf
import win32com.client
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
PPTX = ROOT / "submission" / "milestone6" / "Poster_A1.pptx"
PDF = PPTX.with_suffix(".pdf")
MAP = ROOT / "figures" / "fig_m06_poster_map.png"
MIN_DPI, MAX_MB, BODY_PT, SMALL_PT = 300, 10, 24, 20
MM = 72 / 25.4
sys.stdout.reconfigure(encoding="utf-8")
problems = []

# ---------------------------------------------------------------------
# PowerPoint: overflow check and export
# ---------------------------------------------------------------------
planned = {g.name: sum(r.height for r in g.table.rows) / 12700 for g in Presentation(str(PPTX)).slides[0].shapes if g.has_table}
app = win32com.client.DispatchEx("PowerPoint.Application")
pres = app.Presentations.Open(str(PPTX), ReadOnly=True, Untitled=False, WithWindow=False)
try:
    slide = pres.Slides(1)
    sizes = {}
    page_w, page_h = pres.PageSetup.SlideWidth, pres.PageSetup.SlideHeight
    for sh in slide.Shapes:
        if sh.Left < -1 or sh.Top < -1 or sh.Left + sh.Width > page_w + 1 or sh.Top + sh.Height > page_h + 1:
            problems.append(f"outside the page: {sh.Name}")
        if sh.HasTextFrame and sh.TextFrame2.HasText:
            tr = sh.TextFrame2.TextRange
            if tr.BoundHeight > sh.Height + 1:
                problems.append(f"text too tall for its box: {sh.Name} ({tr.BoundHeight:.0f} > {sh.Height:.0f} pt)")
            if tr.BoundWidth > sh.Width + 7:            # the measure includes the space at the end of a wrapped line
                problems.append(f"text too wide for its box: {sh.Name} ({tr.BoundWidth:.0f} > {sh.Width:.0f} pt)")
            runs = tr.Runs                              # no call brackets: pywin32 would return the text instead
            for r in range(1, runs.Count + 1):
                run = runs.Item(r)
                if run.Text.strip():
                    sizes.setdefault(sh.Name, Counter())[round(run.Font.Size, 1)] += len(run.Text)
        if sh.HasTable:
            total = sum(sh.Table.Rows(i).Height for i in range(1, sh.Table.Rows.Count + 1))
            if total > planned[sh.Name] + 2:             # PowerPoint makes a row taller when its text does not fit
                problems.append(f"table text does not fit: {sh.Name} ({total:.0f} > {planned[sh.Name]:.0f} pt)")
    pres.SaveCopyAs(str(PDF), 32)                       # 32 = PDF
finally:
    pres.Close()
    if app.Presentations.Count == 0:
        app.Quit()

# ---------------------------------------------------------------------
# Font sizes of the brief (text boxes and diagram, measured in PowerPoint)
# ---------------------------------------------------------------------
DIAGRAM = ("Diagram:",)
for name, c in sizes.items():
    low = min(c)
    if name == "Title" and abs(low - 85) > 1:
        problems.append(f"title is {low} pt, not about 85 pt")
    elif name.endswith("heading") and abs(low - 36) > 1:
        problems.append(f"{name} is {low} pt, not about 36 pt")
    elif low < (SMALL_PT if name.startswith(DIAGRAM) else BODY_PT):
        problems.append(f"{name} has {low} pt text")

# ---------------------------------------------------------------------
# PDF checks
# ---------------------------------------------------------------------
dpi = lambda im: min(im["width"] / ((im["bbox"][2] - im["bbox"][0]) / 72), im["height"] / ((im["bbox"][3] - im["bbox"][1]) / 72))
doc = pymupdf.open(PDF)
page = doc[0]



def real_images(doc):
    """The images of page 1. PowerPoint writes gradients as vector shadings, but get_image_info() also lists
    them, as 72 dpi images without an image object (xref 0). They are left out only if every pattern is a
    vector shading and the page has no inline image."""
    pg = doc[0]
    if any(re.search(rb"\sBI\s", doc.xref_stream(x)) for x in pg.get_contents()):
        raise SystemExit("the page has an inline image")
    patterns = [x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "PatternType")[0] != "null"]
    if any(doc.xref_get_key(x, "PatternType")[1] != "2" for x in patterns):
        raise SystemExit("a gradient or pattern is not a vector shading")
    shown = [im for im in pg.get_image_info(xrefs=True) if im["xref"]]
    names = {im[7] for im in pg.get_images(full=True)}
    drawn = sum(m.decode() in names for x in pg.get_contents() for m in re.findall(rb"/(\w+)\s+Do", doc.xref_stream(x)))
    if pg.get_xobjects() or drawn != len(shown):
        raise SystemExit(f"the page draws {drawn} images and {len(pg.get_xobjects())} forms, but {len(shown)} images were found")
    return shown, len(patterns)


images, n_shadings = real_images(doc)
print("images as exported by PowerPoint:", [(im["width"], im["height"], round(dpi(im))) for im in images])
low = [im for im in images if dpi(im) < MIN_DPI]
if low:
    if len(low) != 1:
        raise SystemExit(f"expected only the map below {MIN_DPI} dpi, got {len(low)} images")
    pix = pymupdf.Pixmap(str(MAP))
    im = low[0]
    ratio = (im["bbox"][2] - im["bbox"][0]) / (im["bbox"][3] - im["bbox"][1])
    if abs(ratio / (pix.width / pix.height) - 1) > 0.01:
        raise SystemExit("the low-resolution image does not have the shape of the map")
    page.replace_image(im["xref"], filename=str(MAP))
    tmp = PDF.with_suffix(".tmp.pdf")
    doc.save(tmp, garbage=3, deflate=True)
    doc.close()
    tmp.replace(PDF)
    doc = pymupdf.open(PDF)
    page = doc[0]
    images, n_shadings = real_images(doc)
    print("full-resolution map put back:", [round(dpi(im)) for im in images], "dpi")

w_mm, h_mm = page.rect.width / MM, page.rect.height / MM
mb = PDF.stat().st_size / 1e6
fonts = {ft[3]: ft[1] for ft in page.get_fonts()}
spans = Counter()
for b in page.get_text("dict")["blocks"]:
    for ln in b.get("lines", []):
        for sp in ln["spans"]:
            if sp["text"].strip():
                spans[round(sp["size"], 1)] += len(sp["text"].strip())
if len(doc) != 1:
    problems.append(f"{len(doc)} pages")
if abs(w_mm - 841) > 1 or abs(h_mm - 594) > 1:
    problems.append(f"page is {w_mm:.1f} x {h_mm:.1f} mm")
if mb >= MAX_MB:
    problems.append(f"file is {mb:.1f} MB")
if any(e == "n/a" for e in fonts.values()):
    problems.append(f"fonts not embedded: {fonts}")
if any(dpi(im) < MIN_DPI for im in images):
    problems.append(f"image below {MIN_DPI} dpi: {[round(dpi(im)) for im in images]}")
if min(spans) < SMALL_PT - 0.3:
    problems.append(f"PDF text below {SMALL_PT} pt: {({k: v for k, v in spans.items() if k < SMALL_PT - 0.3})}")

print(f"PDF: {len(doc)} page, {w_mm:.1f} x {h_mm:.1f} mm, {mb:.2f} MB, image dpi {[round(dpi(im)) for im in images]}, "
      f"{len(page.get_drawings())} vector drawings, {n_shadings} vector gradients")
print("fonts (all embedded):", sorted(fonts))
print("characters by size (pt) in the PDF:", dict(sorted(spans.items())))
if problems:
    raise SystemExit("POSTER PROBLEMS\n  " + "\n  ".join(problems))
print("all poster checks passed")
