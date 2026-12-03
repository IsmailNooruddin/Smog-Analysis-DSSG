"""Figures and diagrams of the final paper, plus the data behind the poster charts.

Output, per figure: figures/fig_m06_paper_<n>_<name>.svg (vector, embedded in the paper) and the same
name as a 600 dpi PNG (fallback). Also figures/fig_m06_poster_map.png for the poster.

Rules (docs: DECISIONS.md, rows V1-V7):
- Every figure is drawn at its final size: 3.45 in (one column) or 7.1 in (full width). Axis labels are
  8 pt Times New Roman, and no text is smaller than 7 pt. Captions replace titles.
- Plotted values come from docs/tables/*.csv. Counts and dates in the diagrams come from the tables or
  src/config.py. The map is the only exception: its points come from the raw VIIRS files, through the
  same filters as the project data (src/ingest.py).
- Colours are the Okabe-Ito palette of src/plotting.py, checked with the dataviz palette validator.
  HGB (amber, below 3:1 contrast) always has its own marker shape and a direct label.
- check_layout() stops the script when text overlaps text, a line runs through a label, a legend covers
  data, text leaves its box or the figure, or text is too small.
- Nothing is refitted. The saved models are only scored, and their scores must equal
  docs/tables/m5_three_way_counts.csv.

Run from the repository root:
    python docs/manuscript/make_figures_m6.py
"""
import json
import os
import sys
from pathlib import Path

import joblib
import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch, Rectangle  # noqa: E402
from sklearn.metrics import roc_curve  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
from src import config as C  # noqa: E402
from src import evaluate as EV  # noqa: E402
from src import ingest as IG  # noqa: E402
from src import modeling as MD  # noqa: E402
from src import plotting as P  # noqa: E402

T = ROOT / "docs" / "tables"
OUT = ROOT / "figures"
TEXT_OUT = ROOT / "docs" / "manuscript" / "figure_text_m6.json"
COL_W, FULL_W = 3.45, 7.1
MIN_PT = 7.0
TARGET = "target_spike_h1"

BLUE, VERM, GREEN, AMBER = P.CAT_COLORS[:4]
INK, INK2, AXIS, GRID, CONTEXT = "#191919", "#444444", "#8A8A8A", "#E7E7E7", "#9A9A9A"
MODEL = {"Persistence": (INK, "D"), "LR full": (BLUE, "o"), "RF full": (GREEN, "s"), "HGB full": (AMBER, "^")}
SHORT = {"Persistence": "Persistence", "LR full": "LR", "DT full": "DT", "RF full": "RF", "HGB full": "HGB"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
T1, T2, T3 = "Tier 1 metro (≥ 3 M)", "Tier 2 large (1–3 M)", "Tier 3 small (< 1 M)"
TINT = {"source": "#FFFFFF", "process": "#F2F2F2", "data": "#E3EFF7", "target": "#FBE9DD", "month": "#E2F3EC"}

mpl.rcParams.update({
    "font.family": "Times New Roman", "mathtext.fontset": "stix", "font.size": 8,
    "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.5,
    "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.edgecolor": AXIS, "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "grid.linestyle": "-", "axes.axisbelow": True,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "lines.linewidth": 1.5, "lines.solid_capstyle": "round", "legend.frameon": False, "legend.handlelength": 1.6,
    "legend.columnspacing": 1.0, "legend.handletextpad": 0.5, "legend.borderaxespad": 0.0, "legend.borderpad": 0.0,
    "figure.facecolor": "white", "savefig.facecolor": "white", "svg.fonttype": "path", "svg.hashsalt": "m6",
})

figure_text = {}


def tab(name, **kw):
    return pd.read_csv(T / f"{name}.csv", **kw)


# ---------------------------------------------------------------------
# Layout checks
# ---------------------------------------------------------------------
def _texts(fig):
    """Every text that is really drawn: ticks inside the view, labels, legends, annotations."""
    out = []
    for ax in fig.axes:
        if not ax.get_visible():
            continue
        if ax.axison:
            for axis in (ax.xaxis, ax.yaxis):
                for tick in axis._update_ticks():
                    if tick.label1.get_visible() and tick.label1.get_text().strip():
                        out.append((tick.label1, "tick", ax))
                if axis.label.get_text().strip():
                    out.append((axis.label, "label", ax))
        for t in (ax.title, ax._left_title, ax._right_title):
            if t.get_text().strip():
                out.append((t, "title", ax))
        out += [(t, "text", ax) for t in ax.texts if t.get_visible() and t.get_text().strip()]
        if ax.get_legend() is not None:
            out += [(t, "legend", ax) for t in ax.get_legend().get_texts()]
    out += [(t, "figtext", None) for t in fig.texts if t.get_text().strip()]
    for lg in fig.legends:
        out += [(t, "legend", None) for t in lg.get_texts()]
    return out


def _dense(xy, step=1.5):
    """Points along a display-space polyline, at most `step` pixels apart."""
    xy = np.asarray(xy, float)
    xy = xy[np.isfinite(xy).all(axis=1)]
    if len(xy) < 2:
        return xy
    parts = []
    for a, b in zip(xy[:-1], xy[1:]):
        n = max(2, int(np.hypot(*(b - a)) / step) + 1)
        parts.append(a + (b - a) * np.linspace(0, 1, n)[:, None])
    return np.vstack(parts)


def _data_points(ax, lines_only=False):
    """Display-space points covered by the data marks of one axes (clipped to the axes)."""
    pts = []
    for ln in ax.lines:
        if ln.get_gid() == "ref" or not ln.get_visible():
            continue
        xy = ln.get_transform().transform(np.column_stack([np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)]))
        if ln.get_linestyle() in ("None", "none", "", " "):
            pts.append(xy)
        else:
            if ln.get_drawstyle() == "steps-post" and len(xy) > 1:
                xy = np.vstack([[[a[0], a[1]], [b[0], a[1]]] for a, b in zip(xy[:-1], xy[1:])] + [xy[-1:]]).reshape(-1, 2)
            pts.append(_dense(xy))
    for col in () if lines_only else ax.collections:
        if col.get_gid() == "ref":
            continue
        if isinstance(col, mpl.collections.LineCollection):
            for seg in col.get_segments():
                pts.append(_dense(ax.transData.transform(seg)))
        elif isinstance(col, mpl.collections.PathCollection):
            pts.append(ax.transData.transform(np.asarray(col.get_offsets(), float)))
    for pa in () if lines_only else ax.patches:
        if isinstance(pa, Rectangle) and pa.get_gid() != "ref" and pa.get_width() and pa.get_height():
            bb = pa.get_window_extent()
            gx, gy = np.meshgrid(np.linspace(bb.x0, bb.x1, 12), np.linspace(bb.y0, bb.y1, 12))
            pts.append(np.column_stack([gx.ravel(), gy.ravel()]))
    if not pts:
        return np.empty((0, 2))
    pts = np.vstack(pts)
    b = ax.get_window_extent()
    return pts[(pts[:, 0] >= b.x0 - 1) & (pts[:, 0] <= b.x1 + 1) & (pts[:, 1] >= b.y0 - 1) & (pts[:, 1] <= b.y1 + 1)]


def check_layout(fig, name, boxes=(), min_pt=MIN_PT):
    """Raise when the figure breaks a layout rule. `boxes` holds (text, patch) pairs of the diagrams.
    Give a text the gid 'on-data' to allow it on top of data (labels inside bars). A 'map-label' may sit
    on fire points, but no border or cone line may cross it."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    items = [(t, kind, ax, mpl.text.Text.get_window_extent(t, r)) for t, kind, ax in _texts(fig)]
    w, h = fig.canvas.get_width_height()
    problems = []
    for t, kind, ax, b in items:
        s = t.get_text().replace("\n", " / ")
        if t.get_fontsize() < min_pt - 1e-6:
            problems.append(f"text below {min_pt} pt ({t.get_fontsize()}): {s!r}")
        if b.x0 < -0.5 or b.y0 < -0.5 or b.x1 > w + 0.5 or b.y1 > h + 0.5:
            problems.append(f"text outside the figure: {s!r}")
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i][3], items[j][3]
            ox, oy = min(a.x1, b.x1) - max(a.x0, b.x0), min(a.y1, b.y1) - max(a.y0, b.y0)
            if ox > 1.0 and oy > 1.5:
                problems.append(f"text overlaps text: {items[i][0].get_text()!r} and {items[j][0].get_text()!r}")
    legends = [ax.get_legend() for ax in fig.axes if ax.get_legend() is not None] + list(fig.legends)
    for ax in fig.axes:
        pts = _data_points(ax)
        if len(pts):
            for lg in legends:
                b = lg.get_window_extent(r)
                if ((pts[:, 0] > b.x0) & (pts[:, 0] < b.x1) & (pts[:, 1] > b.y0) & (pts[:, 1] < b.y1)).any():
                    problems.append(f"a legend covers data: {[t.get_text() for t in lg.get_texts()]}")
            for t, kind, tax, b in items:
                if kind == "text" and tax is ax and t.get_gid() == "map-label":       # fires may sit under a map label, lines may not
                    q = _data_points(ax, lines_only=True)
                    if ((q[:, 0] > b.x0) & (q[:, 0] < b.x1) & (q[:, 1] > b.y0 + 2) & (q[:, 1] < b.y1 - 1)).any():
                        problems.append(f"a line crosses the map label {t.get_text()!r}")
                elif kind == "text" and tax is ax and t.get_gid() != "on-data":
                    if ((pts[:, 0] > b.x0 + 1) & (pts[:, 0] < b.x1 - 1) & (pts[:, 1] > b.y0 + 1.5) & (pts[:, 1] < b.y1 - 1.5)).any():
                        problems.append(f"data runs through a label: {t.get_text()!r}")
        for ln in ax.lines:                              # reference lines must not cross labels or legends
            if ln.get_gid() != "ref":
                continue
            xy = _dense(ln.get_transform().transform(np.column_stack([np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)])))
            targets = [(t.get_text(), b) for t, kind, tax, b in items if kind == "text" and tax is ax and t.get_gid() != "on-data"]
            targets += [("legend", lg.get_window_extent(r)) for lg in legends]
            for label, b in targets:
                if len(xy) and ((xy[:, 0] > b.x0 + 0.5) & (xy[:, 0] < b.x1 - 0.5) & (xy[:, 1] > b.y0 + 1) & (xy[:, 1] < b.y1 - 1)).any():
                    problems.append(f"a reference line crosses {label!r}")
    for t, patch in boxes:
        a, b = mpl.text.Text.get_window_extent(t, r), patch.get_window_extent(r)
        if a.x0 < b.x0 + 1 or a.x1 > b.x1 - 1 or a.y0 < b.y0 + 1 or a.y1 > b.y1 - 1:
            problems.append(f"text leaves its box: {t.get_text()!r}")
    if problems:
        fig.savefig(OUT / f"_debug_{name}.png", dpi=200)
        raise SystemExit(f"{name}: layout problems (see figures/_debug_{name}.png)\n  " + "\n  ".join(sorted(set(problems))))
    dbg = OUT / f"_debug_{name}.png"
    if dbg.exists():
        dbg.unlink()
    figure_text[name] = [t.get_text() for t, kind, ax, b in items if kind != "tick" or not _is_number(t.get_text())]


def _is_number(s):
    try:
        float(s.replace("−", "-").replace(",", ""))
        return True
    except ValueError:
        return False


def save(fig, name, boxes=()):
    """Check the layout, then write the SVG and the 600 dpi PNG at the exact figure size."""
    fig.set_dpi(300)
    check_layout(fig, name, boxes)
    stem = OUT / f"fig_m06_paper_{name}"
    fig.savefig(f"{stem}.svg", dpi=600, metadata={"Date": None, "Creator": "make_figures_m6.py"})
    fig.savefig(f"{stem}.png", dpi=600)
    plt.close(fig)


def panel(ax, letter, text=None, x=0.0, y=1.03):
    """IEEE panel label above the axes: '(a) short name'."""
    ax.text(x, y, f"({letter})" + (f" {text}" if text else ""), transform=ax.transAxes, fontsize=8, fontweight="bold",
            ha="left", va="bottom", gid="on-data")


def title_at(fig, x, y, text):
    """Panel title '(a) ...' at a position in inches, so titles line up across panels."""
    w, h = fig.get_size_inches()
    fig.text(x / w, y / h, text, fontsize=8, fontweight="bold", ha="left", va="baseline")


def two_line_xticks(ax, xs, pairs, size=7):
    """X tick labels on two lines. Each line has its own baseline, so labels with and without descenders align."""
    ax.set_xticks(xs)
    ax.set_xticklabels([])
    for x, pair in zip(xs, pairs):
        for k, word in enumerate(pair):
            ax.annotate(word, (x, 0), xycoords=ax.get_xaxis_transform(), xytext=(0, -10.5 - k * (size + 1.2)),
                        textcoords="offset points", ha="center", va="baseline", fontsize=size, color=INK2, annotation_clip=False)


def two_line_yticks(ax, ys, pairs, size=7.5):
    ax.set_yticks(ys)
    ax.set_yticklabels([])
    for y, pair in zip(ys, pairs):
        for k, word in enumerate(pair):
            ax.annotate(word, (0, y), xycoords=ax.get_yaxis_transform(), xytext=(-4, 1.8 - k * (size + 1.2)),
                        textcoords="offset points", ha="right", va="baseline", fontsize=size, color=INK2, annotation_clip=False)


def inches(fig, left, bottom, width, height):
    """Axes placed in inches."""
    w, h = fig.get_size_inches()
    return fig.add_axes([left / w, bottom / h, width / w, height / h])


def canvas(fig, left=0.0, bottom=0.0, width=None, height=None):
    """A blank drawing area whose data units are inches."""
    w, h = fig.get_size_inches()
    width, height = width or w, height or h
    ax = inches(fig, left, bottom, width, height)
    ax.set(xlim=(0, width), ylim=(0, height))
    ax.axis("off")
    return ax


def box(ax, x, y, w, h, text, role, boxes, size=7.5, weight="normal"):
    """A diagram box in inches with centred text. The first line is bold when the text has several lines."""
    pa = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.04", fc=TINT[role], ec=INK2, lw=0.7, zorder=3)
    ax.add_patch(pa)
    lines = text.split("\n")
    if len(lines) > 1:
        gap = size * 1.17 / 72
        top = y + h / 2 + gap * (len(lines) - 1) / 2
        for k, s in enumerate(lines):
            t = ax.text(x + w / 2, top - k * gap, s, ha="center", va="center", fontsize=size,
                        fontweight="bold" if k == 0 else weight, zorder=4, gid="on-data")
            boxes.append((t, pa))
    else:
        t = ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, fontweight=weight, zorder=4, gid="on-data")
        boxes.append((t, pa))
    return pa


def arrow(ax, a, b, **kw):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=7, lw=0.9, color=INK2, shrinkA=0, shrinkB=0,
                                 zorder=2, **kw))


# ---------------------------------------------------------------------
# Data: score the saved models (no refit) and write the new tables
# ---------------------------------------------------------------------
params = {k: json.loads((C.CLEAN_DIR / f"{k}_params.json").read_text(encoding="utf-8")) for k in ["m3", "m4", "m5"]}
old, _ = MD.load_model_frame(horizon=1)
new, _ = MD.load_model_frame(horizon=1, path=C.CLEAN_DIR / "master_daily_m5.parquet", sealed_from=C.SEAL_M5)
train23 = old[old.split == "train"]
val23 = old[old.split == "validation"]
test24 = new[new.split == "test"]
wave24 = new[new.date >= C.NEW_WAVE_START]

three = tab("m5_three_way_counts")
SEASONS = {"Sep-Dec 2023": (val23, "(1) initial model, initial data (Sep-Dec 2023)"),
           "Sep-Dec 2024": (test24, "(2b) initial model, zero-shot, Sep-Dec 2024")}
full = MD.FEATURE_SETS["full"]
roc_rows, head = [], []
for season, (fr, setting) in SEASONS.items():
    y = fr[TARGET].to_numpy()
    for label, key in [("Persistence", None), ("LR full", "lr_full"), ("RF full", "rf_full")]:
        if key is None:
            score, yhat = MD.persistence(fr)
        else:
            thr = params["m3" if key in params["m3"]["models"] else "m4"]["models"][key]["threshold"]
            score = joblib.load(f"models/{key}.joblib").predict_proba(fr[full])[:, 1]
            yhat = (score >= thr).astype(int)
        m = EV.binary_metrics(y, score, yhat=yhat)
        ref = three[(three.setting == setting) & (three.model == label)].iloc[0]
        for k in ["tp", "fp", "tn", "fn"]:
            assert m[k] == ref[k], f"{season} {label}: {k} {m[k]} != {ref[k]}"
        for k in ["roc_auc", "pr_auc", "cost_per_1000"]:
            assert abs(m[k] - ref[k]) < 1e-4, f"{season} {label}: {k} {m[k]} != {ref[k]}"
        fpr, tpr, _ = roc_curve(y, score)
        roc_rows.append(pd.DataFrame({"season": season, "model": label, "fpr": fpr, "tpr": tpr}))
    cost = three[three.setting == setting].set_index("model")["cost_per_1000"]
    saved = cost["Persistence"] - cost["LR full"]
    head += [(season, "LR cost saving against persistence, per 1,000 city-days", saved),
             (season, "LR cost saving against persistence, share", saved / cost["Persistence"])]
head.append(("train", "share of rows at or above the city threshold today", float((train23.persist_spike == 1).mean())))
_ = EV.save_table(pd.concat(roc_rows), "m6_roc_points", index=False)
_ = EV.save_table(pd.DataFrame(head, columns=["season", "quantity", "value"]), "m6_headline", index=False)

edges = np.arange(-3.75, 1.01, 0.25)
margin = train23["persist_margin"].to_numpy()
assert edges[0] <= margin.min() and margin.max() <= edges[-1], (margin.min(), margin.max())
counts, _ = np.histogram(margin, bins=edges)
hist = pd.DataFrame({"bin_low": edges[:-1], "bin_high": edges[1:], "city_days": counts})
assert hist.city_days.sum() == len(train23) == 4246
assert hist[hist.bin_low >= 0].city_days.sum() == int((train23.persist_spike == 1).sum())
_ = EV.save_table(hist, "m6_margin_hist", index=False)
print(f"scores equal m5_three_way_counts.csv; margins {margin.min():.2f} to {margin.max():.2f}")


# ---------------------------------------------------------------------
# Map (paper Fig. 1a and the poster)
# ---------------------------------------------------------------------
def destination(lat, lon, bearing, dist_km):
    """Point reached from (lat, lon) going dist_km along a compass bearing (as in fire.ipynb)."""
    la, lo, b = np.radians(lat), np.radians(lon), np.radians(bearing)
    d = dist_km / 6371.0088
    la2 = np.arcsin(np.sin(la) * np.cos(d) + np.cos(la) * np.sin(d) * np.cos(b))
    lo2 = lo + np.arctan2(np.sin(b) * np.sin(d) * np.cos(la), np.cos(d) - np.sin(la) * np.sin(la2))
    return np.degrees(la2), np.degrees(lo2)


raw = IG.read_fire_raw(IG.fire_files([2023]))
season_fires, _ = IG.filter_fires(raw, "2023-10-01", "2023-11-30")
season_fires = season_fires[season_fires.confidence.isin(["n", "h"])]
n_fire = season_fires.origin_country.value_counts()
assert (n_fire["IN"], n_fire["PK"]) == (36389, 11512), n_fire.to_dict()   # the counts in fig_fire_study_area.png

# Example cone: Lahore, the non-stagnant Oct-Nov 2023 day with the most India-origin fires in the main cone
lhr = old[(old.city == "Lahore") & old.date.between("2023-10-01", "2023-11-30") & (old.stagnant == 0)]
ex_day = lhr.loc[lhr["fire_cnt_up45_r300_in"].idxmax(), "date"]
wind = pd.read_parquet(C.CLEAN_DIR / "wind_daily.parquet").set_index(["city", "date"])
ex_wind = float(wind.loc[("Lahore", ex_day), "wind_dir_daily_deg"])
borders = json.loads((C.DATASET_DIR / "NaturalEarth" / "ne_10m_boundary_lines_study_area.geojson").read_text(encoding="utf-8"))
CITY_LABEL = {"Islamabad": (-4, 1, "right", "bottom"), "Rawalpindi": (-4, -1, "right", "top"), "Lahore": (-4, 1, "right", "bottom"),
              "Faisalabad": (-4, 0, "right", "center"), "Sialkot": (-5, -1, "right", "center"), "Amritsar": (4, 1, "left", "bottom"),
              "Ferozepur": (-14, 1, "right", "center"), "Jalandhar": (4, 0, "left", "bottom"), "Ludhiana": (2.2, 2.8, "left", "center"),
              "Multan": (4, 2, "left", "bottom"), "Rahim Yar Khan": (3, 0, "left", "center")}
CITY_TEXT = {"Rahim Yar Khan": "Rahim\nYar Khan"}
print(f"example cone: Lahore, {ex_day:%d %b %Y}, wind from {ex_wind:.0f} degrees")


def draw_map(ax, k=1.0, dot=0.35, fs=7.0, places=None):
    """Fires, borders, cities and the Lahore cone. `k` scales lines, markers and label offsets.
    `places` replaces the label position of single cities."""
    places = {**CITY_LABEL, **(places or {})}
    halo = [patheffects.withStroke(linewidth=1.6 * k, foreground="white")]
    for origin in ["PK", "IN"]:
        pts = season_fires[season_fires.origin_country == origin]
        ax.scatter(pts.longitude, pts.latitude, s=dot, color=P.ORIGIN_COLORS[origin], alpha=0.45, linewidths=0, rasterized=True)
    for feature in borders["features"]:
        disputed = not feature["properties"]["featurecla"].startswith("International")
        for line in feature["geometry"]["coordinates"]:
            xy = np.array(line)
            ax.plot(xy[:, 0], xy[:, 1], color=INK2, lw=0.8 * k, ls=(0, (4, 3)) if disputed else "-", zorder=4,
                    path_effects=[patheffects.withStroke(linewidth=1.9 * k, foreground="white")])
    lat, lon = C.CITY_COORDS["Lahore"]
    arc = np.array([destination(lat, lon, b, 300) for b in np.linspace(ex_wind - 45, ex_wind + 45, 60)])
    cone = np.vstack([[lat, lon], arc, [lat, lon]])
    ax.plot(cone[:, 1], cone[:, 0], color=INK, lw=1.1 * k, zorder=4, path_effects=[patheffects.withStroke(linewidth=2.3 * k, foreground="white")])
    for name, (x, y_) in {"PAKISTAN": (71.25, 29.35), "INDIA": (75.3, 28.65)}.items():
        ax.text(x, y_, name, fontsize=fs, fontweight="bold", color=INK2, ha="center", va="center", path_effects=halo, zorder=6, gid="map-label")
    for city, (la, lo) in C.CITY_COORDS.items():
        ax.scatter(lo, la, s=13 * k ** 2, color=INK, edgecolors="white", linewidths=0.7 * k, zorder=5)
        dx, dy, ha, va = places[city]
        ax.annotate(CITY_TEXT.get(city, city), (lo, la), xytext=(dx * k, dy * k), textcoords="offset points", fontsize=fs,
                    ha=ha, va=va, linespacing=0.95, path_effects=halo, zorder=6, gid="map-label")
    ax.set(xlim=(69.5, 77.9), ylim=(27.9, 34.4))
    ax.set_aspect(1 / np.cos(np.radians(31)))
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(True)


def map_handles(k=1.0):
    return [Line2D([], [], ls="", marker="o", ms=3.6 * k, color=P.ORIGIN_COLORS["IN"], label="Fire in India"),
            Line2D([], [], ls="", marker="o", ms=3.6 * k, color=P.ORIGIN_COLORS["PK"], label="Fire in Pakistan"),
            Line2D([], [], ls="", marker="o", ms=3.8 * k, color=INK, label="Study city"),
            Line2D([], [], color=INK, lw=1.1 * k, label="Upwind cone (Lahore)"),
            Line2D([], [], color=INK2, lw=0.8 * k, label="Border"),
            Line2D([], [], color=INK2, lw=0.8 * k, ls=(0, (4, 3)), label="Disputed line")]


# ---------------------------------------------------------------------
# Fig. 1 (diagram): study area and data pipeline
# ---------------------------------------------------------------------
dims = tab("m5_dataset_dims").set_index("data")
n_init, n_new, n_tot = (int(dims.loc[k, "city_days_N"]) for k in ["initial wave", "new wave (2024)", "total"])
p_tot, n_feat = int(dims.loc["total", "master_columns_P"]), int(dims.loc["total", "model_features"])
n_aq, n_fi, n_wx, n_cp = (len(x) for x in [MD.AQ_HISTORY, MD.FIRE, MD.WEATHER, MD.CALENDAR_PLACE])
assert n_aq + n_fi + n_wx + n_cp == n_feat == len(full) and n_init + n_new == n_tot

H1 = 2.74
fig = plt.figure(figsize=(FULL_W, H1))
ax = inches(fig, 0.42, 0.69, 2.32, 1.90)
draw_map(ax)
ax.set(xlabel="Longitude (°E)", ylabel="Latitude (°N)")
ax.set_xticks([70, 72, 74, 76])
ax.set_yticks([28, 30, 32, 34])
panel(ax, "a", "Study area, October–November 2023", y=1.015)
fig.legend(handles=map_handles(), loc="lower left", bbox_to_anchor=(0.03 / FULL_W, 0.02 / H1), ncol=3, fontsize=7,
           columnspacing=0.7, handlelength=1.4, labelspacing=0.3)

boxes = []
L0 = 2.98                                          # left edge of panel (b)
d = canvas(fig)
d.text(L0, H1 - 0.02, "(b) Data pipeline", fontsize=8, fontweight="bold", va="top", gid="on-data")
xs, bw, gap = [3.6, 4.79, 5.98], 1.08, 0.11
rows = {"src": (2.14, 0.40), "rec": (1.74, 0.27), "day": (1.09, 0.52), "mas": (0.62, 0.34), "mod": (0.02, 0.47)}
for key, label in [("src", "Sources"), ("rec", "Schema"), ("day", "Daily\ntables"), ("mas", "Master"), ("mod", "Model")]:
    y0, hh = rows[key]
    d.text(L0, y0 + hh / 2, label, fontsize=7.5, style="italic", color=INK2, va="center", ha="left", gid="on-data")
y0, hh = rows["src"]
for x, t in zip(xs, ["Air quality\nCAMS, hourly", "Weather\nOpen-Meteo, hourly", "Fires\nVIIRS, 375 m"]):
    box(d, x, y0, bw, hh, t, "source", boxes)
yr, hr = rows["rec"]
wide = xs[2] + bw - xs[0]
box(d, xs[0], yr, wide, hr, "Rename columns, shift times to UTC+5, use one date window", "process", boxes)
yd, hd = rows["day"]
for x, t in zip(xs, ["Smog index\nspike label from\nfrozen thresholds", "Daily weather\nmean wind, rain,\nstagnation", "Fire counts\nby upwind cone,\nradius and origin"]):
    box(d, x, yd, bw, hd, t, "process", boxes)
ym, hm = rows["mas"]
box(d, xs[0], ym, wide, hm, f"Join on city, country and date\n{n_tot:,} city-days × {p_tot} columns", "data", boxes)
yo, ho = rows["mod"]
half = (wide - 0.36) / 2
box(d, xs[0], yo, half, ho, f"{n_feat} features, day t\n{n_aq} index, {n_fi} fire, {n_wx} weather,\n{n_cp} month and city", "data", boxes, size=7)
box(d, xs[0] + half + 0.36, yo, half, ho, "Target, day t + 1\nspike or no spike", "target", boxes, size=7)
for x in xs:
    arrow(d, (x + bw / 2, y0), (x + bw / 2, yr + hr))
    arrow(d, (x + bw / 2, yr), (x + bw / 2, yd + hd))
    arrow(d, (x + bw / 2, yd), (x + bw / 2, ym + hm))
arrow(d, (xs[1] + bw, yd + hd / 2), (xs[2], yd + hd / 2))                       # the cone uses each city's daily wind
for cx in (xs[0] + half / 2, xs[0] + 1.5 * half + 0.36):
    arrow(d, (cx, ym), (cx, yo + ho))
arrow(d, (xs[0] + half, yo + ho / 2), (xs[0] + half + 0.36, yo + ho / 2))       # the model predicts the target
save(fig, "1_study_pipeline", boxes)


# ---------------------------------------------------------------------
# Fig. 2: exploratory analysis and drivers
# ---------------------------------------------------------------------
H2 = 1.94
TITLE_Y, LEG_Y = 1.80, 1.56                     # panel titles and legends, in inches from the bottom
fig = plt.figure(figsize=(FULL_W, H2))
y0, hh = 0.38, 1.32
ax = inches(fig, 0.42, y0, 1.22, hh - 0.2)
mid = (hist.bin_low + hist.bin_high) / 2
spike = hist.bin_low >= 0
ax.bar(mid[~spike], hist.city_days[~spike], width=0.21, color=CONTEXT, label="No spike")
ax.bar(mid[spike], hist.city_days[spike], width=0.21, color=VERM, label="Spike")
ax.set(xlabel="Index minus city threshold", ylabel="City-days", xlim=(-3.9, 1.2))
ax.grid(axis="x", visible=False)
fig.legend(*ax.get_legend_handles_labels(), loc="lower left", bbox_to_anchor=(0.42 / FULL_W, LEG_Y / H2), ncol=2, fontsize=7, handlelength=0.9)
title_at(fig, 0.08, TITLE_Y, "(a) Today’s index")

sp = tab("spearman_matrix_harvest_train", index_col=0)["Index, day t+1 (target)"].drop("Index, day t+1 (target)").sort_values()
NAMES = {"Index, day t": "Index today", "Fires in cone (t)": "Upwind fires", "India-origin, cone (t)": "Upwind, India",
         "Pakistan-origin, cone (t)": "Upwind, Pakistan", "Fires, 300 km circle (t)": "Fires, 300 km",
         "Temperature mean": "Mean temp.", "Temperature range": "Temp. range", "Humidity": "Humidity", "Rain": "Rain",
         "Wind speed": "Wind speed", "Vector-mean wind": "Vector wind", "Stagnant (0/1)": "Stagnant"}
assert set(NAMES) == set(sp.index)
ax = inches(fig, 2.52, y0, 0.98, hh)
yv = np.arange(len(sp))
ax.barh(yv, sp.values, height=0.62, color=BLUE)
ax.axvline(0, color=AXIS, lw=0.6, zorder=1, gid="ref")
ax.set_yticks(yv)
ax.set_yticklabels([NAMES[i] for i in sp.index], fontsize=7)
ax.tick_params(axis="y", length=0)
ax.set(xlabel="Spearman ρ", xlim=(-0.5, 1.0), ylim=(-0.6, len(sp) - 0.4))
ax.set_xticks([-0.5, 0, 0.5, 1.0])
ax.grid(axis="y", visible=False)
title_at(fig, 1.77, TITLE_Y, "(b) Link to tomorrow’s index")

wt = tab("weather_trap_harvest").iloc[:4]
WN = ["Stagnant air", "High humidity", "No rain", "Wide temp. range"]
ax = inches(fig, 4.37, y0, 0.86, hh - 0.2)
yv = np.arange(4)[::-1]
ax.hlines(yv, wt.ci95_low_pct, wt.ci95_high_pct, color=BLUE, lw=1.1)
ax.plot(wt.spike_rate_with_pct, yv, "o", ms=5, color=BLUE, mec="white", mew=0.6, label="With (95% CI)")
ax.plot(wt.spike_rate_without_pct, yv, "D", ms=4.2, mfc="white", mec=INK2, mew=1.0, label="Without")
ax.set_yticks(yv)
ax.set_yticklabels(WN, fontsize=7)
ax.tick_params(axis="y", length=0)
ax.set(xlabel="Spike next day (%)", xlim=(-4, 42), ylim=(-0.6, 3.6))
ax.set_xticks([0, 20, 40])
ax.grid(axis="y", visible=False)
fig.legend(*ax.get_legend_handles_labels(), loc="lower left", bbox_to_anchor=(3.66 / FULL_W, LEG_Y / H2), ncol=2, fontsize=7, handlelength=0.8, columnspacing=0.7)
title_at(fig, 3.62, TITLE_Y, "(c) Trap conditions")

im = tab("m4_importance").pivot(index="group", columns="model", values="mean")
im_sd = tab("m4_importance").pivot(index="group", columns="model", values="sd")
keep = im.index[(im.abs() >= 0.01).any(axis=1)]
im = im.loc[keep].sort_values("LR full")
IN_ = {"AQ history (today, lags 1–2)": "Index history", "Upwind fires (t, lags 1–3)": "Upwind fires", "Humidity": "Humidity",
       "Rain day": "Rain day", "Wind speed (vector)": "Vector wind", "Mean temperature": "Mean temp."}
assert set(IN_) == set(im.index), set(im.index) ^ set(IN_)
im = im.loc[["Wind speed (vector)", "Humidity", "Rain day", "Upwind fires (t, lags 1–3)", "Mean temperature", "AQ history (today, lags 1–2)"]]
ax = inches(fig, 5.93, y0, 1.07, hh - 0.2)
for k, m in enumerate(["LR full", "RF full", "HGB full"]):
    col, mk = MODEL[m]
    yv = np.arange(len(im)) + (1 - k) * 0.24
    ax.hlines(yv, im[m] - im_sd.loc[im.index, m], im[m] + im_sd.loc[im.index, m], color=col, lw=0.9)
    ax.plot(im[m], yv, mk, ms=3.9, color=col, mec="white", mew=0.4, label=SHORT[m], zorder=3)
    if m == "HGB full":                                   # amber is below 3:1, so it also gets a direct label
        ax.text(im[m].iloc[-1] - 0.05, yv[-1], "HGB", fontsize=7, ha="right", va="center")
ax.axvline(0, color=AXIS, lw=0.6, zorder=1, gid="ref")
ax.set_yticks(range(len(im)))
ax.set_yticklabels([IN_[i] for i in im.index], fontsize=7)
ax.tick_params(axis="y", length=0)
ax.set(xlabel="Loss in PR-AUC", xlim=(-0.06, 0.7), ylim=(-0.6, len(im) - 0.4))
ax.set_xticks([0, 0.3, 0.6])
ax.grid(axis="y", visible=False)
fig.legend(*ax.get_legend_handles_labels(), loc="lower left", bbox_to_anchor=(5.40 / FULL_W, LEG_Y / H2), ncol=3, fontsize=7, handlelength=0.8, columnspacing=0.8)
title_at(fig, 5.36, TITLE_Y, "(d) Drivers when shuffled")
save(fig, "2_eda")


# ---------------------------------------------------------------------
# Fig. 3 (diagram): evaluation design
# ---------------------------------------------------------------------
D = lambda s: mpl.dates.date2num(pd.Timestamp(s))
span = lambda fr: (D(fr.date.min()), D(fr.date.max()) + 1)
retrain = new[new.split == "train"]
bal = tab("m5_split_balance").set_index("rows")
assert str(retrain.date.max().date()) == C.M5_TRAIN_END == bal.loc["re-training: train", "last"]
assert len(retrain) == int(bal.loc["re-training: train", "city_days"]) and len(test24) == int(bal.loc["re-training: test (Sep-Dec 2024)", "city_days"])
H3 = 2.30
HELD = "#5A5A5A"                                 # the held-out week; blue already means setting (1)
fig = plt.figure(figsize=(COL_W, H3))
ax = inches(fig, 0.82, 1.12, 2.55, 1.00)
bars = [(4, span(train23), "#D0D0D0", "Train"), (4, span(val23), BLUE, "(1)"),
        (3, span(wave24), VERM, "(2a)"), (2, span(test24), VERM, "(2b)"),
        (1, span(retrain), "#D0D0D0", "Train"), (1, span(test24), GREEN, "(3a)"),
        (0, (D(new.date.min()), D(new.date.max()) + 1), "#DDEFE8", "(3b) purged cross-validation")]
for row, (a, b), col, label in bars:
    ax.add_patch(Rectangle((a, row - 0.31), b - a, 0.62, fc=col, ec="none", gid="ref"))
    dark = col in (BLUE, VERM, GREEN)
    ax.text((a + b) / 2, row - 0.02, label, ha="center", va="center", fontsize=7.5, color="white" if dark else INK,
            fontweight="bold" if dark else "normal", gid="on-data")
ax.set(xlim=(D("2022-08-01"), D("2025-01-01")), ylim=(-0.55, 4.55))
ax.set_yticks([4, 3, 2, 1, 0])
ax.set_yticklabels(["Initial model", "Zero-shot", "Zero-shot", "Re-trained", "Re-trained"])
ax.tick_params(axis="y", length=0)
ticks = ["2022-08-01", "2023-01-01", "2023-09-01", "2024-01-01", "2024-09-01"]
two_line_xticks(ax, [D(t) for t in ticks], [(MONTHS[int(t[5:7]) - 1], t[:4]) for t in ticks])
ax.grid(axis="y", visible=False)
title_at(fig, 0.05, H3 - 0.12, "(a) Training and test periods (to scale)")

HY, HH = 0.28, 0.17                                # the day strip: bottom and height, in inches
purge, embargo = 1, 1 + MD.MAX_AQ_LAG                 # horizon 1: see purged_sgkf_splits
boxes = []
d = canvas(fig, height=0.80)
title_at(fig, 0.05, 0.69, "(b) One held-out week in the purged cross-validation")
days = [("fit", 4)] + [("purge", purge)] + [("held", 7)] + [("embargo", embargo)] + [("fit", 4)]
cw, x = (COL_W - 0.1) / sum(n for _, n in days), 0.05
FILL = {"fit": "#D0D0D0", "purge": "#FFFFFF", "held": HELD, "embargo": "#FFFFFF"}
for kind, n in days:
    for j in range(n):
        d.add_patch(Rectangle((x + j * cw + 0.008, HY), cw - 0.016, HH, fc=FILL[kind], ec=INK2 if FILL[kind] == "#FFFFFF" else "none",
                              lw=0.7, gid="ref"))
        if FILL[kind] == "#FFFFFF":                    # real lines: Word turns hatch patterns into low-resolution images
            x0_, y0_, w_, h_ = x + j * cw + 0.008, HY, cw - 0.016, HH
            for c_ in np.arange(-h_ + 0.02, w_, 0.04):
                a_, b_ = max(0.0, c_), min(w_, c_ + h_)
                d.plot([x0_ + a_, x0_ + b_], [y0_ + a_ - c_, y0_ + b_ - c_], color=INK2, lw=0.6, solid_capstyle="butt", gid="ref")
    mid_x = x + n * cw / 2
    words = {"fit": ["Fit days"], "held": ["Held-out week"], "purge": ["Purge", f"{purge} day"], "embargo": ["Embargo", f"{embargo} days"]}[kind]
    for q, word in enumerate(words):
        d.text(mid_x, 0.16 - q * 0.115, word, fontsize=7, ha="center", va="baseline", gid="on-data")
    x += n * cw
d.text(0.05, 0.535, f"Each square is one day for all {len(C.CITY_COORDS)} cities. Time runs left to right.", fontsize=7, color=INK2, va="center", gid="on-data")
assert len(C.CITY_COORDS) == 11
save(fig, "3_design", boxes)


# ---------------------------------------------------------------------
# Fig. 4: cost curve
# ---------------------------------------------------------------------
cc = tab("m4_cost_curve")
H4 = 1.72
fig = plt.figure(figsize=(COL_W, H4))
ax = inches(fig, 0.50, 0.38, 2.28, 1.10)
STY = {"DT full": (0, (4, 1.5)), "RF full": (0, (1, 1)), "HGB full": (0, (5, 1.2, 1, 1.2))}
for m, ls in STY.items():
    e = cc[cc.model == m]
    ax.plot(e.ratio, e.cost_per_1000, color=CONTEXT, lw=1.1, ls=ls, label=SHORT[m])
for m in ["Persistence", "LR full"]:
    e = cc[cc.model == m]
    ax.plot(e.ratio, e.cost_per_1000, color=MODEL[m][0], lw=1.7, label=SHORT[m])
ends = cc[cc.ratio == 20].set_index("model").cost_per_1000
assert ends["Persistence"] > ends["DT full"] > ends["LR full"] > ends[["RF full", "HGB full"]].max(), "the order of the end labels"
assert abs(ends["RF full"] - ends["HGB full"]) < 5, "RF and HGB share one end label"
for y_, word in [(ends["Persistence"], "Persistence"), (ends["DT full"] + 38, "DT"), (ends["LR full"] - 4, "LR"), (ends["RF full"] - 34, "RF and HGB")]:
    ax.text(20.35, y_, word, fontsize=7.5, va="center", ha="left", clip_on=False)
ax.axvline(5, color=AXIS, lw=0.7, zorder=1, gid="ref")
ax.text(5.25, 520, "5:1 headline", fontsize=7.5, ha="left", va="center")
ax.set(xlabel="Cost ratio, missed spike to false alarm", ylabel="Cost per 1,000 city-days", xlim=(1, 20), ylim=(0, 600))
ax.set_xticks([1, 5, 10, 15, 20])
ax.set_xticklabels(["1:1", "5:1", "10:1", "15:1", "20:1"])
h, l = ax.get_legend_handles_labels()
order = [3, 4, 0, 1, 2]
fig.legend([h[i] for i in order], [l[i] for i in order], loc="upper left", bbox_to_anchor=(0.03, 0.985), ncol=5, columnspacing=0.8, handlelength=1.5)
save(fig, "4_cost_curve")


# ---------------------------------------------------------------------
# Fig. 5: Pareto trade-off
# ---------------------------------------------------------------------
pa = tab("m4_pareto")
pa = pa[pa.data == "training OOF"]
RULE = {"predictive equality": ("o", 18), "equalized odds": ("s", 16), "reweighing": ("^", 20),
        "single threshold": ("o", 78), "threshold per tier": ("D", 70)}
OPEN = {"single threshold", "threshold per tier"}     # several rules give the same point, so these two are open rings
assert set(pa.method) == set(RULE)
H5 = 2.05
fig = plt.figure(figsize=(COL_W, H5))
ax = inches(fig, 0.50, 0.38, 2.85, 1.20)
for m in ["LR full", "RF full"]:
    col = MODEL[m][0]
    e = pa[pa.model == m]
    fr = e[e.pareto].sort_values("eo_diff")
    ax.plot(fr.eo_diff, fr.cost_per_1000, drawstyle="steps-post", color=col, lw=1.3, ls="-" if m == "LR full" else (0, (4, 1.5)))
    for meth, (mk, s) in RULE.items():
        q = e[e.method == meth]
        if meth in OPEN:
            ax.scatter(q.eo_diff, q.cost_per_1000, marker=mk, s=s, facecolors="none", edgecolors=col, linewidths=1.1, zorder=4)
        else:
            ax.scatter(q.eo_diff, q.cost_per_1000, marker=mk, s=s, color=col, linewidths=0.5, edgecolors="white", zorder=3)
ax.set(xlabel="Equalized-odds gap between city tiers", ylabel="Cost per 1,000 city-days", xlim=(0, 0.125), ylim=(70, 178))
hm = [Line2D([], [], color=MODEL[m][0], lw=1.3, ls="-" if m == "LR full" else (0, (4, 1.5)), label=f"{SHORT[m]} frontier") for m in ["LR full", "RF full"]]
NICE = {"single threshold": "One threshold", "threshold per tier": "Per-tier thresholds", "predictive equality": "Predictive equality",
        "equalized odds": "Equalized odds", "reweighing": "Reweighing"}
hr_ = {r_: Line2D([], [], ls="", marker=mk, ms=6.2 if r_ in OPEN else 4.8, color=INK2, mfc="none" if r_ in OPEN else INK2,
                   mec=INK2 if r_ in OPEN else "white", mew=1.0 if r_ in OPEN else 0.4, label=NICE[r_]) for r_, (mk, _) in RULE.items()}
fig.legend(handles=hm + [hr_["reweighing"], hr_["single threshold"], hr_["threshold per tier"], hr_["predictive equality"], hr_["equalized odds"]], loc="upper left", bbox_to_anchor=(0.03, 0.99), ncol=3, columnspacing=0.9, labelspacing=0.35)
save(fig, "5_pareto")


# ---------------------------------------------------------------------
# Fig. 6: PSI, the ten largest season-matched values
# ---------------------------------------------------------------------
dr = tab("m5_drift_features")
PN = {"composite_smog_index": "Smog index", "persist_margin": "Index margin", "pm2_5_mean_ugm3": "PM$_{2.5}$",
      "pm10_mean_ugm3": "PM$_{10}$", "no2_mean_ugm3": "NO$_2$", "so2_mean_ugm3": "SO$_2$", "o3_mean_ugm3": "O$_3$",
      "co_mean_ugm3": "CO", "temp_mean_c": "Mean temp.", "temp_range_c": "Temp. range", "rh_mean_pct": "Humidity",
      "vec_len_kmh": "Vector wind", "precip_sum_mm": "Rain (mm)", "fire_cnt_up45_r300_all": "Upwind fires",
      "fire_cnt_r300_all": "Fires, 300 km", "fire_cnt_up45_r300_in": "Upwind, India",
      "fire_cnt_up45_r300_pk": "Upwind, Pakistan", "stagnant": "Stagnant", "rain_day": "Rain day", "wind_sector": "Wind sector"}
sm = dr[dr.comparison == "season-matched (Sep-Dec)"].set_index("feature").psi
ww = dr[dr.comparison == "whole wave"].set_index("feature").psi
top = sm.nlargest(10).index[::-1]
H6 = 2.06
fig = plt.figure(figsize=(COL_W, H6))
ax = inches(fig, 0.95, 0.38, 2.40, 1.40)
yv = np.arange(len(top))
ax.hlines(yv, np.minimum(sm[top], ww[top]), np.maximum(sm[top], ww[top]), color="#B5B5B5", lw=1.1, zorder=2, gid="ref")
ax.plot(sm[top], yv, "o", ms=5.4, color=VERM, mec="white", mew=0.6, zorder=3, label="September–December only")
ax.plot(ww[top], yv, "D", ms=4.2, mfc="none", mec=INK, mew=1.0, zorder=4, label="Whole wave")
for v, word in [(0.10, "0.10 moderate"), (0.25, "0.25 major")]:
    ax.axvline(v, color=INK2, lw=0.8, ls=(0, (3, 2)) if v < 0.2 else "-", zorder=1, gid="ref")
    ax.text(v, 1.015, word, transform=ax.get_xaxis_transform(), fontsize=7.5, ha="center", va="bottom", gid="on-data")
ax.set_yticks(yv)
ax.set_yticklabels([PN[i] for i in top])
ax.tick_params(axis="y", length=0)
ax.set(xlabel="Population Stability Index", xlim=(-0.012, 0.43), ylim=(-0.6, len(top) - 0.4))
ax.set_xticks([0, 0.1, 0.2, 0.3, 0.4])
ax.grid(axis="y", visible=False)
fig.legend(*ax.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.03, 0.99), ncol=2, handlelength=0.9)
save(fig, "6_psi")


# ---------------------------------------------------------------------
# Fig. 7: label shift and calibration over time
# ---------------------------------------------------------------------
ts = tab("m5_target_shift")
mm = ts[ts.grouping == "month"].assign(m=lambda q: q.group.astype(int)).sort_values("m")
ms_ = tab("m5_monthly_skill").sort_values("month").reset_index(drop=True)
H7 = 2.67
fig = plt.figure(figsize=(COL_W, H7))
ax = inches(fig, 0.42, 1.58, 2.95, 0.74)
x = np.arange(12)
ax.bar(x - 0.2, 100 * mm.rate_ref, width=0.36, color="#383838", label="August 2022–December 2023")
ax.bar(x + 0.2, 100 * mm.rate_new, width=0.36, color=VERM, label="2024")
for k, (col, dx) in enumerate([("rate_ref", -0.2), ("rate_new", 0.2)]):      # November is the point of the panel
    v = 100 * float(mm[mm.m == 11][col].iloc[0])
    ax.text(10 + dx - (0.12 if k == 0 else 0.1), v + 1.5, f"{v:.1f}", fontsize=7, ha="center", va="bottom", gid="on-data")
ax.set(ylabel="Spike next day (%)", ylim=(0, 56), xlim=(-0.6, 11.6))
ax.set_xticks(x)
ax.set_xticklabels(MONTHS, fontsize=7.5)
ax.set_yticks([0, 20, 40])
ax.grid(axis="x", visible=False)
ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2, handlelength=1.0)
title_at(fig, 0.05, H7 - 0.12, "(a) Spike rate by month")

ax = inches(fig, 0.42, 0.22, 2.95, 0.74)
xm = np.arange(len(ms_))
k24 = int(np.flatnonzero(ms_.month.to_numpy() == "2024-01")[0])
ax.axvspan(k24 - 0.5, len(ms_) - 0.5, color="#F1F1F1", lw=0, zorder=0, gid="ref")
ax.plot(xm, 100 * ms_.observed_rate, color=INK, marker="D", ms=3.2, mec="white", mew=0.4, lw=1.2, label="Observed")
ax.plot(xm, 100 * ms_.mean_predicted, color=BLUE, marker="o", ms=3.8, mec="white", mew=0.4, lw=1.2, label="Predicted by the initial LR")
ax.text((k24 + len(ms_)) / 2 - 0.7, 49, "2024, zero-shot", fontsize=7.5, ha="center", va="center", color=INK2)
tk = [i for i, q in enumerate(ms_.month) if q[-2:] in ("01", "07")]
ax.set_xticks(tk)
ax.set_xticklabels([f"{MONTHS[int(ms_.month[i][-2:]) - 1]} {ms_.month[i][:4]}" for i in tk])
ax.set(ylabel="City-days (%)", ylim=(-2, 56), xlim=(-0.5, len(ms_) - 0.5))
ax.set_yticks([0, 20, 40])
ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2)
title_at(fig, 0.05, 1.17, "(b) Observed and predicted spike rates")
save(fig, "7_label_calibration")


# ---------------------------------------------------------------------
# Fig. 8: PR-AUC by evaluation setting
# ---------------------------------------------------------------------
th = tab("m5_three_way")
SET = {"(1) initial model, initial data (Sep-Dec 2023)": ("(1) Initial", "Sep–Dec 2023"),
       "(2b) initial model, zero-shot, Sep-Dec 2024": ("(2b) Zero-shot", "Sep–Dec 2024"),
       "(3a) re-trained model, Sep-Dec 2024 test": ("(3a) Re-trained", "Sep–Dec 2024"),
       "(3b) re-trained model, combined data, purged CV": ("(3b) Re-trained", "CV, all data")}
H8 = 1.75
fig = plt.figure(figsize=(COL_W, H8))
ax = inches(fig, 0.46, 0.33, 2.92, 1.19)
for k, (m, (col, mk)) in enumerate(MODEL.items()):
    e = th[(th.metric == "pr_auc") & (th.model == m)].set_index("setting").loc[list(SET)]
    xv = np.arange(len(SET)) + (k - 1.5) * 0.19
    lo = np.where(e.ci_low.notna(), e.ci_low, e.estimate - e.sd)
    hi = np.where(e.ci_high.notna(), e.ci_high, e.estimate + e.sd)
    ax.vlines(xv, lo, hi, color=col, lw=1.1)
    ax.plot(xv, e.estimate, mk, ms=5, color=col, mec="white", mew=0.6, label=SHORT[m])
    if m == "HGB full":
        for xx, top_ in zip(xv, hi):
            ax.text(xx, top_ + 0.004, "HGB", fontsize=7, ha="center", va="bottom", gid="on-data")
ax.set(ylabel="PR-AUC", ylim=(0.2, 0.9), xlim=(-0.5, len(SET) - 0.5))
two_line_xticks(ax, range(len(SET)), SET.values())
ax.set_yticks([0.2, 0.4, 0.6, 0.8])
ax.grid(axis="x", visible=False)
fig.legend(*ax.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.12, 0.985), ncol=4, handlelength=0.8)
save(fig, "8_three_way")


# ---------------------------------------------------------------------
# Fig. 9: recall and false-alarm rate by tier
# ---------------------------------------------------------------------
gc = tab("m5_fair_group_ci")
SETS = [("(1) initial, Sep-Dec 2023", "(1) Initial model, 2023", BLUE, "o", True),
        ("(2b) zero-shot, Sep-Dec 2024", "(2b) Zero-shot, 2024", VERM, "s", True),
        ("(3a) re-trained, Sep-Dec 2024", "(3a) Re-trained, 2024", GREEN, "^", True),
        ("(3a) re-trained, per-tier thresholds", "(3a) with per-tier thresholds", GREEN, "^", False)]
H9 = 2.02
fig = plt.figure(figsize=(COL_W, H9))
for j, (metric, title) in enumerate([("tpr", "Recall (%)"), ("fpr", "False-alarm rate (%)")]):
    ax = inches(fig, 0.50 + j * 1.53, 0.38, 1.32, 1.16)
    for k, (s, lab, col, mk, filled) in enumerate(SETS):
        e = gc[(gc.setting == s) & (gc.metric == metric)].set_index("group").loc[[T1, T2, T3]]
        yv = np.arange(3) + (k - 1.5) * 0.19
        ax.hlines(yv, 100 * e.ci_low, 100 * e.ci_high, color=col, lw=1.0)
        ax.plot(100 * e.estimate, yv, mk, ms=4.8 if filled else 4.0, color=col, mfc=col if filled else "white", mec="white" if filled else col,
                mew=0.5 if filled else 1.0, label=lab)
    two_line_yticks(ax, range(3), [("Tier 1", "metro"), ("Tier 2", "large"), ("Tier 3", "small")] if j == 0 else [(), (), ()])
    ax.tick_params(axis="y", length=0)
    ax.set(xlabel=title, ylim=(2.6, -0.6), xlim=(-4, 106) if metric == "tpr" else (0, 21))
    ax.set_xticks([0, 50, 100] if metric == "tpr" else [0, 10, 20])
    ax.grid(axis="y", visible=False)
    panel(ax, "ab"[j], y=1.0)
h, l = fig.axes[0].get_legend_handles_labels()
fig.legend([h[0], h[2], h[1], h[3]], [l[0], l[2], l[1], l[3]], loc="upper left", bbox_to_anchor=(0.03, 0.99), ncol=2, handlelength=0.8)
save(fig, "9_fairness_tiers")


# ---------------------------------------------------------------------
# Fig. 10 (diagram): proposed living-lab loop
# ---------------------------------------------------------------------
H10 = 1.72
fig = plt.figure(figsize=(COL_W, H10))
d = canvas(fig)
boxes = []
bw, bh, yt, yb = 0.98, 0.48, 1.01, 0.23
x3 = [0.06, (COL_W - 0.98) / 2, COL_W - 0.06 - 0.98]
d.text(x3[0], yt + bh + 0.06, "Before each season", fontsize=7.5, style="italic", color=INK2, va="bottom", gid="on-data")
top_row = ["1. Drift check\nPSI, domain and\ninteraction tests", "2. Re-calibrate\nthe alert on the\nlatest weeks", "3. Hold-out test\nof skill and\nfairness by tier"]
for xx, t in zip(x3, top_row):
    box(d, xx, yt, bw, bh, t, "data", boxes, size=7)
g4 = 0.10
bw4 = (COL_W - 0.12 - 3 * g4) / 4
x4 = [COL_W - 0.06 - (k + 1) * bw4 - k * g4 for k in range(4)]                # right to left
bottom_row = [("4. Advisory\nfor each city", "target"), ("5. Decision\nby an official", "target"),
              ("6. Log\nthe outcome", "target"), ("7. Review\nby the board", "month")]
for xx, (t, role) in zip(x4, bottom_row):
    box(d, xx, yb, bw4, bh, t, role, boxes, size=7)
d.text((x4[2] + x4[0] + bw4) / 2, yb - 0.05, "Each evening", fontsize=7.5, style="italic", color=INK2, va="top", ha="center", gid="on-data")
d.text(x4[3] + bw4 / 2, yb - 0.05, "Each month", fontsize=7.5, style="italic", color=INK2, va="top", ha="center", gid="on-data")
for a, b in zip(x3[:-1], x3[1:]):
    arrow(d, (a + bw, yt + bh / 2), (b, yt + bh / 2))
arrow(d, (x4[0] + bw4 / 2, yt), (x4[0] + bw4 / 2, yb + bh))
for a, b in zip(x4[:-1], x4[1:]):
    arrow(d, (a, yb + bh / 2), (b + bw4, yb + bh / 2))
arrow(d, (x4[3] + bw4 / 2, yb + bh), (x4[3] + bw4 / 2, yt))
save(fig, "10_living_lab", boxes)


# ---------------------------------------------------------------------
# Poster map: same content, poster-size text (placed at MAP_W x MAP_H inches)
# ---------------------------------------------------------------------
MAP_W, MAP_H = 9.6, 6.3
with mpl.rc_context({"font.family": "Arial", "font.size": 20, "axes.labelsize": 20, "xtick.labelsize": 20,
                     "ytick.labelsize": 20, "axes.linewidth": 1.2}):
    fig = plt.figure(figsize=(MAP_W, MAP_H))
    ax = inches(fig, 0.92, 0.86, 5.88, 5.30)
    draw_map(ax, k=2.2, dot=2.0, fs=20, places={
        "Amritsar": (3, 2.6, "left", "bottom"), "Jalandhar": (2.4, 1.2, "left", "bottom"),
        "Ludhiana": (-3.2, 2.2, "left", "bottom"), "Rahim Yar Khan": (2, 2, "left", "bottom")})
    ax.set(xlabel="Longitude (°E)", ylabel="Latitude (°N)")
    ax.set_xticks([70, 72, 74, 76])
    ax.set_yticks([28, 30, 32, 34])
    labels = ["Fire in India", "Fire in Pakistan", "Study city", "Upwind cone\nof Lahore", "Border", "Disputed line"]
    hs = map_handles(2.8)
    for q, lab in zip(hs, labels):
        q.set_label(lab)
    fig.legend(handles=hs, loc="upper left", bbox_to_anchor=(6.98 / MAP_W, 0.985), fontsize=20, handlelength=1.1, labelspacing=0.8)
    fig.set_dpi(100)
    check_layout(fig, "poster_map", min_pt=20)
    fig.savefig(OUT / "fig_m06_poster_map.png", dpi=400)
    plt.close(fig)

TEXT_OUT.write_text(json.dumps({"example_cone": {"city": "Lahore", "date": str(ex_day.date()), "wind_from_deg": round(ex_wind)},
                                "poster_map_in": [MAP_W, MAP_H], "text": figure_text}, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", sorted(p.name for p in OUT.glob("fig_m06_*")))
