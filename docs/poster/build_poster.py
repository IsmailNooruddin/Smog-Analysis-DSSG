"""Builds the A1 poster as an editable PowerPoint file (841 x 594 mm, landscape).

The design follows the team's PFEC research poster: a flat blue header, three columns, white panels with a black
outline and round corners, gradient heading bars, light blue pills, and figures with a capital title and a caption.
Text boxes, the pipeline diagram, the icons, the confusion matrices and all five charts are native PowerPoint
objects, so the team can edit them. The map is the only image (figures/fig_m06_poster_map.png from
make_figures_m6.py). Every result comes from docs/tables/*.csv, m4_params.json or m5_params.json, and the claims
are asserted below.

Sizes: title 85 pt, section headings 36 pt, body text 24 pt or more, chart, table and diagram text 20 pt or more.
Colours: the blues of the PFEC poster for the layout, and the Okabe-Ito palette of src/plotting.py for data.

Run from the repository root, after make_figures_m6.py:
    python docs/poster/build_poster.py
    python docs/poster/export_poster.py
"""
import json
import os
import re
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION
from pptx.enum.dml import MSO_LINE_DASH_STYLE, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Inches, Mm, Pt

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
from src import modeling as MD  # noqa: E402
from src import plotting as P  # noqa: E402

T = ROOT / "docs" / "tables"
OUT = ROOT / "submission" / "milestone6" / "Poster_A1.pptx"
MAP = ROOT / "figures" / "fig_m06_poster_map.png"
FONT = "Arial"                                                     # closest standard font to the PFEC poster (Canva Sans, Inter)
INK, NAVY, TINT, GREY = "000130", "0A5685", "DAECF7", "8C8C8C"     # text, header and pills of the PFEC poster
BAR_FILL, TEXT_FILL = ("0E5A89", "59B1E2"), ("0E5A89", "3283B6")  # the text gradient ends darker, so that it is readable
D_DARK, D_HEAD, D_MID, D_LIGHT, D_PALE, D_LINE = "0A5A8F", "3A78A8", "4485B5", "D1E3EE", "E6EEF3", "547592"   # diagram
BLUE, VERM, GREEN, AMBER, PURPLE, SKY = (c.lstrip("#") for c in P.CAT_COLORS)
C = MSO_THEME_COLOR
THEME = {"dk1": INK, "lt1": "FFFFFF", "dk2": NAVY, "lt2": TINT, "accent1": BLUE, "accent2": VERM, "accent3": GREEN,
         "accent4": AMBER, "accent5": PURPLE, "accent6": SKY}


def tab(name, **kw):
    return pd.read_csv(T / f"{name}.csv", **kw)


def f(x, d=2):
    return f"{x:,.{d}f}".replace("-", "−")


# ---------------------------------------------------------------------
# Numbers and the claims that use them
# ---------------------------------------------------------------------
m5 = json.loads((ROOT / "Dataset/clean/m5_params.json").read_text(encoding="utf-8"))
cnt = tab("m5_three_way_counts")
S1, S2B = "(1) initial model, initial data (Sep-Dec 2023)", "(2b) initial model, zero-shot, Sep-Dec 2024"
row = lambda s, m: cnt[(cnt.setting == s) & (cnt.model == m)].iloc[0]
lr24, pe24, rf24, lr23, pe23 = row(S2B, "LR full"), row(S2B, "Persistence"), row(S2B, "RF full"), row(S1, "LR full"), row(S1, "Persistence")
hl = tab("m6_headline").set_index(["season", "quantity"])["value"]
SHARE = "LR cost saving against persistence, share"
sv23, sv24 = hl[("Sep-Dec 2023", SHARE)], hl[("Sep-Dec 2024", SHARE)]
dims = tab("m5_dataset_dims").set_index("data")
n_tot, p_tot, n_feat = (int(dims.loc["total", k]) for k in ["city_days_N", "master_columns_P", "model_features"])
d5 = tab("m5_deltas").set_index(["comparison", "metric"])
ts = tab("m5_target_shift")
months = ts[ts.grouping == "month"].assign(m=lambda q: q.group.astype(int)).sort_values("m")
sm_all = ts[(ts.period == "season-matched (Sep-Dec)") & (ts.grouping == "all")].iloc[0]
cal = tab("m5_calibration")
cal24 = cal[(cal.bin == "ALL") & (cal.setting == "zero-shot, Sep-Dec 2024")].iloc[0]
cc = tab("m4_cost_curve")
gc = tab("m5_fair_group_ci")
pa = tab("m4_pareto")
pa = pa[pa.data == "training OOF"]
roc = tab("m6_roc_points")
fdl = tab("m5_fair_deltas").set_index(["rule", "grouping", "metric"]).sort_index()
dl = tab("m4_deltas").set_index(["comparison", "metric"])
CT = "city-size tier"
T1, T2, T3 = "Tier 1 metro (≥ 3 M)", "Tier 2 large (1–3 M)", "Tier 3 small (< 1 M)"

assert m5["fast_run"] is False and m5["final_model"] == "lr_full"
assert not dl.loc[("LR full − Persistence", "pr_auc"), "ci_excludes_0"] if "ci_excludes_0" in dl.columns else \
    dl.loc[("LR full − Persistence", "pr_auc"), "ci_low"] < 0 < dl.loc[("LR full − Persistence", "pr_auc"), "ci_high"], "'ranks days about as well' (2023)"
assert abs(lr24.pr_auc - pe24.pr_auc) < 0.01, "'ranks days about as well' (2024)"
assert d5.loc[("LR full (zero-shot) − Persistence", "cost"), "ci_high"] < 0, "'errors cost less' in 2024"
assert lr24.fn < pe24.fn and lr24.fp > pe24.fp, "'misses fewer spikes, more false alarms'"
assert lr23.fn < pe23.fn and lr23.fp > pe23.fp, "'misses fewer spikes but raises more false alarms' (2023)"
for r_lr, r_pe, sv in [(lr23, pe23, sv23), (lr24, pe24, sv24)]:
    assert sv > 0 and abs(sv - (1 - r_lr.cost_per_1000 / r_pe.cost_per_1000)) < 1e-3, "cost savings"
assert cal24.mean_predicted < cal24.observed_rate, "'under-predicted'"
assert all(not fdl.loc[("single threshold", CT, k), "ci_excludes_0"] for k in ["pe_diff", "eo_diff", "dp_diff"]), "'did not change beyond their uncertainty'"
assert fdl.loc[("threshold per tier", CT, "dp_diff"), "ci_excludes_0"] and fdl.loc[("threshold per tier", CT, "dp_diff"), "retrained_minus_zero_shot"] > 0, "'widened the alert-rate gap'"
piv = cc.pivot(index="ratio", columns="model", values="cost_per_1000")
cheaper = piv.index[piv["LR full"] < piv["Persistence"]]
assert cheaper.min() == 2 and len(cheaper) == 19, "'from 2:1 upwards'"
assert "2024-11-03" in m5["fire_gap_days"] and "2024-11-05" in m5["fire_gap_days"], "'VIIRS missed 3–5 November 2024'"
lr_model = joblib.load("models/lr_full.joblib")
kept = [n.split("__")[-1] for n, b in zip(lr_model[:-1].get_feature_names_out(), lr_model[-1].coef_.ravel()) if abs(b) > 1e-12]
assert sorted(kept) == ["persist_margin", "temp_mean_c"], f"'two inputs': {kept}"
n_aq, n_fi, n_wx, n_cp = (len(x) for x in [MD.AQ_HISTORY, MD.FIRE, MD.WEATHER, MD.CALENDAR_PLACE])
assert n_aq + n_fi + n_wx + n_cp == n_feat

# ---------------------------------------------------------------------
# File set-up: A1 landscape page, theme colours and fonts, no image resampling
# ---------------------------------------------------------------------
prs = Presentation()
prs.slide_width, prs.slide_height = Mm(841), Mm(594)
W, H = 841 / 25.4, 594 / 25.4                        # inches
prs.core_properties.title = "Trans-Boundary Smog Spikes in Punjab (A1 poster)"
prs.core_properties.author = "Bilal Ayub, Munir Tariq, Ismail Nooruddin"

theme = prs.slide_masters[0].part.part_related_by(RT.THEME)
xml = etree.fromstring(theme.blob)
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
scheme = xml.find(f".//{A}clrScheme")
scheme.set("name", "Smog poster")
for key, hexv in THEME.items():
    el = scheme.find(f"{A}{key}")
    for child in list(el):
        el.remove(child)
    etree.SubElement(el, f"{A}srgbClr").set("val", hexv)
for kind in ("majorFont", "minorFont"):
    xml.find(f".//{A}{kind}/{A}latin").set("typeface", FONT)
theme._blob = etree.tostring(xml, xml_declaration=True, encoding="UTF-8", standalone=True)

props = prs.part.part_related_by(RT.PRES_PROPS)
px = etree.fromstring(props.blob)
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
ext_list = px.find(f"{{{PNS}}}extLst")
if ext_list is None:
    ext_list = etree.SubElement(px, f"{{{PNS}}}extLst")
for ext in list(ext_list):
    if ext.get("uri") == "{D31A062A-798A-4329-ABDD-BBA856620510}":
        ext_list.remove(ext)
ext = etree.SubElement(ext_list, f"{{{PNS}}}ext", uri="{D31A062A-798A-4329-ABDD-BBA856620510}")
etree.SubElement(ext, f"{{{P14}}}defaultImageDpi", nsmap={"p14": P14}).set("val", "32767")   # keep full resolution
props._blob = etree.tostring(px, xml_declaration=True, encoding="UTF-8", standalone=True)

slide = prs.slides.add_slide(prs.slide_layouts[5])   # Title Only
shapes = slide.shapes


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def set_color(fmt, color):
    if isinstance(color, str):
        fmt.rgb = RGBColor.from_string(color)
    else:
        fmt.theme_color = color


def alt(shape, text):
    shape._element.xpath(".//p:cNvPr")[0].set("descr", text)


def fill_text(tf, paras, size, color=C.TEXT_1, bold=False, align=None, spacing=None, after=0, bullet=False):
    """paras: list of strings. '**word**' is bold."""
    tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for k, text in enumerate(paras):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        if align is not None:
            p.alignment = align
        if spacing:
            p.line_spacing = spacing
        p.space_after, p.space_before = Pt(after), Pt(0)
        if bullet:
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(0.36))))
            pPr.set("indent", str(-int(Inches(0.36))))
            for tag, attrs in ([("a:buFont", {"typeface": "Arial"}), ("a:buChar", {"char": "•"})] if bullet == "dot"
                               else [("a:buFont", {"typeface": "+mj-lt"}), ("a:buAutoNum", {"type": "arabicPeriod"})]):
                etree.SubElement(pPr, qn(tag)).attrib.update(attrs)
        for token in re.split(r"(\*\*[^*]+\*\*)", text):
            if not token:
                continue
            r = p.add_run()
            strong = token.startswith("**")
            r.text = token.strip("*") if strong else token
            r.font.size, r.font.bold = Pt(size), bool(bold or strong)
            set_color(r.font.color, color)


def text(x, y, w, h, paras, size, name, anchor=MSO_ANCHOR.TOP, **kw):
    sh = shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    sh.name = name
    sh.text_frame.vertical_anchor = anchor
    fill_text(sh.text_frame, [paras] if isinstance(paras, str) else paras, size, **kw)
    return sh


def block(x, y, w, h, fill, name, radius=0.0, line=None):
    sh = shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius:
        sh.adjustments[0] = radius / min(w, h)
    sh.name = name
    sh.shadow.inherit = False
    sh.fill.solid()
    set_color(sh.fill.fore_color, fill)
    if line is None:
        sh.line.fill.background()
    else:
        set_color(sh.line.color, line)
        sh.line.width = Pt(2)
    return sh


# ------------------------------ charts
CH_PT = 20


def style_axis(axis, title, lo, hi, step, fmt="General", grid=True):
    axis.minimum_scale, axis.maximum_scale, axis.major_unit = lo, hi, step
    style_any(axis, title)
    axis.has_major_gridlines = grid
    if grid:
        axis.major_gridlines.format.line.width = Pt(0.75)
        set_color(axis.major_gridlines.format.line.color, "E1E1E1")
    axis.tick_labels.number_format, axis.tick_labels.number_format_is_linked = fmt, False


def style_any(axis, title):
    if title:
        axis.has_title = True
        fill_axis_title(axis, title)
    axis.tick_labels.font.size = Pt(CH_PT)
    set_color(axis.tick_labels.font.color, C.TEXT_1)
    axis.format.line.width = Pt(1.25)
    set_color(axis.format.line.color, GREY)
    axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW


def fill_axis_title(axis, title):
    tf = axis.axis_title.text_frame
    tf.text = title
    r = tf.paragraphs[0].runs[0]
    r.font.size, r.font.bold, r.font.name = Pt(CH_PT), False, FONT
    set_color(r.font.color, C.TEXT_1)


def new_chart(kind, data, x, y, w, h, name, descr, legend=True):
    gf = shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), data)
    gf.name = name
    alt(gf, descr)
    ch = gf.chart
    ch.has_title = False
    ch.font.size, ch.font.name = Pt(CH_PT), FONT
    ch.has_legend = legend
    if legend:
        ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.TOP, False
        ch.legend.font.size = Pt(CH_PT)
    return ch


def hide_legend_entries(ch, idxs):
    lg = ch.legend._element
    pos = lg.find(qn("c:legendPos"))
    for i in sorted(idxs, reverse=True):
        le = etree.Element(qn("c:legendEntry"))
        etree.SubElement(le, qn("c:idx")).set("val", str(i))
        etree.SubElement(le, qn("c:delete")).set("val", "1")
        pos.addnext(le)


def xy_series(ch, i, color, width=None, dash=None, marker=None, size=10, hollow=False):
    s = ch.plots[0].series[i]
    s.smooth = False
    if width:
        s.format.line.width = Pt(width)
        set_color(s.format.line.color, color)
        if dash:
            s.format.line.dash_style = dash
    else:
        s.format.line.fill.background()
    if marker is None:
        s.marker.style = XL_MARKER_STYLE.NONE
    else:
        s.marker.style, s.marker.size = marker, size
        if hollow:
            s.marker.format.fill.background()
            s.marker.format.line.width = Pt(3)
            set_color(s.marker.format.line.color, color)
        else:
            s.marker.format.fill.solid()
            set_color(s.marker.format.fill.fore_color, color)
            s.marker.format.line.width = Pt(1)
            set_color(s.marker.format.line.color, C.BACKGROUND_1)
    return s


def manual_layout(el, x, y, w=None, h=None, inner=False):
    """Fixes the place of a plot area, a legend or an axis title (fractions of the chart)."""
    lay = el.find(qn("c:layout"))
    if lay is None:
        lay = etree.Element(qn("c:layout"))
        pos = el.find(qn("c:legendPos"))
        if el.tag == qn("c:title"):
            el.find(qn("c:tx")).addnext(lay)
        elif pos is None:
            el.insert(0, lay)                                    # plot area
        else:
            last = el.findall(qn("c:legendEntry"))
            (last[-1] if last else pos).addnext(lay)
    for child in list(lay):
        lay.remove(child)
    ml = etree.SubElement(lay, qn("c:manualLayout"))
    if inner:
        etree.SubElement(ml, qn("c:layoutTarget")).set("val", "inner")
    for tag in ("xMode", "yMode"):
        etree.SubElement(ml, qn(f"c:{tag}")).set("val", "edge")
    for tag, v in zip("xywh", (x, y, w, h)):
        if v is not None:
            etree.SubElement(ml, qn(f"c:{tag}")).set("val", f"{v:.4f}")


def plot_box(ch, w, h, left=1.18, top=0.58, right=0.30, bottom=0.98):
    """Sets the margins (inches) around the axes of a chart that is w x h inches."""
    manual_layout(ch._chartSpace.chart.plotArea, left / w, top / h, (w - left - right) / w, (h - top - bottom) / h, inner=True)
    words = ch.value_axis.axis_title.text_frame.text              # value-axis title: at the left edge, clear of the numbers
    length = 0.128 * len(words)                                   # about its length at 20 pt
    title = ch.value_axis._element.find(qn("c:title"))
    manual_layout(title, 0.02 / w, max(0.0, top + (h - top - bottom - length) / 2) / h)


def xy_data(series):
    data = XyChartData()
    for name, xs, ys in series:
        s = data.add_series(name)
        for a, b in zip(xs, ys):
            s.add_data_point(float(a), float(b))
    return data


# ------------------------------ panels, pills, diagram and icons
def outlined(shape, pt=3.0, color="000000"):
    shape.line.width = Pt(pt)
    set_color(shape.line.color, color)
    return shape


def gradient(props, c0, c1, before=None):
    """Adds a left-to-right gradient fill to a shape or to text."""
    for tag in ("a:noFill", "a:solidFill", "a:gradFill"):
        for el in props.findall(qn(tag)):
            props.remove(el)
    g = etree.Element(qn("a:gradFill"), rotWithShape="1")
    gs = etree.SubElement(g, qn("a:gsLst"))
    for pos, col in ((0, c0), (100000, c1)):
        etree.SubElement(etree.SubElement(gs, qn("a:gs"), pos=str(pos)), qn("a:srgbClr"), val=col)
    etree.SubElement(g, qn("a:lin"), ang="0", scaled="0")
    if before is not None:
        before.addprevious(g)
    else:
        props.insert(0, g)


def panel(x, y, w, h, name, title=None):
    """White panel with a black outline and round corners. With a title, it has a gradient bar on top.
    Returns the y position where the content starts."""
    outlined(block(x, y, w, h, C.BACKGROUND_1, f"{name} panel", radius=RAD, line="000000"))
    if not title:
        return y + PAD
    bar = outlined(block(x, y, w, BAR, C.TEXT_2, f"{name} heading", line="000000"))
    spPr = bar._element.spPr
    gradient(spPr, *BAR_FILL, before=spPr.find(qn("a:ln")))
    bar.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_text(bar.text_frame, [title.upper()], 36, color=C.BACKGROUND_1, bold=True, align=PP_ALIGN.CENTER)
    return y + BAR + PAD


def fig_title(x, y, w, words):
    text(x, y, w, FT, words.upper(), 24, f"{words} title", anchor=MSO_ANCHOR.MIDDLE, bold=True, align=PP_ALIGN.CENTER)


def caption(x, y, w, lines, words, name):
    text(x, y, w, lines * LINE + 0.04, words, 24, f"{name} caption", spacing=0.95)


def pill(x, y, w, h, name):
    return block(x, y, w, h, C.BACKGROUND_2, name, radius=0.50)


def node(x, y, w, h, lines, fill, name, color=C.TEXT_1, shape=None, line=None, size=20):
    """Box of the pipeline diagram. The first line is bold."""
    sh = shapes.add_shape(shape or MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.name, sh.shadow.inherit = f"Diagram: {name}", False
    if shape == MSO_SHAPE.HEXAGON:
        sh.adjustments[0] = 0.22
    sh.fill.solid()
    set_color(sh.fill.fore_color, fill)
    if line:
        outlined(sh, 2.0, line)
    else:
        sh.line.fill.background()
    sh.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_text(sh.text_frame, [f"**{lines[0]}**"] + lines[1:], size, color=color, align=PP_ALIGN.CENTER, spacing=0.95)
    return sh


def arrow(x1, y1, x2, y2, name, dashed=False):
    cn = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.name = f"Diagram: {name}"
    cn.line.width = Pt(2.5)
    set_color(cn.line.color, D_LINE)
    if dashed:
        cn.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    etree.SubElement(cn.line._get_or_add_ln(), qn("a:tailEnd")).attrib.update({"type": "triangle", "w": "med", "len": "med"})
    etree.SubElement(cn._element.spPr, qn("a:effectLst"))          # no theme shadow: PowerPoint exports shadows as images


def icon(cx, y, kind, descr):
    """Icon made of grouped shapes, about 1.1 x 0.8 in, centred on cx."""
    parts = []

    def add(shape, dx, dy, w, h, fill, radius=None):
        sh = shapes.add_shape(shape, Inches(cx + dx), Inches(y + dy), Inches(w), Inches(h))
        sh.shadow.inherit = False
        sh.fill.solid()
        set_color(sh.fill.fore_color, fill)
        sh.line.fill.background()
        if radius is not None:
            sh.adjustments[0] = radius
        parts.append(sh)

    box, rounded = MSO_SHAPE.RECTANGLE, MSO_SHAPE.ROUNDED_RECTANGLE
    if kind == "weather":
        add(MSO_SHAPE.SUN, 0.02, -0.06, 0.60, 0.60, D_MID)
        add(rounded, -0.56, 0.42, 1.02, 0.36, D_DARK, 0.5)         # cloud
        add(MSO_SHAPE.OVAL, -0.42, 0.22, 0.46, 0.46, D_DARK)
        add(MSO_SHAPE.OVAL, -0.10, 0.12, 0.50, 0.50, D_DARK)
    elif kind == "calendar":
        add(rounded, -0.43, 0.08, 0.86, 0.72, D_DARK, 0.12)
        add(box, -0.35, 0.30, 0.70, 0.42, "FFFFFF")
        for dx in (-0.25, 0.15):
            add(rounded, dx, -0.03, 0.10, 0.22, D_MID, 0.5)
        for i in range(2):
            for j in range(4):
                add(box, -0.29 + j * 0.155, 0.35 + i * 0.18, 0.11, 0.12, D_MID)
    elif kind == "clipboard":
        add(rounded, -0.32, 0.04, 0.64, 0.78, D_DARK, 0.10)
        add(box, -0.25, 0.15, 0.50, 0.60, "FFFFFF")
        add(rounded, -0.16, -0.04, 0.32, 0.16, D_MID, 0.4)
        for i in range(3):
            add(box, -0.19, 0.24 + i * 0.17, 0.09, 0.09, D_MID)
            add(box, -0.05, 0.26 + i * 0.17, 0.24, 0.05, D_DARK)
    g = shapes.add_group_shape(parts)
    g.name = f"Icon: {kind}"
    alt(g, descr)


# ---------------------------------------------------------------------
# Page grid (inches)
# ---------------------------------------------------------------------
HEAD_H, RAD, PAD, BAR, FT, LINE = 2.90, 0.40, 0.13, 0.80, 0.42, 0.372
EDGE, VGAP, HGAP, IN = 0.18, 0.15, 0.14, 0.26
TOP, BOTTOM = HEAD_H + 0.18, H - EDGE
WL, WR = 7.85, 8.50
XL = EDGE
XC = XL + WL + HGAP
WC = W - 2 * EDGE - WL - WR - 2 * HGAP
XR = XC + WC + HGAP

# ---------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------
block(0, 0, W, HEAD_H, C.TEXT_2, "Header band")
block(0, HEAD_H - 0.02, W, 0.04, "000000", "Header edge")
t = shapes.title
t._element.getparent().append(t._element)                          # bring the title in front of the band
t.name = "Title"
t.left, t.top, t.width, t.height = (Inches(v) for v in (0.42, 0.18, W - 0.84, 1.42))
t.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
fill_text(t.text_frame, ["TRANS-BOUNDARY SMOG SPIKES IN PUNJAB"], 85, color=C.BACKGROUND_1, bold=True, align=PP_ALIGN.LEFT)
text(0.45, 1.60, W - 0.9, 0.56, "Data Science for Social Good, Habib University, Karachi", 32, "Course and university", color=C.BACKGROUND_1)
text(0.45, 2.20, W - 0.9, 0.56, "Collaborators: Bilal Ayub, Munir Tariq, Ismail Nooruddin", 32, "Collaborators", color=C.BACKGROUND_1)

# ---------------------------------------------------------------------
# Left column: problem statement, primary datasets, data pipeline
# ---------------------------------------------------------------------
TX, TW = XL + IN, WL - 2 * IN
H_PROB, H_DATA = 5.92, 2.96
y = panel(XL, TOP, WL, H_PROB, "Problem statement", "Problem Statement")
text(TX, y + 0.06, TW, 4 * LINE + 0.04,
     "Each winter, crop-fire smoke and city emissions collect on both sides of the Punjab border. "
     "A missed spike leaves people exposed. A false alarm stops school and work.", 24, "Problem text", spacing=0.95)
q = text(TX, y + 1.78, TW, 2 * LINE + 0.04, "CAN A NEXT-DAY ALERT STAY ACCURATE AND FAIR IN A NEW YEAR?", 24, "Research question",
         bold=True, align=PP_ALIGN.CENTER, spacing=0.95)
for r in q.text_frame.paragraphs[0].runs:
    gradient(r._r.get_or_add_rPr(), *TEXT_FILL)
text(TX, y + 2.80, TW, 5 * LINE + 0.16,
     ["**Alert:** tells each of 11 cities in Pakistan and India whether tomorrow will be a spike day",
      "**Final test:** an unseen season, September–December 2024",
      "**SDGs:** 3 (health), 11 (cities), 13 (climate)"],
     24, "Problem bullets", bullet="dot", after=3, spacing=0.95)

Y2 = TOP + H_PROB + VGAP
y = panel(XL, Y2, WL, H_DATA, "Primary datasets", "Primary Datasets")
pg, px0 = 0.12, 0.16
pw = (WL - 2 * px0 - 2 * pg) / 3
ph = H_DATA - BAR - 2 * PAD - 0.03
for k, (head, lines) in enumerate([("AIR QUALITY", ["CAMS, from", "Open-Meteo,", "hourly"]), ("WEATHER", ["From", "Open-Meteo,", "hourly"]),
                                   ("FIRES", ["NASA FIRMS,", "VIIRS satellite,", "375 m"])]):
    x = XL + px0 + k * (pw + pg)
    pill(x, y, pw, ph, f"{head.title()} pill")
    text(x + 0.04, y + 0.17, pw - 0.08, LINE + 0.04, head, 24, f"{head.title()} pill title", bold=True, align=PP_ALIGN.CENTER, spacing=0.95)
    text(x + 0.04, y + 0.62, pw - 0.08, 3 * LINE + 0.04, lines, 24, f"{head.title()} pill text", align=PP_ALIGN.CENTER, spacing=0.95)

Y3 = Y2 + H_DATA + VGAP
H_PIPE = BOTTOM - Y3
y = panel(XL, Y3, WL, H_PIPE, "Data pipeline", "Data Pipeline")
d0, ag = y + 0.09, 0.38
bg = 0.36
bw = (TW - 2 * bg) / 3
xs = [TX + k * (bw + bg) for k in range(3)]
cx = [x + bw / 2 for x in xs]
r1, h1 = d0, 0.60
r2, h2 = r1 + h1 + ag, 1.22
r3, h3 = r2 + h2 + ag, 0.88
r4, h4 = r3 + h3 + ag, 2.44
node(TX, r1, TW, h1, ["Match columns, use UTC+5 and one date window"], D_DARK, "schema step", color="FFFFFF")
for x, lines in zip(xs, [["Smog index", "spike label from", "fixed thresholds"], ["Daily weather", "wind, rain,", "stagnation"],
                         ["Fire counts", "by wind cone,", "radius, origin"]]):
    node(x, r2, bw, h2, lines, D_PALE, f"daily table {lines[0]}", line=D_LINE)
node(TX, r3, TW, h3, ["Join on city, country and date", f"{n_tot:,} city-days × {p_tot} columns"], D_DARK, "master table", color="FFFFFF")
for k in range(3):
    arrow(cx[k], r1 + h1, cx[k], r2, f"arrow schema to daily table {k + 1}")
    arrow(cx[k], r2 + h2, cx[k], r3, f"arrow daily table to join {k + 1}")
arrow(xs[1] + bw, r2 + h2 / 2, xs[2], r2 + h2 / 2, "arrow daily wind sets the fire cone")

fw, hg = 3.68, 0.42                                                # feature list (left) and target (right)
node(TX, r4, fw, 0.50, [f"{n_feat} features, day t"], D_HEAD, "feature list title", color="FFFFFF")
body = block(TX, r4 + 0.50, fw, h4 - 0.50, C.BACKGROUND_1, "Diagram: feature list", line=D_HEAD)
body.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
fill_text(body.text_frame, [f"**0{k}**  {words} ({n})" for k, (words, n) in
                            enumerate([("Smog index", n_aq), ("Upwind fires", n_fi), ("Weather", n_wx), ("Month and city", n_cp)], 1)], 20,
          align=PP_ALIGN.LEFT, after=4)
body.text_frame.margin_left = Inches(0.22)
hx, hw = TX + fw + hg, TW - fw - hg
h_hex = 1.36
node(hx, r4, hw, h_hex, ["Target, day t + 1", "index at or above", "the threshold?"], D_PALE, "target question", shape=MSO_SHAPE.HEXAGON, line=D_HEAD)
ow, oy, oh = (hw - 0.20) / 2, r4 + h4 - 0.52, 0.52
for k, (ans, words, fill, col) in enumerate([("YES", "Spike", D_HEAD, "FFFFFF"), ("NO", "No spike", D_LIGHT, C.TEXT_1)]):
    ox = hx + k * (ow + 0.20)
    node(ox, oy, ow, oh, [words], fill, f"outcome {words}", color=col)
    arrow(ox + ow / 2, r4 + h_hex, ox + ow / 2, oy, f"arrow target to {words}")
    lx = ox + ow / 2 - 0.80 if k == 0 else ox + ow / 2 + 0.10
    text(lx, r4 + h_hex + 0.05, 0.70, 0.34, ans, 20, f"Diagram: {ans} label", bold=True, color=C.TEXT_2,
         align=PP_ALIGN.RIGHT if k == 0 else PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
arrow(TX + fw / 2, r3 + h3, TX + fw / 2, r4, "arrow join to features")
arrow(hx + hw / 2, r3 + h3, hx + hw / 2, r4, "arrow join to target")
arrow(TX + fw, r4 + h_hex / 2, hx, r4 + h_hex / 2, "arrow features predict the target", dashed=True)
yb = r4 + h4 + 0.22
text(TX, yb, TW, BOTTOM - PAD - yb,
     ["**Threshold:** the 90th percentile of the city’s October–March training days",
      "**No leakage:** tests hold out whole weeks, with purge and embargo",
      "**Persistence:** the baseline, which predicts that tomorrow repeats today",
      "**LR (final model):** logistic regression on today’s index margin and mean temperature"],
     24, "Pipeline bullets", bullet="dot", after=3, spacing=0.95)

# ---------------------------------------------------------------------
# Centre column, upper panel: the data
# ---------------------------------------------------------------------
fig_info = json.loads((ROOT / "docs/manuscript/figure_text_m6.json").read_text(encoding="utf-8"))
map_w, map_h = fig_info["poster_map_in"]
CX, CW = XC + IN, WC - 2 * IN
H_TOP = PAD + FT + 0.06 + map_h + 0.06 + 3 * LINE + 0.04 + PAD + 0.04
y = panel(XC, TOP, WC, H_TOP, "Study data")
gap = 0.25
lw = CW - map_w - gap
fig_title(CX, y, map_w, "Crop fires and the 11 study cities")
pic = shapes.add_picture(str(MAP), Inches(CX), Inches(y + FT + 0.06), width=Inches(map_w))
pic.name = "Fire map"
alt(pic, "Map of the 11 study cities with VIIRS crop-fire detections in Pakistan and India, October to November 2023, the border, "
         "disputed lines and the area upwind of Lahore on 29 October 2023.")
yc = y + FT + 0.06 + map_h + 0.06
caption(CX, yc, map_w, 3, "**The fires are on both sides of the border** (October–November 2023). The cone is the area upwind "
        "of Lahore on 29 October (±45°, 300 km). Borders: Natural Earth.", "Map")

nov = months[months.m == 11].iloc[0]
x2 = CX + map_w + gap
fig_title(x2, y, lw, "Spike days by month")
data = CategoryChartData()
data.categories = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
data.add_series("Aug 2022–Dec 2023", [100 * v for v in months.rate_ref])
data.add_series("2024", [100 * v for v in months.rate_new])
ch = new_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, data, x2, y + FT + 0.06, lw, map_h, "Label shift chart",
               f"Monthly share of city-days followed by a spike. November rose from {100 * nov.rate_ref:.1f} to {100 * nov.rate_new:.1f} percent.")
plot = ch.plots[0]
plot.gap_width, plot.overlap = 55, -6
for s, col in zip(plot.series, ["383838", C.ACCENT_2]):
    s.format.fill.solid()
    set_color(s.format.fill.fore_color, col)
    s.invert_if_negative = False
for s, v in zip(plot.series, [nov.rate_ref, nov.rate_new]):
    dlab = s.points[10].data_label
    dlab.position = XL_LABEL_POSITION.OUTSIDE_END
    dlab.text_frame.text = f"{100 * v:.1f}"
    rn = dlab.text_frame.paragraphs[0].runs[0]
    rn.font.size, rn.font.name = Pt(CH_PT), FONT
    set_color(rn.font.color, C.TEXT_1)
    if v == nov.rate_ref:                                         # move the small label left, clear of the 2024 bar
        dl_el = dlab._dLbl
        lay = dl_el.find(qn("c:layout"))
        if lay is None:
            lay = etree.Element(qn("c:layout"))
            dl_el.find(qn("c:idx")).addnext(lay)
        ml = etree.SubElement(lay, qn("c:manualLayout"))
        etree.SubElement(ml, qn("c:x")).set("val", "-0.04")
        etree.SubElement(ml, qn("c:y")).set("val", "0")
style_any(ch.category_axis, "Month")
ch.category_axis.has_major_gridlines = False
cax = ch.category_axis._element                                  # every second month name, so the names stay horizontal
skip = etree.Element(qn("c:tickLblSkip"))
skip.set("val", "2")
anchor = cax.find(qn("c:noMultiLvlLbl"))
anchor.addprevious(skip) if anchor is not None else cax.append(skip)
style_axis(ch.value_axis, "City-days (%)", 0, 60, 10, "0")
plot_box(ch, lw, map_h)
caption(x2, yc, lw, 3, f"**September–December spike days rose from {100 * sm_all.rate_ref:.1f}% to {100 * sm_all.rate_new:.1f}%** "
        "(same thresholds).", "Spike month")

# ---------------------------------------------------------------------
# Centre column, lower panel: modeling
# ---------------------------------------------------------------------
YM = TOP + H_TOP + VGAP
y = panel(XC, YM, WC, BOTTOM - YM, "Modeling", "Modeling")
MH = [0.46, 1.26, 1.26]                                           # heights of the matrix rows
below = 3 * LINE + 0.04 + 0.22 + FT + 0.46 + sum(MH) + 0.10 + 2 * LINE + 0.04 + PAD + 0.04
CHH = BOTTOM - below - (y + FT)                                   # the two charts take the height that is left
cg = 0.45
cw = (CW - cg) / 2
xa, xb = CX, CX + cw + cg

# ROC, 2024
fig_title(xa, y, cw, "ROC curves, Sep–Dec 2024")
roc24 = roc[roc.season == "Sep-Dec 2024"]
ser = [(f"{lab} ({r_.roc_auc:.3f})", roc24[roc24.model == m].fpr, roc24[roc24.model == m].tpr)
       for lab, m, r_ in [("Persistence", "Persistence", pe24), ("LR", "LR full", lr24), ("RF", "RF full", rf24)]]
ser += [("Chance", [0, 1], [0, 1])]
op = lambda r_: ([r_.fp / (r_.fp + r_.tn)], [r_.tp / (r_.tp + r_.fn)])
ser += [("LR alert", *op(lr24)), ("Persistence alert", *op(pe24))]
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, xy_data(ser), xa, y + FT, cw, CHH, "ROC chart",
               "ROC curves of persistence, logistic regression and random forest for September to December 2024. The three curves almost overlap. "
               "The logistic regression alert catches more spikes and raises more false alarms than the persistence alert.")
xy_series(ch, 0, C.TEXT_1, width=4)
xy_series(ch, 1, C.ACCENT_1, width=4)
xy_series(ch, 2, C.ACCENT_3, width=3, dash=MSO_LINE_DASH_STYLE.SQUARE_DOT)
xy_series(ch, 3, GREY, width=1.5)
xy_series(ch, 4, C.ACCENT_1, marker=XL_MARKER_STYLE.CIRCLE, size=17)
xy_series(ch, 5, C.TEXT_1, marker=XL_MARKER_STYLE.DIAMOND, size=17)
ch.legend.position = XL_LEGEND_POSITION.RIGHT
style_axis(ch.category_axis, "False-alarm rate", 0, 1, 0.5, "0.0", grid=False)
style_axis(ch.value_axis, "Recall", 0, 1, 0.5, "0.0")
side = CHH - 0.15 - 0.98                                          # square axes, and the legend on the right
plot_box(ch, cw, CHH, top=0.15, right=cw - 1.18 - side)
lx0 = 1.18 + side + 0.30
manual_layout(ch.legend._element, lx0 / cw, 0.10 / CHH, (cw - lx0) / cw, (side + 0.10) / CHH)
yc = y + FT + CHH
caption(xa, yc, cw, 3, f"**LR ranks days about as well as persistence.** PR-AUC is {lr24.pr_auc:.3f} for LR and {pe24.pr_auc:.3f} for "
        "persistence. Brackets show ROC-AUC.", "ROC")

# cost curve, 2023
fig_title(xb, y, cw, "Cost per 1,000 city-days, Sep–Dec 2023")
ser = [(lab, cc[cc.model == m].ratio, cc[cc.model == m].cost_per_1000)
       for lab, m in [("DT, RF, HGB", "DT full"), ("RF", "RF full"), ("HGB", "HGB full"), ("Persistence", "Persistence"), ("LR", "LR full")]]
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, xy_data(ser), xb, y + FT, cw, CHH, "Cost chart",
               "Cost per 1,000 city-days for cost ratios from 1:1 to 20:1. Persistence costs more than logistic regression from 2:1 upwards. "
               "Decision tree, random forest and gradient boosting lie close to logistic regression.")
for i, dash in enumerate([MSO_LINE_DASH_STYLE.DASH, MSO_LINE_DASH_STYLE.ROUND_DOT, MSO_LINE_DASH_STYLE.DASH_DOT]):
    xy_series(ch, i, GREY, width=2.25, dash=dash)
xy_series(ch, 3, C.TEXT_1, width=4.5)
xy_series(ch, 4, C.ACCENT_1, width=4.5)
hide_legend_entries(ch, [1, 2])
style_axis(ch.category_axis, "Missed spike : false alarm cost ratio", 0, 20, 5, '[=0]"";0":1"', grid=False)
style_axis(ch.value_axis, "Cost per 1,000", 0, 600, 200, "0")
plot_box(ch, cw, CHH, right=0.45)
caption(xb, yc, cw, 3, f"**LR costs less than persistence from {cheaper.min()}:1 upwards.** DT: decision tree. RF: random forest. "
        "HGB: gradient boosting.", "Cost")

# four confusion matrices
ys = yc + 3 * LINE + 0.04 + 0.22
fig_title(CX, ys, CW, "Confusion matrices, September–December")
ng, wg = 0.36, 0.60                                               # gap inside a year, gap between the years
tw = (CW - 2 * ng - wg) / 4
x0 = CX
for k, (name, r_) in enumerate([("2023: persistence", pe23), ("2023: LR alert", lr23), ("2024: persistence", pe24), ("2024: LR alert", lr24)]):
    text(x0 + (tw + 0.92) / 2 - 1.6, ys + FT, 3.2, 0.42, name, 24, f"{name} matrix title", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    gf = shapes.add_table(3, 3, Inches(x0), Inches(ys + FT + 0.46), Inches(tw), Inches(sum(MH)))
    gf.name = f"{name} confusion matrix"
    alt(gf, f"{name}: {int(r_.tp)} spikes caught, {int(r_.fn)} missed, {int(r_.fp)} false alarms, {int(r_.tn):,} clear days without an alert.")
    tb = gf.table
    tblPr = tb._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tblPr.set(a, "0")
    tblPr.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"          # no style, no grid
    cols = [0.92, (tw - 0.92) / 2, (tw - 0.92) / 2]
    for j, cw_ in enumerate(cols):
        tb.columns[j].width = Inches(cw_)
    for i, rh in enumerate(MH):
        tb.rows[i].height = Inches(rh)
    cells = [["", "Alert", "No alert"], ["Spike", (int(r_.tp), "caught"), (int(r_.fn), "missed")],
             ["No spike", (int(r_.fp), "false"), (int(r_.tn), "clear")]]
    for i in range(3):
        for j in range(3):
            cell = tb.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.03)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            v = cells[i][j]
            tf = cell.text_frame
            if isinstance(v, tuple):
                cell.fill.solid()
                set_color(cell.fill.fore_color, D_LIGHT if i == j else "FBE3D3")
                for q, (word, size, strong) in enumerate([(f"{v[0]:,}", 30, True), (v[1], 20, False)]):
                    p = tf.paragraphs[0] if q == 0 else tf.add_paragraph()
                    p.alignment, p.line_spacing = PP_ALIGN.CENTER, 0.85
                    rn = p.add_run()
                    rn.text = word
                    rn.font.size, rn.font.bold = Pt(size), strong
                    set_color(rn.font.color, C.TEXT_1)
                for side in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):                              # white gap between cells
                    tcPr = cell._tc.get_or_add_tcPr()
                    ln = etree.Element(qn(side), w=str(int(Pt(4))))
                    sf = etree.SubElement(ln, qn("a:solidFill"))
                    etree.SubElement(sf, qn("a:schemeClr")).set("val", "bg1")
                    tcPr.insert(["a:lnL", "a:lnR", "a:lnT", "a:lnB"].index(side), ln)
            else:
                cell.fill.background()
                p = tf.paragraphs[0]
                p.alignment, p.line_spacing = PP_ALIGN.CENTER, 0.85
                rn = p.add_run()
                rn.text = v
                rn.font.size = Pt(20)
                set_color(rn.font.color, C.TEXT_1)
    x0 += tw + (wg if k == 1 else ng)
caption(CX, ys + FT + 0.46 + sum(MH) + 0.10, CW, 2,
        f"**LR errors cost {100 * sv23:.0f}% less than persistence in 2023 and {100 * sv24:.0f}% less in unseen 2024.** One missed spike counts as "
        "five false alarms (5:1). LR misses fewer spikes but raises more false alarms.", "Confusion")

# ---------------------------------------------------------------------
# Right column: fairness audit, limitations, policy takeaways
# ---------------------------------------------------------------------
RX, RW = XR + IN, WR - 2 * IN
H_LIM, H_POL = 3.58, 5.36
H_FAIR = BOTTOM - TOP - H_LIM - H_POL - 2 * VGAP
y = panel(XR, TOP, WR, H_FAIR, "Fairness audit", "Fairness Audit")
fch = (TOP + H_FAIR - PAD - y - 2 * FT - 0.10 - 2 * (3 * LINE + 0.04)) / 2

# false-alarm rate by tier, with 95% CIs
fig_title(RX, y, RW, "False alarms by city tier, Sep–Dec")
SETS = [("(1) initial, Sep-Dec 2023", "2023", C.ACCENT_1), ("(2b) zero-shot, Sep-Dec 2024", "2024 zero-shot", C.ACCENT_2),
        ("(3a) re-trained, Sep-Dec 2024", "2024 re-trained", C.ACCENT_3)]
data = CategoryChartData()
data.categories = ["Tier 1 metro", "Tier 2 large", "Tier 3 small"]
ci = []
for s_, lab, _ in SETS:
    e = gc[(gc.setting == s_) & (gc.metric == "fpr")].set_index("group").loc[[T1, T2, T3]]
    data.add_series(lab, [100 * v for v in e.estimate])
    ci.append((100 * (e.ci_high - e.estimate), 100 * (e.estimate - e.ci_low)))
ch = new_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, data, RX, y + FT, RW, fch, "Tier false-alarm chart",
               "False-alarm rates with 95 percent confidence intervals for three city-size tiers in 2023, 2024 zero-shot and 2024 re-trained. The intervals overlap.")
plot = ch.plots[0]
plot.gap_width, plot.overlap = 70, -8
for s, (_, _, col), (plus, minus) in zip(plot.series, SETS, ci):
    s.format.fill.solid()
    set_color(s.format.fill.fore_color, col)
    s.invert_if_negative = False
    eb = etree.Element(qn("c:errBars"))
    etree.SubElement(eb, qn("c:errBarType")).set("val", "both")
    etree.SubElement(eb, qn("c:errValType")).set("val", "cust")
    etree.SubElement(eb, qn("c:noEndCap")).set("val", "0")
    for tag, vals in (("c:plus", plus), ("c:minus", minus)):
        lit = etree.SubElement(etree.SubElement(eb, qn(tag)), qn("c:numLit"))
        etree.SubElement(lit, qn("c:formatCode")).text = "General"
        etree.SubElement(lit, qn("c:ptCount")).set("val", "3")
        for i, v in enumerate(vals):
            pt = etree.SubElement(lit, qn("c:pt"), idx=str(i))
            etree.SubElement(pt, qn("c:v")).text = f"{float(v):.4f}"
    ln = etree.SubElement(etree.SubElement(eb, qn("c:spPr")), qn("a:ln"), w=str(int(Pt(2.25))))
    etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:schemeClr")).set("val", "tx1")
    s._element.find(qn("c:cat")).addprevious(eb)
style_any(ch.category_axis, None)
ch.category_axis.has_major_gridlines = False
style_axis(ch.value_axis, "Rate (%)", 0, 24, 8, "0")
plot_box(ch, RW, fch, bottom=0.58)
yc = y + FT + fch
caption(RX, yc, RW, 3, "**Re-training did not clearly change the tier gaps** (one threshold, 95% CIs). "
        "Zero-shot: not re-trained. Tiers use census population.", "Tier")

# Pareto trade-off
for m_ in ["LR full", "RF full"]:                                    # "cost jumps below a gap of about 0.02"
    fr_ = pa[(pa.model == m_) & pa.pareto].sort_values("eo_diff")
    assert fr_[fr_.eo_diff >= 0.015].cost_per_1000.max() < 100 < 140 < fr_[fr_.eo_diff < 0.015].cost_per_1000.min()
yp = yc + 3 * LINE + 0.04 + 0.10
fig_title(RX, yp, RW, "Fairness trade-off curve")
ser, look, hidden = [], [], []
PAIR = [("LR full", "LR", C.ACCENT_1, None), ("RF full", "RF", C.ACCENT_3, MSO_LINE_DASH_STYLE.SQUARE_DOT)]
for m, lab, col, dash in PAIR:
    fr = pa[(pa.model == m) & pa.pareto].sort_values("eo_diff")
    gx, gy = fr.eo_diff.to_numpy(), fr.cost_per_1000.to_numpy()
    sx = np.r_[[gx[0]], np.repeat(gx[1:], 2)]                      # steps: keep the cost until the next gap value
    sy = np.r_[np.repeat(gy[:-1], 2), [gy[-1]]]
    ser.append((lab, sx, sy))
    look.append(dict(color=col, width=3.5, dash=dash))
for meth, mk, label_ in [("single threshold", XL_MARKER_STYLE.CIRCLE, "One threshold"), ("threshold per tier", XL_MARKER_STYLE.DIAMOND, "Per tier")]:
    for m, lab, col, _ in PAIR:
        q = pa[(pa.model == m) & (pa.method == meth)]
        ser.append((label_ if m == "LR full" else f"{label_} (RF)", q.eo_diff, q.cost_per_1000))
        look.append(dict(color=col, marker=mk, size=22, hollow=True))
        if m == "RF full":
            hidden.append(len(ser) - 1)
for m, lab, col, _ in PAIR:
    oth = pa[(pa.model == m) & ~pa.method.isin(["single threshold", "threshold per tier"])]
    ser.append((f"{lab} other rules", oth.eo_diff, oth.cost_per_1000))
    look.append(dict(color=col, marker=XL_MARKER_STYLE.SQUARE, size=9))
    hidden.append(len(ser) - 1)
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES, xy_data(ser), RX, yp + FT, RW, fch, "Pareto chart",
               "Cost against the equalized-odds gap between city tiers for every threshold rule of logistic regression and random forest. "
               "The cost stays nearly flat down to a gap of about 0.02 and then rises steeply.")
for i, kw in enumerate(look):
    xy_series(ch, i, **kw)
hide_legend_entries(ch, hidden)
style_axis(ch.category_axis, "Equalized-odds gap between tiers", 0, 0.12, 0.04, "0.00", grid=False)
style_axis(ch.value_axis, "Cost per 1,000", 60, 180, 40, "0")
plot_box(ch, RW, fch, right=0.45, bottom=0.94)
caption(RX, yp + FT + fch, RW, 3, "**Cost jumps below a gap of about 0.02.** Out-of-fold training data, 5:1 cost ratio. "
        "Squares show the other threshold rules.", "Pareto")

# limitations
YL = TOP + H_FAIR + VGAP
y = panel(XR, YL, WR, H_LIM, "Limitations", "Challenges & Limitations")
pw = (WR - 2 * px0 - 2 * pg) / 3
ph = H_LIM - BAR - 2 * PAD - 0.03
for k, (kind, lines, descr) in enumerate([
        ("weather", ["Modelled air,", "weather not", "from forecasts"], "Sun and cloud icon"),
        ("calendar", ["Wide CIs: about", "18 weeks per", "test season"], "Calendar icon"),
        ("clipboard", ["Pilot proposed,", "but not yet", "tested"], "Clipboard icon")]):
    x = XR + px0 + k * (pw + pg)
    pill(x, y, pw, ph, f"Limitation pill {k + 1}")
    icon(x + pw / 2, y + 0.24, kind, descr)
    text(x, y + 1.16, pw, 3 * LINE + 0.04, lines, 24, f"Limitation {k + 1} text", align=PP_ALIGN.CENTER, spacing=0.95)

# policy takeaways
YP = YL + H_LIM + VGAP
y = panel(XR, YP, WR, BOTTOM - YP, "Policy takeaways", "Key Policy Takeaways")
text(RX, y + 0.02, RW, BOTTOM - PAD - y - 0.02,
     ["**Issue a next-day advisory per city.** An official decides on closures and logs overrides.",
      f"**Re-calibrate every winter.** In late 2024, LR predicted {100 * cal24.mean_predicted:.1f}% spike days, but {100 * cal24.observed_rate:.1f}% occurred.",
      "**Audit fairness by tier every season.** Re-chosen tier thresholds widened the alert-rate gap.",
      "**Treat satellite gaps as missing, not zero fires.** VIIRS had no detections on 3–5 November 2024.",
      "**Control fires at the source.** Fire counts added no skill to the final model."],
     24, "Policy bullets", bullet="dot", after=4, spacing=0.95)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
words = sum(len(p.text.split()) for sh in slide.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs)
print(f"wrote {OUT.relative_to(ROOT)}: {len(slide.shapes)} objects, {words} words in text boxes and diagram")
