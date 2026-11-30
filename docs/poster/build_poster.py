"""Builds the A1 poster as an editable PowerPoint file (594 x 841 mm, portrait).

Text boxes, the pipeline diagram, the confusion matrices and all five charts are native PowerPoint objects, so
the team can edit them. The map is the only image (figures/fig_m06_poster_map.png from make_figures_m6.py).
Every number comes from docs/tables/*.csv, m4_params.json or m5_params.json, and the claims are asserted below.

Sizes: title 85 pt, section headings 36 pt, body text 24 pt or more, chart, table and diagram text 20 pt or more.
Colours: the Okabe-Ito palette of src/plotting.py for data, set as the theme colours of the file.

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
FONT = "Calibri"
NAVY, TINT, GREY, MID = "17324D", "EDF2F6", "8C8C8C", "5A5A5A"
BLUE, VERM, GREEN, AMBER, PURPLE, SKY = (c.lstrip("#") for c in P.CAT_COLORS)
C = MSO_THEME_COLOR
THEME = {"dk1": "191919", "lt1": "FFFFFF", "dk2": NAVY, "lt2": TINT, "accent1": BLUE, "accent2": VERM, "accent3": GREEN,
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
# File set-up: A1 page, theme colours and fonts, no image resampling
# ---------------------------------------------------------------------
prs = Presentation()
prs.slide_width, prs.slide_height = Mm(594), Mm(841)
W, H = 594 / 25.4, 841 / 25.4                        # inches
M = 0.75
CW = W - 2 * M
prs.core_properties.title = "Forecasting Trans-Boundary Smog Spikes in Punjab (A1 poster)"
prs.core_properties.author = "Munir Tariq, Ismail Nooruddin, Bilal Ayub"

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


def heading(x, y, w, number, words):
    c = shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(0.66), Inches(0.66))
    c.name, c.shadow.inherit = f"Section {number} marker", False
    c.fill.solid()
    set_color(c.fill.fore_color, C.TEXT_2)
    c.line.fill.background()
    c.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_text(c.text_frame, [str(number)], 32, color=C.BACKGROUND_1, bold=True, align=PP_ALIGN.CENTER)
    text(x + 0.85, y, w - 0.85, 0.66, words, 36, f"Section {number} heading", anchor=MSO_ANCHOR.MIDDLE, color=C.TEXT_2, bold=True)


def node(x, y, w, h, lines, fill, name, line=MID):
    sh = block(x, y, w, h, fill, name, radius=0.12, line=line)
    sh.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    fill_text(sh.text_frame, [f"**{lines[0]}**"] + lines[1:], 22, align=PP_ALIGN.CENTER, spacing=0.95)
    return sh


def arrow(x1, y1, x2, y2, name):
    cn = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.name = name
    cn.line.width = Pt(3)
    set_color(cn.line.color, MID)
    etree.SubElement(cn.line._get_or_add_ln(), qn("a:tailEnd")).attrib.update({"type": "triangle", "w": "med", "len": "med"})
    etree.SubElement(cn._element.spPr, qn("a:effectLst"))          # no theme shadow: PowerPoint exports shadows as images


def panel_title(x, y, w, title, sub, name):
    text(x, y, w, 0.48, title, 28, f"{name} title", anchor=MSO_ANCHOR.BOTTOM, color=C.TEXT_2, bold=True)
    text(x, y + 0.50, w, 0.42, sub, 24, f"{name} period", color=MID)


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


def xy_data(series):
    data = XyChartData()
    for name, xs, ys in series:
        s = data.add_series(name)
        for a, b in zip(xs, ys):
            s.add_data_point(float(a), float(b))
    return data


# ---------------------------------------------------------------------
# Header and main finding
# ---------------------------------------------------------------------
t = shapes.title
t.name = "Title"
t.left, t.top, t.width, t.height = (Inches(v) for v in (M, 0.45, CW, 2.50))
t.text_frame.vertical_anchor = MSO_ANCHOR.TOP
fill_text(t.text_frame, ["Forecasting Trans-Boundary"], 85, color=C.TEXT_2, bold=True, align=PP_ALIGN.LEFT, spacing=0.85)
t.text_frame.paragraphs[0].add_line_break()                       # a line break, not a new paragraph, keeps it one title
t2 = t.text_frame.paragraphs[0].add_run()
t2.text, t2.font.size, t2.font.bold = "Smog Spikes in Punjab", Pt(85), True
set_color(t2.font.color, C.TEXT_2)
text(M, 2.98, CW, 0.56, "A fairness-audited alert for 11 cities in Pakistan and India, tested on an unseen 2024 season", 33, "Subtitle", color=C.TEXT_1)
text(M, 3.56, CW, 0.48, "**Munir Tariq, Ismail Nooruddin, Bilal Ayub**   Data Science for Social Good, Habib University, Karachi, Pakistan", 27, "Authors", color=MID)

KY, KH = 4.22, 2.50
block(M, KY, CW, KH, C.TEXT_2, "Main finding panel", radius=0.16)
text(M + 0.4, KY + 0.22, 8.4, 0.45, "Main finding (September–December, 5:1 cost ratio)", 26, "Main finding label", color=C.BACKGROUND_2)
text(M + 0.4, KY + 0.74, 8.4, 1.62,
     f"A two-input alert ranks days about as well as persistence, but its errors cost {100 * sv23:.0f}% less in 2023 and {100 * sv24:.0f}% less in unseen 2024.",
     33, "Main finding", color=C.BACKGROUND_1, bold=True, spacing=0.92)
tiles = [("11", "cities in two countries"), (f"{n_tot:,}", "city-days, 2022 to 2024"),
         (f"{lr24.pr_auc:.3f}", f"PR-AUC in 2024 (persistence: {pe24.pr_auc:.3f})"),
         (f"−{100 * sv24:.0f}%", "cost of errors against persistence, 2024")]
tx, tw = M + 9.15, 3.12
for k, (big, small) in enumerate(tiles):
    text(tx + k * tw, KY + 0.20, tw - 0.2, 1.05, big, 60, f"Key number {k + 1}", anchor=MSO_ANCHOR.BOTTOM, color=C.BACKGROUND_1, bold=True)
    text(tx + k * tw, KY + 1.33, tw - 0.2, 0.90, small, 24, f"Key number {k + 1} label", color=C.BACKGROUND_2, spacing=0.95)

# ---------------------------------------------------------------------
# 1 Problem statement (left) and 2 Data pipeline (right)
# ---------------------------------------------------------------------
Y1, GAP = 6.96, 0.70
colw = (CW - GAP) / 2
x1, x2 = M, M + colw + GAP
heading(x1, Y1, colw, 1, "Problem Statement")
text(x1, Y1 + 0.86, colw, 2.16,
     ["Each winter, crop-fire smoke and city emissions collect on both sides of the Punjab border.",
      "A missed spike leaves people exposed. A false alarm stops school and work.",
      "**Can a next-day alert stay accurate and fair in a new year?**",
      "The work serves SDG 3 (health), SDG 11 (cities) and SDG 13 (climate)."],
     24, "Problem bullets", bullet="dot", after=3, spacing=0.95)
fig_info = json.loads((ROOT / "docs/manuscript/figure_text_m6.json").read_text(encoding="utf-8"))
map_w, map_h = fig_info["poster_map_in"]
assert abs(map_w - colw) < 0.02, f"the map is {map_w} in wide, and the column is {colw:.2f} in"
pic = shapes.add_picture(str(MAP), Inches(x1), Inches(Y1 + 3.02), width=Inches(map_w))
pic.name = "Fire map"
alt(pic, "Map of the 11 study cities with VIIRS crop-fire detections in Pakistan and India, October to November 2023, the border, "
         "disputed lines and the area upwind of Lahore on 29 October 2023.")

text(x1 + 7.45, Y1 + 3.02 + 3.95, map_w - 7.45, 2.0,
     ["Fires: October–November 2023.", "Cone: area upwind on 29 October 2023 (±45°, 300 km)."], 24, "Map note", color=MID, after=4, spacing=0.95)

heading(x2, Y1, colw, 2, "Data Pipeline")
d0, bw, bg = Y1 + 0.95, (colw - 2 * 0.40) / 3, 0.40
xs = [x2 + k * (bw + bg) for k in range(3)]
ROWS = {"src": (0.0, 0.92), "rec": (1.26, 0.62), "day": (2.22, 1.28), "mas": (3.84, 0.92), "mod": (5.10, 0.92)}
R = lambda k: (d0 + ROWS[k][0], ROWS[k][1])
for x, lines in zip(xs, [["Air quality", "CAMS, hourly"], ["Weather", "Open-Meteo, hourly"], ["Fires", "VIIRS, 375 m"]]):
    node(x, R("src")[0], bw, R("src")[1], lines, C.BACKGROUND_1, f"Source: {lines[0]}")
wide = node(x2, R("rec")[0], colw, R("rec")[1], ["Rename columns, shift times to UTC+5, use one date window"], "F2F2F2", "Schema step")
for r in wide.text_frame.paragraphs[0].runs:
    r.font.bold = False
for x, lines in zip(xs, [["Smog index", "spike label from", "frozen thresholds"], ["Daily weather", "mean wind, rain,", "stagnation"],
                         ["Fire counts", "by upwind cone,", "radius and origin"]]):
    node(x, R("day")[0], bw, R("day")[1], lines, "F2F2F2", f"Daily table: {lines[0]}")
node(x2, R("mas")[0], colw, R("mas")[1], ["Join on city, country and date", f"{n_tot:,} city-days × {p_tot} columns"], "E3EFF7", "Master table")
hw = (colw - 1.0) / 2
node(x2, R("mod")[0], hw, R("mod")[1], [f"{n_feat} features, day t", "index, fires, weather, place"], "E3EFF7", "Features")
node(x2 + hw + 1.0, R("mod")[0], hw, R("mod")[1], ["Target, day t + 1", "spike or no spike"], "FBE9DD", "Target")
for k, x in enumerate(xs):
    cx = x + bw / 2
    for a, b in [("src", "rec"), ("rec", "day"), ("day", "mas")]:
        arrow(cx, sum(R(a)), cx, R(b)[0], f"Arrow {a} to {b} {k + 1}")
arrow(xs[1] + bw, R("day")[0] + 0.64, xs[2], R("day")[0] + 0.64, "Arrow: daily wind sets the fire cone")
for k, cx in enumerate([x2 + hw / 2, x2 + 1.5 * hw + 1.0]):
    arrow(cx, sum(R("mas")), cx, R("mod")[0], f"Arrow master to model {k + 1}")
arrow(x2 + hw, R("mod")[0] + 0.46, x2 + hw + 1.0, R("mod")[0] + 0.46, "Arrow: features predict target")
text(x2, d0 + 6.26, colw, 2.46,
     ["**Spike:** the smog index reaches the 90th percentile of the city's October–March training days.",
      "**Frozen labels:** 2024 uses the 2022–23 thresholds.",
      "**No leakage:** tests hold out whole weeks, with purge and embargo.",
      "**Final model (LR):** logistic regression on two inputs, today's index margin and mean temperature.",
      ], 24, "Data bullets", bullet="dot", after=3, spacing=0.95)

# ---------------------------------------------------------------------
# 3 Modeling and fairness audit: six panels
# ---------------------------------------------------------------------
Y3 = 16.72
heading(M, Y3, CW, 3, "Modeling & Fairness Audit")
PG = 0.55
pw = (CW - 2 * PG) / 3
px_ = [M + k * (pw + PG) for k in range(3)]
ROW1, TH, CHH = Y3 + 0.74, 0.98, 4.02
ROW2 = ROW1 + TH + CHH + 0.10

# (a) ROC, 2024
panel_title(px_[0], ROW1, pw, "Ranking skill is level", "ROC (AUC), Sep–Dec 2024. Markers: alerts", "ROC")
roc24 = roc[roc.season == "Sep-Dec 2024"]
ser = [(f"{lab} ({r_.roc_auc:.3f})", roc24[roc24.model == m].fpr, roc24[roc24.model == m].tpr)
       for lab, m, r_ in [("Persistence", "Persistence", pe24), ("LR", "LR full", lr24), ("RF", "RF full", rf24)]]
ser += [("Chance", [0, 1], [0, 1])]
op = lambda r_: ([r_.fp / (r_.fp + r_.tn)], [r_.tp / (r_.tp + r_.fn)])
ser += [("LR alert", *op(lr24)), ("Persistence alert", *op(pe24))]
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, xy_data(ser), px_[0], ROW1 + TH, pw, CHH, "ROC chart",
               "ROC curves of persistence, logistic regression and random forest for September to December 2024. The three curves almost overlap. "
               "The logistic regression alert catches more spikes and raises more false alarms than the persistence alert.")
xy_series(ch, 0, C.TEXT_1, width=4)
xy_series(ch, 1, C.ACCENT_1, width=4)
xy_series(ch, 2, C.ACCENT_3, width=3, dash=MSO_LINE_DASH_STYLE.DASH)
xy_series(ch, 3, GREY, width=1.5)
xy_series(ch, 4, C.ACCENT_1, marker=XL_MARKER_STYLE.CIRCLE, size=17)
xy_series(ch, 5, C.TEXT_1, marker=XL_MARKER_STYLE.DIAMOND, size=17)
ch.legend.position = XL_LEGEND_POSITION.RIGHT                     # leaves a nearly square plot
hide_legend_entries(ch, [3, 4, 5])
style_axis(ch.category_axis, "False-alarm rate", 0, 1, 0.5, "0.0", grid=False)
style_axis(ch.value_axis, "Recall", 0, 1, 0.5, "0.0")

# (b) confusion matrices, 2024
panel_title(px_[1], ROW1, pw, f"LR misses {int(lr24.fn)} spikes, not {int(pe24.fn)}",
            f"Sep–Dec 2024. False alarms: {int(lr24.fp)}, not {int(pe24.fp)}", "Confusion")
tg = 0.40
tw_ = (pw - tg) / 2
for k, (name, r_) in enumerate([("Persistence", pe24), ("LR alert (zero-shot)", lr24)]):
    x0 = px_[1] + k * (tw_ + tg)
    text(x0, ROW1 + TH + 0.02, tw_, 0.42, name, 24, f"{name} matrix title", bold=True, align=PP_ALIGN.CENTER)
    gf = shapes.add_table(3, 3, Inches(x0), Inches(ROW1 + TH + 0.50), Inches(tw_), Inches(3.36))
    gf.name = f"{name} confusion matrix"
    alt(gf, f"{name}: {int(r_.tp)} spikes caught, {int(r_.fn)} missed, {int(r_.fp)} false alarms, {int(r_.tn):,} clear days without an alert.")
    tb = gf.table
    tblPr = tb._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tblPr.set(a, "0")
    tblPr.find(qn("a:tableStyleId")).text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"          # no style, no grid
    cols = [0.92, (tw_ - 0.92) / 2, (tw_ - 0.92) / 2]
    for j, cw_ in enumerate(cols):
        tb.columns[j].width = Inches(cw_)
    for i, rh in enumerate([0.46, 1.45, 1.45]):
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
                set_color(cell.fill.fore_color, "DCEBF5" if i == j else "FBE3D3")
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

# (c) cost curve, 2023
panel_title(px_[2], ROW1, pw, f"LR costs less from {cheaper.min()}:1 upwards", "Cost per 1,000 city-days, Sep–Dec 2023", "Cost")
ser = [(lab, cc[cc.model == m].ratio, cc[cc.model == m].cost_per_1000)
       for lab, m in [("DT, RF and HGB", "DT full"), ("RF", "RF full"), ("HGB", "HGB full"), ("Persistence", "Persistence"), ("LR", "LR full")]]
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS, xy_data(ser), px_[2], ROW1 + TH, pw, CHH, "Cost chart",
               "Cost per 1,000 city-days for cost ratios from 1:1 to 20:1. Persistence costs more than logistic regression from 2:1 upwards. "
               "Decision tree, random forest and gradient boosting lie close to logistic regression.")
for i, dash in enumerate([MSO_LINE_DASH_STYLE.DASH, MSO_LINE_DASH_STYLE.ROUND_DOT, MSO_LINE_DASH_STYLE.DASH_DOT]):
    xy_series(ch, i, GREY, width=2.25, dash=dash)
xy_series(ch, 3, C.TEXT_1, width=4.5)
xy_series(ch, 4, C.ACCENT_1, width=4.5)
hide_legend_entries(ch, [1, 2])
style_axis(ch.category_axis, "Missed spike : false alarm cost ratio", 0, 20, 5, '[=0]"";0":1"', grid=False)
style_axis(ch.value_axis, "Cost per 1,000", 0, 600, 200, "0")

# (d) label shift
nov = months[months.m == 11].iloc[0]
panel_title(px_[0], ROW2, pw, f"Spikes rose from {100 * sm_all.rate_ref:.1f}% to {100 * sm_all.rate_new:.1f}%",
            "Sep–Dec city-days. The chart has all months", "Label shift")
data = CategoryChartData()
data.categories = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
data.add_series("Aug 2022–Dec 2023", [100 * v for v in months.rate_ref])
data.add_series("2024", [100 * v for v in months.rate_new])
ch = new_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, data, px_[0], ROW2 + TH, pw, CHH, "Label shift chart",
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
        etree.SubElement(ml, qn("c:x")).set("val", "-0.03")
        etree.SubElement(ml, qn("c:y")).set("val", "0")
style_any(ch.category_axis, None)
ch.category_axis.has_major_gridlines = False
cax = ch.category_axis._element                                  # every second month name, so the names stay horizontal
skip = etree.Element(qn("c:tickLblSkip"))
skip.set("val", "2")
anchor = cax.find(qn("c:noMultiLvlLbl"))
anchor.addprevious(skip) if anchor is not None else cax.append(skip)
style_axis(ch.value_axis, "Days (%)", 0, 60, 20, "0")

# (e) false-alarm rate by tier, with 95% CIs
panel_title(px_[1], ROW2, pw, "No clear change in tier gaps", "False-alarm rate, one threshold (95% CI)", "Tier")
SETS = [("(1) initial, Sep-Dec 2023", "2023", C.ACCENT_1), ("(2b) zero-shot, Sep-Dec 2024", "2024 zero-shot", C.ACCENT_2),
        ("(3a) re-trained, Sep-Dec 2024", "2024 re-trained", C.ACCENT_3)]
data = CategoryChartData()
data.categories = ["Tier 1 metro", "Tier 2 large", "Tier 3 small"]
ci = []
for s_, lab, _ in SETS:
    e = gc[(gc.setting == s_) & (gc.metric == "fpr")].set_index("group").loc[[T1, T2, T3]]
    data.add_series(lab, [100 * v for v in e.estimate])
    ci.append((100 * (e.ci_high - e.estimate), 100 * (e.estimate - e.ci_low)))
ch = new_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, data, px_[1], ROW2 + TH, pw, CHH, "Tier false-alarm chart",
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

# (f) Pareto trade-off
for m_ in ["LR full", "RF full"]:                                    # "cost jumps below a gap of about 0.02"
    fr_ = pa[(pa.model == m_) & pa.pareto].sort_values("eo_diff")
    assert fr_[fr_.eo_diff >= 0.015].cost_per_1000.max() < 100 < 140 < fr_[fr_.eo_diff < 0.015].cost_per_1000.min()
panel_title(px_[2], ROW2, pw, "Cost jumps below a gap of about 0.02", "Out-of-fold training data, 5:1 cost ratio", "Pareto")
ser, look, hidden = [], [], []
PAIR = [("LR full", "LR", C.ACCENT_1, None), ("RF full", "RF", C.ACCENT_3, MSO_LINE_DASH_STYLE.DASH)]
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
ch = new_chart(XL_CHART_TYPE.XY_SCATTER_LINES, xy_data(ser), px_[2], ROW2 + TH, pw, CHH, "Pareto chart",
               "Cost against the equalized-odds gap between city tiers for every threshold rule of logistic regression and random forest. "
               "The cost stays nearly flat down to a gap of about 0.02 and then rises steeply.")
for i, kw in enumerate(look):
    xy_series(ch, i, **kw)
hide_legend_entries(ch, hidden)
style_axis(ch.category_axis, "Equalized-odds gap between tiers", 0, 0.12, 0.04, "0.00", grid=False)
style_axis(ch.value_axis, "Cost per 1,000", 60, 180, 40, "0")

# ---------------------------------------------------------------------
# 4 Policy takeaways
# ---------------------------------------------------------------------
Y4 = 27.92
PH = H - 0.45 - Y4
block(M - 0.25, Y4, CW + 0.5, PH, C.BACKGROUND_2, "Policy panel", radius=0.16)
heading(M + 0.15, Y4 + 0.24, CW - 0.3, 4, "Key Policy Takeaways")
lw = 13.35
text(M + 0.15, Y4 + 1.12, lw, PH - 1.25,
     ["**Issue a next-day advisory for each city.** An official decides on closures and logs overrides.",
      f"**Re-calibrate before every winter.** In late 2024, the alert predicted {100 * cal24.mean_predicted:.1f}% spike days, but {100 * cal24.observed_rate:.1f}% occurred.",
      "**Audit fairness by city tier every season.** Re-chosen thresholds for each tier widened the gap in alert rates.",
      "**Treat satellite gaps as missing data, not as zero fires.** VIIRS had no detections on 3–5 November 2024.",
      "**Control fires at the source.** Fire counts added no skill to the final model."],
     25, "Policy takeaways", bullet="num", after=5, spacing=0.95)
rx = M + 0.15 + lw + 0.65
rw = CW - 0.3 - lw - 0.65
text(rx, Y4 + 1.12, rw, PH - 1.25,
     ["**Limits:** modelled air quality, observed (not forecast) weather, wide CIs (about 18 weeks per test) and an untested pilot.",
      "**Data:** Open-Meteo (CAMS, weather), NASA FIRMS, census and Natural Earth.",
      "**Models:** decision tree (DT), random forest (RF), gradient boosting (HGB). **Persistence:** tomorrow repeats today."],
     24, "Limits and sources", after=6, spacing=0.95)

OUT.parent.mkdir(parents=True, exist_ok=True)
prs.save(OUT)
words = sum(len(p.text.split()) for sh in slide.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs)
print(f"wrote {OUT.relative_to(ROOT)}: {len(slide.shapes)} objects, {words} words in text boxes and diagram")
