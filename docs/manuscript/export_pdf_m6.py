"""Exports the final manuscript and the supplement to PDF with Word, then checks the result.

Word keeps the SVG figures as vectors, but it downsamples the one image inside them (the fire points of
Fig. 1a) to 200 dpi. This script puts the original 600 dpi layer back. It reads the layer from the same SVG,
so the size and position do not change. It stops when a PDF image is below 600 dpi, when the manuscript is
longer than 8 pages, or when a font is not embedded.

Windows with Word only. Needs docx2pdf and PyMuPDF. Run from the repository root, after render_docx.js 6 and 6s:
    python docs/manuscript/export_pdf_m6.py
"""
import base64
import re
import sys
from pathlib import Path

import pymupdf
from docx2pdf import convert

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "milestone6"
MAP_SVG = ROOT / "figures" / "fig_m06_paper_1_study_pipeline.svg"
MIN_DPI, MAX_PAGES = 600, 8
sys.stdout.reconfigure(encoding="utf-8")


def svg_layers(path):
    """PNG bytes of every image embedded in an SVG."""
    found = re.findall(r'data:image/png;base64,([A-Za-z0-9+/=\s]+)"', path.read_text(encoding="utf-8"))
    return [base64.b64decode(x) for x in found]


def dpi(im):
    """The lower of the horizontal and vertical resolution of a placed image."""
    x0, y0, x1, y1 = im["bbox"]
    return min(im["width"] / ((x1 - x0) / 72), im["height"] / ((y1 - y0) / 72))


def low(doc):
    return [(p.number, im) for p in doc for im in p.get_image_info(xrefs=True) if dpi(im) < MIN_DPI - 1]


for name in ["Final_Manuscript", "Supplement"]:
    pdf = OUT / f"{name}.pdf"
    convert(str(OUT / f"{name}.docx"), str(pdf))
    doc = pymupdf.open(pdf)
    bad = low(doc)
    if bad:
        layers = svg_layers(MAP_SVG)
        assert name == "Final_Manuscript" and len(bad) == len(layers) == 1, f"{name}: expected only the map layer, got {bad}"
        page_no, im = bad[0]
        pix = pymupdf.Pixmap(layers[0])
        ratio_pdf = (im["bbox"][2] - im["bbox"][0]) / (im["bbox"][3] - im["bbox"][1])
        assert abs(ratio_pdf / (pix.width / pix.height) - 1) < 0.01, "the layer does not have the shape of the placed image"
        doc[page_no].replace_image(im["xref"], stream=layers[0])
        print(f"{name}: page {page_no + 1}, map layer {dpi(im):.0f} dpi -> {pix.width / ((im['bbox'][2] - im['bbox'][0]) / 72):.0f} dpi")
        tmp = pdf.with_suffix(".tmp.pdf")
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        tmp.replace(pdf)
        doc = pymupdf.open(pdf)
    assert not low(doc), f"{name}: images below {MIN_DPI} dpi remain: {low(doc)}"
    fonts = {f[3]: f[1] for p in doc for f in p.get_fonts()}
    assert all(ext != "n/a" for ext in fonts.values()), f"{name}: fonts not embedded: {fonts}"
    images = [round(dpi(im)) for p in doc for im in p.get_image_info()]
    vector = sum(len(p.get_drawings()) for p in doc)
    print(f"{name}: {len(doc)} pages, {pdf.stat().st_size / 1e6:.2f} MB, image dpi {images}, {vector} vector drawings, {len(fonts)} embedded fonts")
    if name == "Final_Manuscript":
        bottoms = []
        for p in doc:
            blocks = [b for b in p.get_text("blocks") if b[6] == 0 and b[3] < 725]
            mid = p.rect.width / 2
            bottoms.append((round(max([b[3] for b in blocks if b[0] < mid - 20], default=0)), round(max([b[3] for b in blocks if b[0] > mid - 20], default=0))))
        print("  text bottom per page (left, right column; the text area ends at 720):", bottoms)
        if len(doc) > MAX_PAGES:
            raise SystemExit(f"the manuscript has {len(doc)} pages, and the limit is {MAX_PAGES}")
    doc.close()
