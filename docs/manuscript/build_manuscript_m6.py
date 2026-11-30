"""Builds the final manuscript (Sections I-VIII) and its supplement (Tables S1-S10).

Structure follows "context/poster and manuscript submission.md": Title, Authors, Abstract; I Introduction;
II Data; III Exploratory analysis and drivers; IV Modelling; V Fairness and ethics; VI Data expansion, drift
and re-training; VII Policy recommendations (with limitations and conclusion); VIII Target publication
strategy; numbered IEEE references. Figures are vector files from make_figures_m6.py.

Every number comes from docs/tables/*.csv or from Dataset/clean/m4_params.json and m5_params.json. The venue
facts in Section VIII come from the official pages cited there (read on 30 Nov 2026).

Run from the repository root:
    python docs/manuscript/make_figures_m6.py
    python docs/manuscript/build_manuscript_m6.py
    python docs/manuscript/check_numbers_m6.py
    node docs/manuscript/render_docx.js 6
    node docs/manuscript/render_docx.js 6s
"""
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
T = ROOT / "docs" / "tables"
OUT = ROOT / "docs" / "manuscript" / "manuscript_m6.json"
OUT_SUPP = ROOT / "docs" / "manuscript" / "supplement_m6.json"
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV"]

blocks = []
counters = {"table": 0, "figure": 0, "h1": 0, "h2": 0, "app": 0}


# ---------------------------------------------------------------------
# Block helpers
# ---------------------------------------------------------------------
def tab(name, **kw):
    return pd.read_csv(T / f"{name}.csv", **kw)


def h1(text):
    counters["h1"] += 1
    counters["h2"] = 0
    blocks.append({"t": "h1", "text": f"{ROMAN[counters['h1'] - 1]}. {text}"})


def h1_plain(text):
    counters["h2"] = 0
    blocks.append({"t": "h1", "text": text})


def h2(text):
    counters["h2"] += 1
    blocks.append({"t": "h2", "text": f"{chr(64 + counters['h2'])}. {text}"})


def p(text, noindent=False):
    blocks.append({"t": "p", "text": text, **({"noindent": True} if noindent else {})})


def bullets(items):
    blocks.append({"t": "bullets", "items": items})


def section(layout, newpage=False):
    blocks.append({"t": "section", "layout": layout, "newpage": newpage})


def table(caption, header, rows, widths, note=None, font=7.5, align=None):
    counters["table"] += 1
    n = counters["table"]
    blocks.append({"t": "table", "label": f"TABLE {ROMAN[n - 1]}", "caption": caption, "header": header,
                   "rows": [[str(c) for c in r] for r in rows], "widths": widths, "note": note, "font": font,
                   **({"align": align} if align else {})})
    return f"Table {ROMAN[n - 1]}"


def figure(name, caption, alt, full=False):
    """Vector figure from make_figures_m6.py. A full-width figure sits in its own one-column section."""
    counters["figure"] += 1
    n = counters["figure"]
    assert name.startswith(f"{n}_"), f"{name} is placed as Fig. {n}"
    stem = ROOT / "figures" / f"fig_m06_paper_{name}"
    if full:
        section("one")
    blocks.append({"t": "figure", "path": f"{stem}.png", "svg": f"{stem}.svg", "alt": alt,
                   "caption": f"Fig. {n}. {caption}", "width_in": 7.1 if full else 3.45})
    if full:
        section("two")
    return f"Fig. {n}"


def next_table():
    return f"Table {ROMAN[counters['table']]}"


def next_fig():
    return f"Fig. {counters['figure'] + 1}"


def f(x, d=2):
    """Number with thousands separators and a true minus sign; no '-0.00'."""
    out = f"{x:,.{d}f}"
    if out.startswith("-") and float(out.replace(",", "")) == 0:
        out = out[1:]
    return out.replace("-", "−")


def pct(x, d=1):
    return f(100 * x, d)


def ci(est, lo, hi, d=3):
    return f"{f(est, d)} [{f(lo, d)}, {f(hi, d)}]"


def pv(x):
    return "< 0.001" if x < 0.001 else f(x, 3)


# ---------------------------------------------------------------------
# IEEE references, numbered in order of first citation
# ---------------------------------------------------------------------
REFS = {
    "who21": "World Health Organization, *WHO Global Air Quality Guidelines: Particulate Matter (PM2.5 and PM10), Ozone, Nitrogen Dioxide, Sulfur Dioxide and Carbon Monoxide*. Geneva, Switzerland: WHO, 2021.",
    "epd": "Environment Protection Department, Government of the Punjab, \"Smog Commission reports.\" [Online]. Available: https://epd.punjab.gov.pk/smog_commission_reports",
    "dawn24": "A. Waqar and I. Gabol, \"Punjab govt orders closure of all schools as province tackles hazardous air quality,\" *Dawn*, Nov. 12, 2024. [Online]. Available: https://www.dawn.com/news/1871888",
    "dawn24b": "Z. Tahir, \"Stricter lockdown in big cities as Punjab declares smog emergency,\" *Dawn*, Nov. 16, 2024. [Online]. Available: https://www.dawn.com/news/1872733",
    "tribune24": "Tribune News Service, \"GRAP rules revised: Nod to hybrid learning till Class V in severe AQI,\" *The Tribune*, Dec. 15, 2024. [Online]. Available: https://www.tribuneindia.com/news/delhi/grap-rules-revised-nod-to-hybrid-learning-till-class-v-in-severe-aqi/",
    "pandey21": "A. Pandey *et al.*, \"Health and economic impact of air pollution in the states of India: The Global Burden of Disease Study 2019,\" *Lancet Planet. Health*, vol. 5, no. 1, pp. e25–e38, 2021, doi: 10.1016/S2542-5196(20)30298-9.",
    "cusworth18": "D. H. Cusworth *et al.*, \"Quantifying the influence of agricultural fires in northwest India on urban air pollution in Delhi, India,\" *Environ. Res. Lett.*, vol. 13, no. 4, Art. no. 044018, 2018, doi: 10.1088/1748-9326/aab303.",
    "jethva19": "H. Jethva, O. Torres, R. D. Field, A. Lyapustin, R. Gautam, and V. Kayetha, \"Connecting crop productivity, residue fires, and air quality over northern India,\" *Sci. Rep.*, vol. 9, Art. no. 16594, 2019, doi: 10.1038/s41598-019-52799-x.",
    "tariq15": "S. Tariq, Z. ul-Haq, and M. Ali, \"Analysis of optical and physical properties of aerosols during crop residue burning event of October 2010 over Lahore, Pakistan,\" *Atmos. Pollut. Res.*, vol. 6, no. 6, pp. 969–978, 2015, doi: 10.1016/j.apr.2015.05.002.",
    "rybarczyk18": "Y. Rybarczyk and R. Zalakeviciute, \"Machine learning approaches for outdoor air quality modelling: A systematic review,\" *Appl. Sci.*, vol. 8, no. 12, Art. no. 2570, 2018, doi: 10.3390/app8122570.",
    "cams21": "Copernicus Atmosphere Monitoring Service, \"CAMS global atmospheric composition forecasts,\" Atmosphere Data Store, ECMWF, 2021, doi: 10.24381/04a0b097.",
    "zipp23": "P. Zippenfenig, \"Open-Meteo.com Weather API,\" Zenodo, 2023, doi: 10.5281/zenodo.7970649.",
    "schroeder14": "W. Schroeder, P. Oliva, L. Giglio, and I. A. Csiszar, \"The New VIIRS 375 m active fire detection data product: Algorithm description and initial assessment,\" *Remote Sens. Environ.*, vol. 143, pp. 85–96, 2014, doi: 10.1016/j.rse.2013.12.008.",
    "firms": "NASA, \"Fire Information for Resource Management System (FIRMS): VIIRS 375 m active fire product,\" 2024. [Online]. Available: https://firms.modaps.eosdis.nasa.gov",
    "roberts17": "D. R. Roberts *et al.*, \"Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure,\" *Ecography*, vol. 40, no. 8, pp. 913–929, 2017, doi: 10.1111/ecog.02881.",
    "saito15": "T. Saito and M. Rehmsmeier, \"The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets,\" *PLoS ONE*, vol. 10, no. 3, Art. no. e0118432, 2015, doi: 10.1371/journal.pone.0118432.",
    "breiman01": "L. Breiman, \"Random forests,\" *Mach. Learn.*, vol. 45, no. 1, pp. 5–32, 2001, doi: 10.1023/A:1010933404324.",
    "friedman01": "J. H. Friedman, \"Greedy function approximation: A gradient boosting machine,\" *Ann. Statist.*, vol. 29, no. 5, pp. 1189–1232, 2001, doi: 10.1214/aos/1013203451.",
    "ke17": "G. Ke *et al.*, \"LightGBM: A highly efficient gradient boosting decision tree,\" in *Adv. Neural Inf. Process. Syst. 30*, 2017.",
    "bergstra12": "J. Bergstra and Y. Bengio, \"Random search for hyper-parameter optimization,\" *J. Mach. Learn. Res.*, vol. 13, pp. 281–305, 2012.",
    "pedregosa11": "F. Pedregosa *et al.*, \"Scikit-learn: Machine learning in Python,\" *J. Mach. Learn. Res.*, vol. 12, no. 85, pp. 2825–2830, 2011.",
    "seabold10": "S. Seabold and J. Perktold, \"Statsmodels: Econometric and statistical modeling with Python,\" in *Proc. 9th Python Sci. Conf.*, 2010, pp. 92–96, doi: 10.25080/Majora-92bf1922-011.",
    "pbs25": "Pakistan Bureau of Statistics, \"7th Population and Housing Census 2023: National census report,\" 2025. [Online]. Available: https://www.pbs.gov.pk/wp-content/uploads/2020/07/National-Census-Report-2023.pdf",
    "citypop_pk": "T. Brinkhoff, \"City Population: Pakistan, provinces and major cities.\" Accessed: Nov. 11, 2026. [Online]. Available: https://www.citypopulation.de/en/pakistan/cities/",
    "citypop_in": "T. Brinkhoff, \"City Population: Punjab, India\" (Census of India 2011 figures). Accessed: Nov. 11, 2026. [Online]. Available: https://www.citypopulation.de/en/india/punjab/",
    "feldman15": "M. Feldman, S. A. Friedler, J. Moeller, C. Scheidegger, and S. Venkatasubramanian, \"Certifying and removing disparate impact,\" in *Proc. 21st ACM SIGKDD Int. Conf. Knowl. Discov. Data Min.*, 2015, pp. 259–268, doi: 10.1145/2783258.2783311.",
    "hardt16": "M. Hardt, E. Price, and N. Srebro, \"Equality of opportunity in supervised learning,\" in *Adv. Neural Inf. Process. Syst. 29*, 2016.",
    "chouldechova17": "A. Chouldechova, \"Fair prediction with disparate impact: A study of bias in recidivism prediction instruments,\" *Big Data*, vol. 5, no. 2, pp. 153–163, 2017, doi: 10.1089/big.2016.0047.",
    "kamiran12": "F. Kamiran and T. Calders, \"Data preprocessing techniques for classification without discrimination,\" *Knowl. Inf. Syst.*, vol. 33, no. 1, pp. 1–33, 2012, doi: 10.1007/s10115-011-0463-8.",
    "mehrabi21": "N. Mehrabi, F. Morstatter, N. Saxena, K. Lerman, and A. Galstyan, \"A survey on bias and fairness in machine learning,\" *ACM Comput. Surv.*, vol. 54, no. 6, pp. 1–35, 2021, doi: 10.1145/3457607.",
    "morenotorres12": "J. G. Moreno-Torres, T. Raeder, R. Alaiz-Rodríguez, N. V. Chawla, and F. Herrera, \"A unifying view on dataset shift in classification,\" *Pattern Recognit.*, vol. 45, no. 1, pp. 521–530, 2012, doi: 10.1016/j.patcog.2011.06.019.",
    "gama14": "J. Gama, I. Žliobaitė, A. Bifet, M. Pechenizkiy, and A. Bouchachia, \"A survey on concept drift adaptation,\" *ACM Comput. Surv.*, vol. 46, no. 4, pp. 1–37, 2014, doi: 10.1145/2523813.",
    "massey51": "F. J. Massey, \"The Kolmogorov-Smirnov test for goodness of fit,\" *J. Amer. Statist. Assoc.*, vol. 46, no. 253, pp. 68–78, 1951, doi: 10.1080/01621459.1951.10500769.",
    "yurdakul20": "B. Yurdakul and J. Naranjo, \"Statistical properties of the population stability index,\" *J. Risk Model Validation*, vol. 14, no. 4, 2020, doi: 10.21314/JRMV.2020.227.",
    "bh95": "Y. Benjamini and Y. Hochberg, \"Controlling the false discovery rate: A practical and powerful approach to multiple testing,\" *J. Roy. Statist. Soc. Ser. B*, vol. 57, no. 1, pp. 289–300, 1995, doi: 10.1111/j.2517-6161.1995.tb02031.x.",
    "rabanser19": "S. Rabanser, S. Günnemann, and Z. C. Lipton, \"Failing loudly: An empirical study of methods for detecting dataset shift,\" arXiv:1810.11953, 2019.",
    "compass26": "ACM COMPASS, \"Call for papers\" (2026 edition). Accessed: Nov. 30, 2026. [Online]. Available: https://compass.acm.org/call-for-papers/",
    "eds_call": "Cambridge University Press, \"Environmental Data Science: Call for submissions,\" Oct. 7, 2025. Accessed: Nov. 30, 2026. [Online]. Available: https://www.cambridge.org/core/journals/environmental-data-science/announcements/call-for-papers/environmental-data-science-call-for-submissions",
    "leminen12": "S. Leminen, M. Westerlund, and A.-G. Nyström, \"Living labs as open-innovation networks,\" *Technol. Innov. Manage. Rev.*, vol. 2, no. 9, pp. 6–11, 2012, doi: 10.22215/timreview/602.",
}
order = []


def cite(*keys):
    nums = []
    for k in keys:
        assert k in REFS, k
        if k not in order:
            order.append(k)
        nums.append(order.index(k) + 1)
    return ", ".join(f"[{n}]" for n in sorted(nums))


# ---------------------------------------------------------------------
# Inputs: Milestones 2-4
# ---------------------------------------------------------------------
m4 = json.loads((ROOT / "Dataset" / "clean" / "m4_params.json").read_text(encoding="utf-8"))
m5 = json.loads((ROOT / "Dataset" / "clean" / "m5_params.json").read_text(encoding="utf-8"))
assert m5["fast_run"] is False or os.environ.get("M5_ALLOW_FAST") == "1", "the tables come from a FAST debugging run; rerun data_extension.ipynb in full"
mv = tab("m4_metrics_validation").set_index(["model", "metric"])
mcv = tab("m4_metrics_cv", index_col=0)
cnt = tab("m4_validation_counts", index_col=0)
dl = tab("m4_deltas").set_index(["comparison", "metric"])
cc = tab("m4_cost_curve")
cw = cc.pivot(index="ratio", columns="model", values="cost_per_1000")
imp = tab("m4_importance").set_index(["model", "group"])
hyp = tab("m4_hypotheses").set_index(["hypothesis", "spec", "term"])
fg = tab("m4_fair_groups")
fd = tab("m4_fair_disparity").set_index(["model", "data", "grouping", "metric"])
mit = tab("m4_mitigation")
mitg = tab("m4_mitigation_groups")
grp = tab("m4_groups")
leak = tab("m3_leakage_check").set_index(["model", "scheme"])
h2t = tab("m3_h2_logit", index_col=0)
onset = tab("m3_errors_onset").set_index(["model", "outcome", "day_type"])["count"]
cvr = tab("cone_vs_radius", index_col=[0, 1])
wtr = tab("weather_trap_harvest")
mo = tab("groupby_month", index_col=0)
orat = tab("m3_odds_ratios").set_index(["feature_set", "feature"])
HEAD = "Training Oct-Dec (headline)"
T1, T2, T3 = "Tier 1 metro (≥ 3 M)", "Tier 2 large (1–3 M)", "Tier 3 small (< 1 M)"
TIERS = [T1, T2, T3]
TSHORT = {T1: "Tier 1 (metro)", T2: "Tier 2 (large)", T3: "Tier 3 (small)"}
VAL, OOF = "validation", "training OOF"
SPEC_A, SPEC_B = "A: Milestone 2 spec", "B: + today's index"
CONE, RAD, DOWN = "fire_cnt_up45_r300_all_log1p_z", "fire_cnt_r300_all_log1p_z", "fire_cnt_down45_r300_all_log1p_z"
IN, PKF = "fire_cnt_up45_r300_in_log1p_z", "fire_cnt_up45_r300_pk_log1p_z"
EPS = m4["fairness"]["eps_headline"]
PT = "threshold per tier, cost-optimal"


def V(model, metric, col="estimate"):
    return mv.loc[(model, metric), col]


def CV(model, metric):
    return mcv.loc[model, f"{metric}_mean"]


def D(comp, metric, col="validation_diff"):
    return dl.loc[(comp, metric), col]


def DCI(comp, metric, d=3):
    return ci(D(comp, metric), D(comp, metric, "ci_low"), D(comp, metric, "ci_high"), d)


def FG(model, data, grouping, group, metric):
    r = fg[(fg.model == model) & (fg.data == data) & (fg.grouping == grouping) & (fg.group == group)]
    return float(r[metric].iloc[0])


def FD(model, data, grouping, metric, col="estimate"):
    return float(fd.loc[(model, data, grouping, metric), col])


def MIT(model, method, data, metric):
    r = mit[(mit.model == model) & (mit.method.str.startswith(method)) & (mit.data == data)]
    return r[metric].iloc[0]


def MG(model, method, data, group, metric):
    r = mitg[(mitg.model == model) & (mitg.method.str.startswith(method)) & (mitg.data == data) & (mitg.group == group)]
    return float(r[metric].iloc[0])


def H(hid, spec, term, col):
    return float(hyp.loc[(hid, spec, term), col])


def be_ratio(model):
    cheaper = cw[model] < cw["Persistence"]
    return int(cheaper.idxmax()), int(cheaper.sum())


# ---------------------------------------------------------------------
# Inputs: Milestone 5
# ---------------------------------------------------------------------
dims = tab("m5_dataset_dims").set_index("data")
bal = tab("m5_split_balance").set_index("rows")
qa = tab("m5_quality_audit").set_index("check")
rep = tab("m5_reproduction")
frz = tab("m5_frozen_check")
act = tab("m5_schema_actions")
drift = tab("m5_drift_features")
dmon = tab("m5_drift_monthly")
dtier = tab("m5_drift_tier")
dom = tab("m5_domain_auc").set_index(["comparison", "features"])["cv_roc_auc"]
tsh = tab("m5_target_shift")
con = tab("m5_concept_test").set_index("term")
csum = tab("m5_concept_summary").assign(term=lambda d: d.term.str.replace("JOINT: ", "")).set_index("term")["value"]
cal = tab("m5_calibration")
msk = tab("m5_monthly_skill")
three = tab("m5_three_way")
tc = tab("m5_three_way_counts")
d5 = tab("m5_deltas").set_index(["comparison", "metric"])
gap = tab("m5_fire_gap_sensitivity")
rts = tab("m5_retrain_summary").set_index("model")
fsh = tab("m5_fair_shift")
fgr = tab("m5_fair_groups")
fdl = tab("m5_fair_deltas").set_index(["rule", "grouping", "metric"])
expo = tab("m5_exposure")
rel = tab("m5_label_relearned")
thrr = tab("m5_label_relearned_thresholds").set_index("city")

headl = tab("m6_headline").set_index(["season", "quantity"])["value"]
sprho = tab("spearman_matrix_harvest_train", index_col=0)["Index, day t+1 (target)"]
LAB = {"lr_full": "LR full", "dt_full": "DT full", "rf_full": "RF full", "hgb_full": "HGB full"}
FINAL5, BEST5 = LAB[m5["final_model"]], LAB[m5["best_ensemble"]]
S1 = "(1) initial model, initial data (Sep-Dec 2023)"
S2A = "(2a) initial model, zero-shot, all of 2024"
S2B = "(2b) initial model, zero-shot, Sep-Dec 2024"
S3A = "(3a) re-trained model, Sep-Dec 2024 test"
S3B = "(3b) re-trained model, combined data, purged CV"
SM, WW = "season-matched (Sep-Dec)", "whole wave"


def M3(setting, model, metric, col="estimate"):
    r = three[(three.setting == setting) & (three.model == model) & (three.metric == metric)]
    return float(r[col].iloc[0])


def M3CI(setting, model, metric, d=3):
    return ci(M3(setting, model, metric), M3(setting, model, metric, "ci_low"), M3(setting, model, metric, "ci_high"), d)


def TCN(setting, model, col):
    return tc[(tc.setting == setting) & (tc.model == model)][col].iloc[0]


def DL5(comp, metric, col="test_diff"):
    return float(d5.loc[(comp, metric), col])


def DL5CI(comp, metric, d=3):
    return ci(DL5(comp, metric), DL5(comp, metric, "ci_low"), DL5(comp, metric, "ci_high"), d)


def DR(feature, comp, col):
    return drift[(drift.feature == feature) & (drift.comparison == comp)][col].iloc[0]


def TS(period, grouping, group, col):
    return tsh[(tsh.period == period) & (tsh.grouping == grouping) & (tsh.group == group)][col].iloc[0]


def FS(setting, model, rule, grouping, metric, col="estimate"):
    r = fsh[(fsh.setting == setting) & (fsh.model == model) & (fsh.rule == rule) & (fsh.grouping == grouping) & (fsh.metric == metric)]
    return float(r[col].iloc[0])


def FSCI(setting, model, rule, grouping, metric, d=3):
    return ci(*(FS(setting, model, rule, grouping, metric, c) for c in ["estimate", "ci_low", "ci_high"]), d)


def FGR(setting, model, rule, grouping, group, col):
    r = fgr[(fgr.setting == setting) & (fgr.model == model) & (fgr.rule == rule) & (fgr.grouping == grouping) & (fgr.group == group)]
    return float(r[col].iloc[0])


def FDL(rule, grouping, metric, col="retrained_minus_zero_shot"):
    return float(fdl.loc[(rule, grouping, metric), col])


def EX(setting, group, col):
    return expo[(expo.setting == setting) & (expo.group == group)][col].iloc[0]


FS1, FS2A, FS2B, FS3A = "(1) initial, Sep-Dec 2023", "(2a) zero-shot, all 2024", "(2b) zero-shot, Sep-Dec 2024", "(3a) re-trained, Sep-Dec 2024"
R1, RT, REO = "single threshold", "threshold per tier", f"equalized odds, ε = {EPS}"
CT = "city-size tier"

# Frequently used numbers
be_lr, n_lr = be_ratio("LR full")
fpr_lr = {t: FG("LR full", VAL, CT, t, "fpr") for t in TIERS}
fpr_pt = {t: MG("LR full", PT, VAL, t, "fpr") for t in TIERS}
cost_single_v, cost_pt_v = MIT("LR full", "none", VAL, "cost_per_1000"), MIT("LR full", PT, VAL, "cost_per_1000")
N_I, N_N, N_T = (int(dims.loc[k, "city_days_N"]) for k in ["initial wave", "new wave (2024)", "total"])
P_T = int(dims.loc["total", "master_columns_P"])
rate_ref_all, rate_new_all = TS(WW, "all", "all cities", "rate_ref"), TS(WW, "all", "all cities", "rate_new")
rate_ref_sm, rate_new_sm = TS(SM, "all", "all cities", "rate_ref"), TS(SM, "all", "all cities", "rate_new")
nov = tsh[(tsh.grouping == "month") & (tsh.group.astype(str).str.zfill(2) == "11")].iloc[0]
gap_dates_2024 = [d for d in m5["fire_gap_days"] if d.startswith("2024")]
sig_sm = drift[(drift.comparison == SM) & (drift.significant_q05 == 1)]
n_feat_tested = int((drift.comparison == SM).sum())
psi_mod_sm = drift[(drift.comparison == SM) & (drift.psi >= 0.10)].sort_values("psi", ascending=False)
psi_mod_ww = drift[(drift.comparison == WW) & (drift.psi >= 0.10)].sort_values("psi", ascending=False)
LR_SET = {"lr_p": csum["lr_p"], "wald_p": csum["wald_cluster_p"]}
con_sig = con[(con.p_interaction_cluster < 0.05) & ~con.index.str.startswith("wave")]
cal_v = cal[(cal.bin == "ALL")].set_index("setting")
lr_zs_pr, lr_i_pr, lr_rt_pr = M3(S2B, "LR full", "pr_auc"), M3(S1, "LR full", "pr_auc"), M3(S3A, FINAL5, "pr_auc")
TERM_LABEL = {"persist_margin": "Today's index margin", "temp_mean_c": "Mean temperature", "stagnant": "Stagnant air",
              "rh_mean_pct": "Relative humidity", "temp_range_c": "Temperature range", "vec_len_kmh": "Vector-mean wind",
              "fire_log1p": "Upwind fires (log)"}


N_TEST_SPIKES = int(bal.loc["re-training: test (Sep-Dec 2024)", "spikes"])
assert N_TEST_SPIKES == int(TS(SM, "all", "all cities", "spikes_new"))
# Directional claims in the text, checked against the tables
assert len(psi_mod_sm) < n_feat_tested / 2, "'Most feature shifts were small'"
assert dom[(WW, "all model features (no month, no city)")] < 0.6, "'weakly for the whole wave'"
assert csum["lr_p"] < 0.05 and len(con_sig) > 0, "'the relation changed'"
assert M3(S2B, "LR full", "precision") > M3(S1, "LR full", "precision") and M3(S2B, "LR full", "f1") > M3(S1, "LR full", "f1"), "'Precision and F1 rose'"
assert M3(S2B, "LR full", "cost_per_1000") > M3(S1, "LR full", "cost_per_1000"), "'cost of errors grew'"
assert cal[(cal.bin == "ALL") & (cal.setting == "zero-shot, Sep-Dec 2024")].pipe(lambda d: (d.mean_predicted < d.observed_rate).all()), "'under-predicted'"
assert m5["final_model"] == "lr_full", "text assumes LR full stays the final model"
assert not d5.loc[("LR full (re-trained) − LR full (zero-shot)", "pr_auc"), "ci_excludes_0"], "'did not raise the ranking skill of the final model'"
assert DL5("LR full (zero-shot) − Persistence", "cost", "ci_high") < 0, "'still cheaper than persistence'"
assert all(not fdl.loc[(R1, g, m), "ci_excludes_0"] for g in ["country", CT] for m in ["eo_diff", "pe_diff", "eop_diff", "dp_diff", "dir_vs_priv_max"]), "'single-threshold gaps within uncertainty'"
assert all(TS(SM, "tier", t, "rate_new") > TS(SM, "tier", t, "rate_ref") for t in TIERS), "'Every tier saw more spikes'"
assert DR("fire_cnt_r300_all", SM, "new_mean") < DR("fire_cnt_r300_all", SM, "ref_mean") and DR("fire_cnt_up45_r300_in", SM, "new_mean") < DR("fire_cnt_up45_r300_in", SM, "ref_mean")
assert all(FGR(FS2B, "LR full", R1, CT, t, "fpr") > FGR(FS1, "LR full", R1, CT, t, "fpr") for t in TIERS), "'false-alarm rate rose in every tier'"
mp_t1 = EX(FS2B, T1, "missed_person_days_m") / EX(FS2B, "all cities", "missed_person_days_m")
assert mp_t1 > 0.5, "'most in Pakistani metros' (Tier 1 = Lahore, Faisalabad, Rawalpindi)"
THR4 = m4["mitigation_thresholds"]["LR full"][PT]
THR5 = m5["final_model_thresholds"][RT]
spread4, spread5 = max(THR4.values()) - min(THR4.values()), max(THR5.values()) - min(THR5.values())
assert spread5 < spread4 / 2, "'per-tier thresholds nearly converge'"
assert fdl.loc[(RT, CT, "dir_vs_priv_max"), "ci_excludes_0"], "'tier DIR higher than with the Milestone 4 tier thresholds'"


# Claims that are new in the final paper
assert psi_mod_sm.iloc[0].feature == "fire_cnt_r300_all" and DR("stagnant", SM, "test").startswith("chi") and DR("fire_cnt_r300_all", SM, "test") == "KS"
assert DR("fire_cnt_up45_r300_pk", SM, "new_mean") > DR("fire_cnt_up45_r300_pk", SM, "ref_mean") and DR("stagnant", SM, "new_mean") > DR("stagnant", SM, "ref_mean")
assert DR("pm2_5_mean_ugm3", SM, "new_mean") > DR("pm2_5_mean_ugm3", SM, "ref_mean")
assert (frz["max_abs_diff"] == 0).all(), "'the same values to four decimals' (the table holds four decimals)"
SIG_PT = fdl.sort_index().loc[(RT, CT)]
assert SIG_PT.loc["dp_diff", "ci_excludes_0"] and FDL(RT, CT, "dp_diff") > 0, "'tier ΔDP is higher with the re-chosen tier thresholds'"
assert set(SIG_PT.index[SIG_PT.ci_excludes_0]) == {"dp_diff", "dir_vs_priv_max"}, "'the other per-tier changes are within uncertainty'"
assert FD("LR full", OOF, CT, "dp_diff") < FD("LR full", VAL, CT, "dp_diff") / 2, "'ΔDP is much smaller where base rates are nearly equal'"
assert sprho.drop("Index, day t+1 (target)").idxmax() == "Index, day t" and sprho.idxmin() == "Wind speed", "'strongest positive and negative links'"
assert imp["mean"].drop([(m_, "AQ history (today, lags 1–2)") for m_ in ["LR full", "RF full", "HGB full"]]).max() < 0.05, "'no other group costs more than 0.05'"


def updown(a, b, up="rose", down="fell", same="stayed level"):
    return up if b > a else down if b < a else same


# =====================================================================
# Front matter (one column)
# =====================================================================
blocks.append({"t": "title", "text": "Forecasting Trans-Boundary Smog Spikes in Punjab under Data Drift: A Leakage-Free, Fairness-Audited Alert Tested on a 2024 Wave"})
blocks.append({"t": "authors", "text": "Munir Tariq, Ismail Nooruddin, Bilal Ayub"})
blocks.append({"t": "affil", "text": "Data Science for Social Good, Habib University, Karachi, Pakistan"})
blocks.append({"t": "abstract", "items": [
    "Each winter, crop-fire smoke and city emissions collect over Punjab, on both sides of the Pakistan–India border. "
    "We built a next-day smog-spike alert for 11 cities and tested whether it stays accurate and fair on a new year of data. "
    f"We merged CAMS air quality, weather and VIIRS fire detections into {N_I:,} city-days (August 2022–December 2023). We then added {N_N:,} city-days from 2024 with the same pipeline. "
    "A spike is a day above the city's 90th percentile of a Composite Smog Index. "
    "We compared persistence, logistic regression (LR), a decision tree, a random forest and gradient boosting. We used purged, week-grouped cross-validation, and a missed spike cost five false alarms. "
    "We audited the alerts by country and city-size tier, and tested reweighing and per-tier thresholds. "
    f"A sparse LR on today's index margin and temperature matched persistence on ranking (PR-AUC {f(lr_i_pr, 3)} against {f(M3(S1, 'Persistence', 'pr_auc'), 3)}). It cost less at every cost ratio from {be_lr}:1. The ensembles did not improve on it. "
    f"In 2024 the next-day spike rate rose from {pct(rate_ref_all)}% to {pct(rate_new_all)}%. Most feature shifts were small, but the relation between stagnation, fires and spikes changed (likelihood-ratio p {pv(LR_SET['lr_p'])}). "
    f"Applied unchanged to September–December 2024, the LR kept a PR-AUC of {f(lr_zs_pr, 3)}. Re-training gave {f(lr_rt_pr, 3)}. "
    "The model under-predicted the higher 2024 spike rate, and errors cost more. Under one threshold, the fairness gaps between tiers did not change beyond their uncertainty. "
    "We recommend a monitored alert that is re-calibrated each season, audited by city tier and reviewed by people."]})
blocks.append({"t": "indexterms", "text": "Air pollution, early warning, concept drift, algorithmic fairness, crop-residue burning, Punjab."})
section("two")

# =====================================================================
# I. Introduction
# =====================================================================
h1("Introduction")
p("Every October and November, farmers in Indian and Pakistani Punjab burn rice stubble to clear fields for wheat. "
  "The smoke joins city emissions under cold, still winter air. Fine-particle levels in Lahore, Faisalabad and the Indian Punjab cities then rise far above the "
  f"WHO 24-hour guideline of 15 µg/m³ {cite('who21')}. "
  f"A Punjab Smog Commission has published action plans for smog episodes {cite('epd')}. "
  f"Governments respond with school closures, traffic limits and action against brick kilns {cite('dawn24', 'dawn24b')}. These measures need a warning, and the warning must be right.")
p("Three features shape the problem. First, smoke crosses the border, so a city's air depends on fires it does not control. "
  "Second, an alert has two errors with unequal costs. A missed spike leaves children, the elderly and outdoor workers exposed. "
  "A false alarm closes schools and stops daily-wage work for nothing. Both costs fall on people, and they may fall unevenly across places. "
  "Third, the data change from year to year, and an alert tuned on one winter must survive the next.")
p("The work serves SDG 3 (targets 3.9 and 3.d: illness from air pollution and early warning). It also serves SDG 11 (target 11.6: urban air quality) and SDG 13 (climate action). "
  "The cross-border question also relates to SDG 17.")
p(f"Satellite and transport-model studies link post-monsoon residue fires to winter smog downwind {cite('cusworth18', 'jethva19', 'tariq15')}. "
  f"Machine-learning models of air quality are common {cite('rybarczyk18')}. They rarely test whether fire counts add next-day skill beyond today's air quality. "
  "They also rarely test whether an alert treats places fairly or survives a new year of data.")
p("**Research hypotheses.** Each uses only information known on day *t*:", noindent=True)
bullets(["**H1** Fires in the upwind cone raise the next-day smog index beyond the plain radius count.",
         "**H2** Stagnation, humidity, no rain and a large day–night temperature range each raise the odds of a spike.",
         "**H3** The fire effect is stronger on stagnant days.",
         "**H4** India-origin fires raise the next-day index in Pakistani cities, more near the border.",
         "**H5** A model with fire and weather features beats persistence and a weather-only model.",
         "**H6** The learned relation holds on a new year (no concept drift), and the alert keeps its skill and fairness."])
p("**Contributions.** (i) An audited city-day dataset for 11 cross-border cities, extended to 2024. "
  "(ii) A leakage-free comparison of five model families under asymmetric costs. "
  "(iii) A geographic fairness audit with mitigation and a Pareto analysis. "
  "(iv) Drift, zero-shot and re-training tests, with a second fairness audit. "
  "(v) A FATEN-based plan for a living-lab pilot.", noindent=True)

# =====================================================================
# II. Data
# =====================================================================
h1("Data Curation and Master Dataset Inventory")
h2("Sources")
p("The study covers 11 cities: Lahore, Faisalabad, Multan, Rawalpindi, Sialkot, Rahim Yar Khan and Islamabad in Pakistan, and Amritsar, Ferozepur, Ludhiana and Jalandhar in India. "
  f"Air quality comes from the CAMS global atmospheric composition forecasts {cite('cams21')} on a 0.4° grid, through the Open-Meteo API {cite('zipp23')}. "
  "These are forecast-based estimates, not a reanalysis. Open-Meteo also supplies the weather. "
  f"Fire detections come from the VIIRS 375 m product {cite('schroeder14')} through NASA FIRMS {cite('firms')}. "
  f"Air quality and weather are gridded model estimates, not monitor readings. {next_fig()} shows the study area and the pipeline, and {next_table()} lists the streams for both waves.")
h2("Automated ingestion and schema reconciliation")
lead_ok = int(rep["cells_differing_from_lead_in"].sum()) == 0
_bad = rep[rep.cells_differing_from_lead_in > 0]
assert (_bad.table == "master_daily").all() and all(c.strip().startswith("target_") for cs in _bad.columns_differing for c in cs.split(",")), "only the Dec-2023 next-day targets may differ"
assert lead_ok or (_bad.table == "master_daily").all()
p("One module holds the cleaning steps of all three streams and takes the date window as an argument. "
  "The 2024 rows get the z-scores, log decisions, index weights and spike thresholds learned on the 2022–23 training rows. "
  "Nothing is re-learned, so the label definition stays fixed. "
  "Re-learning the frozen parameters on the training rows gave the same values to four decimals. "
  "A rebuild of 2022–23 with this code reproduced every earlier table cell inside the modelling window (Supplement Table S2). "
  "The only exceptions are the next-day targets of 29–31 December 2023, which now point into 2024 instead of being empty.")
raw_n = tab("m5_schema").groupby("stream").agg(files=("file", "nunique"), rows=("rows", "sum"))
assert raw_n.files.to_dict() == {"air quality": 11, "fire": 6, "weather": 11}, raw_n.files.to_dict()
RAW = lambda k, unit: f"{raw_n.files[k]} files, {int(raw_n.rows[k]):,} {unit}"
table("Dataset inventory", ["Stream", "Raw input", "Daily processing"],
      [["Air quality", f"CAMS through Open-Meteo: {RAW('air quality', 'hourly rows')}", "Set negatives to 0, fill gaps ≤ 6 h, keep days with ≥ 18 valid hours, build the index and label"],
       ["Weather", f"Open-Meteo: {RAW('weather', 'hourly rows')}", "Daily means, temperature range, rain total, vector-mean wind and stagnation (< 2 km/h)"],
       ["Fire", f"NASA FIRMS: {RAW('fire', 'detections')}", "Keep vegetation fires of nominal or high confidence in the study box, count by cone, radius and origin"],
       ["Master", f"{N_I:,} initial + {N_N:,} new = {N_T:,} city-days", f"Join on city, country and date, add lags and targets within each city: {P_T} columns"]],
      [720, 1780, 2400], align="left",
      note="Initial wave: 4 August 2022–31 December 2023. New wave: 1 January–29 December 2024. The raw files also cover other dates, which are dropped.")
p("The reconciliation handled two file formats, three column orders, inconsistent file names, different clocks, an early file end and missing satellite days (Supplement Table S1). "
  "Columns are matched by name, never by position. GMT and UTC times shift to UTC+5 before the date is taken. "
  "The Ludhiana weather file ends on 29 December 2024, so every stream ends there. "
  f"VIIRS has no detection anywhere in India or Pakistan on {len(gap_dates_2024)} dates of 2024, including 3–5 November in the burning season. "
  "We flag these dates but keep the counts at 0, as in 2022–23. A sensitivity run drops the affected rows.")
h2("Target and predictors")
p("The **Composite Smog Index** is 0.40·z(PM2.5) + 0.12·[z(PM10) + z(NO2) + z(SO2) + z(O3) + z(CO)], with log(1 + x) on skewed pollutants. "
  "A **spike** is a day whose index reaches the 90th percentile of that city's training October–March days. "
  f"The thresholds run from {f(grp.spike_threshold.min())} to {f(grp.spike_threshold.max())}. "
  "The model predicts the spike label of day *t* + 1 from 42 features of day *t*. "
  "Three are today's index and its two lags, as margins over the city threshold. Four are upwind fire counts (±45° cone, 300 km, lags 0–3). "
  "The rest are 14 weather features and 21 month and city dummies. The **full** set keeps all 42. The **no-fire** set drops the 4 fire columns, and the **weather-only** set also drops the 3 index columns.")
p(f"After dropping rows without a target or with flagged days, the expanded data hold {int(dims.loc['total', 'model_rows_after_drops']):,} modelling rows "
  f"({int(dims.loc['initial wave', 'model_rows_after_drops']):,} initial, {int(dims.loc['new wave (2024)', 'model_rows_after_drops']):,} new) "
  f"and {int(dims.loc['total', 'spikes_next_day'])} next-day spikes. The master has {P_T} columns.")

figure("1_study_pipeline", f"Study area and data pipeline. (a) The 11 cities and the VIIRS vegetation-fire detections of October–November 2023. "
       "The cone marks the area upwind of Lahore on 29 October 2023 (±45°, 300 km). Borders: Natural Earth, with dashed lines for disputed or indefinite boundaries. "
       "(b) Steps from the raw files to the model inputs. The daily wind of each city also sets its fire cone.",
       "Two panels. Left: map of Punjab with 11 study cities, crop-fire detections in Pakistan and India, the border and an upwind cone east of Lahore. "
       "Right: flow chart from air quality, weather and fire sources through schema reconciliation and daily tables to one master table, 42 features and the next-day spike target.", full=True)

# =====================================================================
# III. EDA
# =====================================================================
h1("Exploratory Data Analysis and Driver Analysis")
hv = cvr.loc[(HEAD, "All Pakistani (7)")]
st, hu, rf_ = wtr.iloc[0], wtr.iloc[1], wtr.iloc[2]
p(f"**Distribution and correlation** ({next_fig()}). Today's index reaches the city threshold on {pct(headl[('train', 'share of rows at or above the city threshold today')])}% of training city-days. "
  f"Pooled over the cities, next-day smog correlates most with today's index (ρ = {f(sprho['Index, day t'])}). Upwind fires ({f(sprho['Fires in cone (t)'])}) and humidity ({f(sprho['Humidity'])}) follow. "
  f"Wind speed has the strongest negative link ({f(sprho['Wind speed'])}).")
p(f"**Season.** Spikes cluster in December ({f(mo.loc[12, 'spike_share_pct'], 1)}% of training city-days) and January ({f(mo.loc[1, 'spike_share_pct'], 1)}%). "
  f"October and November have {f(mo.loc[10, 'spike_share_pct'], 1)}% and {f(mo.loc[11, 'spike_share_pct'], 1)}%, although fires peak then. "
  "Fires alone therefore do not explain the spikes.")
p(f"**Fires and weather.** In the training harvest season, fires in the ±45° upwind cone at 300 km correlate with next-day smog. The median Spearman ρ over the Pakistani cities is {f(hv['upwind cone (up45, 300 km)'])}. "
  f"The plain circle gives {f(hv['no cone (300 km)'])} and a downwind placebo cone {f(hv['downwind placebo (down45, 300 km)'])}. "
  f"After a stagnant day, {f(st['spike_rate_with_pct'], 1)}% of next days were spikes (Fig. 2c), against {f(st['spike_rate_without_pct'], 1)}% otherwise. "
  f"Humid days gave {f(hu['spike_rate_with_pct'], 1)}% against {f(hu['spike_rate_without_pct'], 1)}%. No rain day was followed by a spike (0 of {int(rf_['days_without'])}).")
aq_imp = imp.loc[("LR full", "AQ history (today, lags 1–2)"), "mean"]
p(f"**Drivers.** Shuffling the AQ-history columns costs {f(aq_imp, 3)} of validation PR-AUC for LR, and shuffling the fire columns costs at most "
  f"{f(max(imp.loc[(m, 'Upwind fires (t, lags 1–3)'), 'mean'] for m in ['LR full', 'RF full', 'HGB full']), 3)} for any model. "
  f"The L1-penalised LR keeps two of 42 columns: today's margin (OR {f(orat.loc[('full', 'persist_margin'), 'odds_ratio'])} per SD) "
  f"and mean temperature (OR {f(orat.loc[('full', 'temp_mean_c'), 'odds_ratio'])} per SD). "
  "Fig. 2d shows the same ranking for all three models: no other group costs more than 0.05. "
  "Fires are linked to smog levels (H1), but their counts add little once today's index is known. "
  f"{next_table()} gives the hypothesis tests.")

figure("2_eda", "Exploratory analysis and drivers. (a) Today's index minus the city threshold, training rows (August 2022–August 2023). "
       "(b) Spearman correlation with the next-day index and (c) city-days followed by a spike, October–December 2022, all cities pooled. (c) has CIs only for days with the condition. "
       "(d) Loss in validation PR-AUC when a feature group is shuffled (mean ± 1 SD, 30 repeats). It shows groups with a mean change of at least 0.01 in some model.",
       "Four panels: histogram of the index margin, bars of Spearman correlations, spike rates with and without four weather conditions, and permutation importance for three models.", full=True)
h1_p, h4_p = H("H1", SPEC_A, CONE, "p_one_sided_city"), H("H4", SPEC_A, IN, "p_one_sided_city")
fisher_p = h2t.loc["rain_day (Fisher exact, all train rows)", "p_one_sided_city"]
table("Hypothesis tests on the training rows",
      ["", "Evidence", "Verdict"],
      [["H1", f"β (cone) {f(H('H1', SPEC_A, CONE, 'coef'), 3)}, p {pv(h1_p)}. With today's index, p {pv(H('H1', SPEC_B, CONE, 'p_one_sided_city'))}. Placebo β {f(H('H1 placebo', SPEC_A, DOWN, 'coef'), 3)}", "Supported" if h1_p < 0.05 else "No"],
       ["H2", f"OR stagnant {f(h2t.loc['stagnant', 'odds_ratio'])}, humidity {f(h2t.loc['rh_mean_pct_sd', 'odds_ratio'])}/SD, temp. range {f(h2t.loc['temp_range_c_sd', 'odds_ratio'])}/SD. Rain: Fisher p {pv(fisher_p)}", "Supported"],
       ["H3", f"β (fire × stagnant) {f(H('H3', SPEC_A, 'cone_x_stagnant', 'coef'), 3)}", "Supported" if H("H3", SPEC_A, "cone_x_stagnant", "p_one_sided_city") < 0.05 else "No"],
       ["H4", f"β (India) {f(H('H4', SPEC_A, IN, 'coef'), 3)}, p {pv(h4_p)}. Pakistan-origin β {f(H('H4', SPEC_A, PKF, 'coef'), 3)}", "Supported" if h4_p < 0.05 else "No"],
       ["H5", f"LR − persistence ΔPR-AUC {DCI('LR full − Persistence', 'pr_auc')}. Cheaper from {be_lr}:1", "Partly"]],
      [300, 3700, 900], align="left",
      note="H1, H3, H4: OLS of the next-day index, city-clustered SE, one-sided p. H2: Logit on rain-free Sep–Feb days. Fire terms per SD of log(1 + count). H5: validation.")

# =====================================================================
# IV. Modelling
# =====================================================================
h1("Predictive Modeling and Architecture Evaluation")
h2("Leakage-free validation")
la = leak.loc[("LR full", "(a) random stratified 80/20 split"), "pr_auc_mean"]
ld = leak.loc[("LR full", "(d) purged + embargoed 5 × 5 StratifiedGroupKFold (ours)"), "pr_auc_mean"]
p("The outer split is chronological: training 6 August 2022–31 August 2023 (4,246 city-days, 204 spikes), validation 4 September–30 December 2023 (1,298, 89). "
  "Inside training we use purged, repeated StratifiedGroupKFold (5 folds × 5 repeats). The group is the calendar week shared by all cities. "
  "The purge drops fit rows whose target day is held out, and an embargo drops rows whose index lags contain a held-out day. "
  f"On the same rows, a random stratified split scores LR at PR-AUC {f(la, 3)} against {f(ld, 3)} for our design, "
  f"so random splits overstate skill {cite('roberts17')}. We rank models by PR-AUC, which suits rare events {cite('saito15')}. {next_fig()} shows the full evaluation design.")
h2("Models and hyperparameter search")
p(f"Persistence (\"tomorrow repeats today\") is the benchmark. LR and a decision tree (DT) are the baselines, tuned by grid search. "
  f"A random forest (RF) {cite('breiman01')} and histogram gradient boosting (HGB) {cite('friedman01', 'ke17')} are the advanced models, tuned by random search with 60 draws {cite('bergstra12')}. "
  f"All searches used the same 25 folds and scikit-learn pipelines {cite('pedregosa11')}. The regressions used statsmodels {cite('seabold10')}. HGB early stopping was off, because its random hold-out leaks neighbouring days. "
  "The final-model rule was fixed in advance: the highest CV PR-AUC among the full-feature models. Ties within 0.005 go to the simpler model.")
figure("3_design", "Evaluation design. (a) Training and test periods of settings (1) to (3b), which Section VI defines. "
       "(b) Purge and embargo around one held-out week.",
       "Timeline of the training and test periods of the initial, zero-shot and re-trained models, and a strip of days that shows one purged day before and three embargoed days after a held-out week.")
SHOWM = ["Persistence", "LR full", "DT full", "RF full", "HGB full"]
rows = [[m, f(V(m, "accuracy"), 3), f(V(m, "precision"), 3), f(V(m, "recall"), 3), f(V(m, "f1"), 3), f(V(m, "roc_auc"), 3),
         f(V(m, "pr_auc"), 3), f(V(m, "cost_per_1000"), 1), f(CV(m, "pr_auc"), 3)] for m in SHOWM]
tb_m4 = table("Validation, Sep–Dec 2023, at the 5:1 thresholds", ["Model", "Acc.", "Prec.", "Rec.", "F1", "ROC", "PR", "Cost", "CV PR"],
              rows, [1020, 500, 500, 480, 460, 500, 460, 520, 680],
              note="ROC, PR = ROC-AUC and PR-AUC. Cost = (5·FN + FP) per 1,000 city-days. CV PR = mean PR-AUC over 25 purged folds.")
p(f"**The ensembles do not beat LR** ({tb_m4}). RF reaches a validation PR-AUC of {f(V('RF full', 'pr_auc'), 3)} and HGB {f(V('HGB full', 'pr_auc'), 3)}, "
  f"against {f(V('LR full', 'pr_auc'), 3)} for LR. RF − LR is {DCI('RF full − LR full', 'pr_auc')}, and RF wins {int(D('RF full − LR full', 'pr_auc', 'cv_folds_a_better'))} of 25 CV folds. "
  f"Both ensembles beat the tree on CV PR-AUC. Under the fixed rule, LR full is the final model. "
  f"**Accuracy misleads:** never alerting scores {pct(V('Majority class', 'accuracy'))}% accuracy. "
  f"**Persistence is hard to beat on ranking**, but LR catches {int(onset.loc[('LR full', 'TP', 'onset')])} of the {int(onset.loc[('Persistence', 'FN', 'onset')])} onset days that persistence misses by construction.")
h2("Asymmetric costs")
p(f"We weight a missed spike as five false alarms. This is a stated policy assumption, informed by the health burden of air pollution {cite('pandey21')}. "
  "Each model's threshold minimises 5·FN + FP on its out-of-fold training predictions. "
  f"At 5:1 LR costs {f(cw.loc[5, 'LR full'], 1)} per 1,000 city-days, against {f(cw.loc[5, 'Persistence'], 1)} for persistence and {f(V('Majority class', 'cost_per_1000'), 1)} for never alerting ({next_fig()}). "
  f"LR is cheaper than persistence at {n_lr} of 20 ratios, from {be_lr}:1 upwards.")
figure("4_cost_curve", "Validation cost by the cost ratio of a missed spike to a false alarm (September–December 2023). Model thresholds are re-chosen on out-of-fold training predictions at each ratio.",
       "Line chart of validation cost for cost ratios from 1:1 to 20:1. Persistence costs most from 3:1 upwards, and the four models stay close together.")
pers_worst = [r_ for r_ in cw.index if cw.loc[r_, "Persistence"] > cw.loc[r_, ["LR full", "DT full", "RF full", "HGB full"]].max()]
assert min(pers_worst) == 3 and pers_worst == list(range(3, 21)), "alt text of Fig. 4"

# =====================================================================
# V. Fairness
# =====================================================================
h1("Algorithmic Bias, Fairness and Ethics Audit")
h2("Sensitive attributes and metrics")
p("Our units are places, so the sensitive attribute is **geography**: country (Pakistan, India) and a city-size tier from census population, a socio-economic proxy. "
  f"Tier 1 metros have ≥ 3 million people (Lahore, Faisalabad, Rawalpindi). Tier 2 cities have 1–3 million (Multan, Ludhiana, Amritsar, Islamabad). Tier 3 cities have < 1 million (Jalandhar, Sialkot, Rahim Yar Khan, Ferozepur). "
  f"Pakistani populations come from the 2023 census {cite('pbs25', 'citypop_pk')} and Indian populations from the 2011 census {cite('citypop_in')}. "
  f"An alert is the positive prediction. We compute the demographic-parity gap in alert rates (ΔDP) and the disparate impact ratio (DIR), with the 80% rule read two-sided (0.8–1.25) {cite('feldman15')}. "
  f"We also compute equal opportunity (ΔTPR), predictive equality (ΔFPR) and the equalized-odds gap (EO), which is the larger of the two {cite('hardt16')}. "
  f"With unequal base rates, these criteria cannot all hold at once {cite('chouldechova17', 'mehrabi21')}.")
h2("Audit results")
base_v = {t: FG("LR full", VAL, CT, t, "base_rate") for t in TIERS}
rows = []
for gname, g_ in [("Country", "country"), ("City tier", CT)]:
    for rule, rl in [(R1, "one"), (RT, "per tier")]:
        lo_, hi_ = FS(FS1, "LR full", rule, g_, "dir_vs_priv_min"), FS(FS1, "LR full", rule, g_, "dir_vs_priv_max")
        rows.append([gname, rl, f(FS(FS1, "LR full", rule, g_, "dp_diff"), 3), f(lo_) if g_ == "country" else f"{f(lo_)}–{f(hi_)}",
                     f(FS(FS1, "LR full", rule, g_, "eop_diff"), 3), f(FS(FS1, "LR full", rule, g_, "pe_diff"), 3), f(FS(FS1, "LR full", rule, g_, "eo_diff"), 3)])
tb_v = table("Group fairness of the LR alert, Sep–Dec 2023", ["Groups", "Threshold", "ΔDP", "DIR", "ΔTPR", "ΔFPR", "EO"], rows,
             [780, 780, 560, 900, 620, 620, 600],
             note="DIR compares India with Pakistan, and Tiers 2 and 3 with Tier 1. Equality means 0 for each gap and 1 for the DIR. 95% CIs: Supplement Table S7.")
p(f"**Error rates are similar across countries:** recall {pct(FG('LR full', VAL, 'country', 'Pakistan', 'tpr'))}% in Pakistan and {pct(FG('LR full', VAL, 'country', 'India', 'tpr'))}% in India, "
  f"false-alarm rates {pct(FG('LR full', VAL, 'country', 'Pakistan', 'fpr'))}% and {pct(FG('LR full', VAL, 'country', 'India', 'fpr'))}%. "
  f"**Small cities bear more false alarms:** {pct(fpr_lr[T3])}% of clean days in Tier 3 against {pct(fpr_lr[T1])}% in metros "
  f"(ΔFPR {ci(FD('LR full', VAL, CT, 'pe_diff'), FD('LR full', VAL, CT, 'pe_diff', 'ci_low'), FD('LR full', VAL, CT, 'pe_diff', 'ci_high'))}, {tb_v}).")
p(f"**Alert rates follow the base rates.** Between tiers, ΔDP is {FSCI(FS1, 'LR full', R1, CT, 'dp_diff')}, and the DIR of {f(FD('LR full', VAL, CT, 'dir_vs_priv_max'))} fails the 80% rule. "
  f"But Tier 3 also had {pct(base_v[T3])}% spike days, against {pct(base_v[T1])}% in metros. "
  f"On the out-of-fold training predictions, where base rates are nearly equal, ΔDP is only {f(FD('LR full', OOF, CT, 'dp_diff'), 3)}. "
  "Demographic parity is therefore the wrong target here, and equalized odds fits the problem better.")
h2("Mitigation and the fairness–accuracy trade-off")
p(f"Reweighing {cite('kamiran12')} barely changes the LR alerts, because each city's own threshold equalises the training base rates by design. "
  f"Per-tier 5:1 thresholds, chosen on out-of-fold predictions, cut the small-city false-alarm rate from {pct(fpr_lr[T3])}% to {pct(fpr_pt[T3])}%. "
  f"They lower the cost from {f(cost_single_v, 1)} to {f(cost_pt_v, 1)} per 1,000 city-days, with recall {f(MIT('LR full', 'none', VAL, 'recall'), 3)} → {f(MIT('LR full', PT, VAL, 'recall'), 3)}. "
  f"Equalized-odds thresholds at ε = {f(EPS)} give the same validation result. "
  f"On training data, tightening ε trades cost for fairness along a Pareto frontier ({next_fig()}). The frontier is flat down to an equalized-odds gap of about 0.02 and then turns steeply up.")
figure("5_pareto", "Fairness–cost trade-off across city tiers (out-of-fold training predictions). Lines join each model's Pareto-efficient rules. "
       "Open rings mark two rules that share points with other rules.",
       "Scatter plot of cost against the equalized-odds gap for logistic regression and random forest, with a step line for each Pareto frontier.")

# =====================================================================
# VI. Data expansion, drift and re-training
# =====================================================================
h1("Data Expansion, Drift and Model Re-training")
h2("Design")
p(f"Dataset shift can affect the inputs (covariate shift), the label frequency (prior shift) or the relation between them (concept drift) {cite('morenotorres12', 'gama14')}. "
  f"We compare the initial wave with 2024. Continuous features get two-sample Kolmogorov–Smirnov (KS) tests {cite('massey51')}, and categorical ones get χ² tests. "
  "The Population Stability Index (PSI) uses 10 reference-decile bins. "
  f"P-values get the Benjamini–Hochberg correction {cite('bh95')}. PSI bands follow an industry rule of thumb: < 0.10 stable, 0.10–0.25 moderate, ≥ 0.25 major. "
  f"These cut-offs lack academic support, and PSI should be read with the sample sizes and bin count {cite('yurdakul20')}. "
  "The initial wave holds two Aug–Dec seasons but one Jan–Jul, so we also compare Sep–Dec only (season-matched). "
  f"A domain classifier tests the joint shift {cite('rabanser19')}. "
  "The concept test is a pooled logit with 2024 × predictor interactions on rain-free Sep–Feb days, with city fixed effects.")
p("**Evaluation settings** (Fig. 3a). (1) The saved initial model on its own validation season, Sep–Dec 2023. "
  "(2) The same model and thresholds on 2024 without re-training (zero-shot): (2a) all of 2024 and (2b) Sep–Dec 2024. "
  f"(3) Models re-trained on {int(bal.loc['re-training: train', 'city_days']):,} rows from 2022-08 to 2024-08 with the same CV and search: "
  f"(3a) on the held-out Sep–Dec 2024 season ({int(bal.loc['re-training: test (Sep-Dec 2024)', 'city_days']):,} city-days, {int(bal.loc['re-training: test (Sep-Dec 2024)', 'spikes'])} spikes) and "
  "(3b) purged CV over the whole combined dataset.")
h2("Covariate shift")
dsm, dww = dom[(SM, "all model features (no month, no city)")], dom[(WW, "all model features (no month, no city)")]
p(f"With thousands of rows per wave, {len(sig_sm)} of {n_feat_tested} features differ significantly in the season-matched comparison (q < 0.05). "
  f"Most shifts are small ({next_fig()} and Supplement Table S4). "
  + f"The largest season-matched PSI is {f(psi_mod_sm.iloc[0].psi)}, for all fires within 300 km (KS distance {f(DR('fire_cnt_r300_all', SM, 'statistic'), 3)}, q {pv(DR('fire_cnt_r300_all', SM, 'q_value_bh'))}). "
  f"{['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six'][len(psi_mod_sm) - 1]} more features reach the moderate band. "
  f"The mean count of these fires fell from {f(DR('fire_cnt_r300_all', SM, 'ref_mean'), 1)} to {f(DR('fire_cnt_r300_all', SM, 'new_mean'), 1)} per city-day. "
  f"India-origin upwind fires fell from {f(DR('fire_cnt_up45_r300_in', SM, 'ref_mean'), 1)} to {f(DR('fire_cnt_up45_r300_in', SM, 'new_mean'), 1)}, but Pakistan-origin ones rose from {f(DR('fire_cnt_up45_r300_pk', SM, 'ref_mean'), 1)} to {f(DR('fire_cnt_up45_r300_pk', SM, 'new_mean'), 1)}. "
  f"Stagnant days rose from {pct(DR('stagnant', SM, 'ref_mean'))}% to {pct(DR('stagnant', SM, 'new_mean'))}% (χ² {f(DR('stagnant', SM, 'statistic'), 1)}, q {pv(DR('stagnant', SM, 'q_value_bh'))}). "
  f"Mean PM2.5 rose from {f(DR('pm2_5_mean_ugm3', SM, 'ref_mean'), 1)} to {f(DR('pm2_5_mean_ugm3', SM, 'new_mean'), 1)} µg/m³. "
  f"The domain classifier separates the waves weakly over the whole wave (ROC-AUC {f(dww, 3)}) and moderately within Sep–Dec ({f(dsm, 3)}).")
figure("6_psi", "Population Stability Index between the initial wave and 2024, for the ten features with the largest September–December value.",
       "Dot plot of the Population Stability Index of ten features, for September to December only and for the whole wave, with reference lines at 0.10 and 0.25.")
h2("Label shift and concept drift")
p(f"**The label shifted most.** With frozen thresholds, the next-day spike rate rose from {pct(rate_ref_all)}% to {pct(rate_new_all)}% overall "
  f"and from {pct(rate_ref_sm)}% to {pct(rate_new_sm)}% in Sep–Dec ({next_fig()}a). "
  f"November alone went from {pct(nov.rate_ref)}% to {pct(nov.rate_new)}% of city-days, the month of the November 2024 school closures {cite('dawn24')}. "
  f"Every tier saw more spikes: Tier 3 went from {pct(TS(SM, 'tier', T3, 'rate_ref'))}% to {pct(TS(SM, 'tier', T3, 'rate_new'))}% in Sep–Dec.")
figure("7_label_calibration", "Label shift and calibration with the frozen 2022–23 thresholds. (a) City-days followed by a spike, by calendar month. November is labelled. "
       "(b) Observed rate and mean predicted probability by month. All predictions are out of sample: out-of-fold until August 2023, then validation, then zero-shot.",
       "Two panels. Top: monthly spike rates for the initial wave and 2024, with November rising from 4.5 to 27.6 percent. Bottom: observed and predicted spike rates by month, with predictions below the observed peaks.")
sig_txt = ", ".join(f"{TERM_LABEL[t].lower()} (ratio of odds ratios {f(con.loc[t, 'ratio_of_or_new_vs_ref'])} [{f(con.loc[t, 'ratio_lo'])}, {f(con.loc[t, 'ratio_hi'])}])"
                    for t in con_sig.index)
p(f"**The relation changed as well.** Adding the 2024 interactions improves the pooled logit (likelihood-ratio χ² {f(csum['lr_stat'], 1)}, {int(csum['lr_df'])} df, p {pv(csum['lr_p'])}, "
  f"n = {int(csum['n']):,}, {int(csum['events'])} spikes). The city-cluster Wald test agrees (p {pv(csum['wald_cluster_p'])}). "
  + (f"The terms that changed are {sig_txt}. " if len(con_sig) else "No single term changed significantly. ")
  + f"Today's margin stays the strongest predictor in both waves (OR {f(con.loc['persist_margin', 'or_reference_wave'], 1)} per SD before, {f(con.loc['persist_margin', 'or_new_wave'], 1)} in 2024). "
  f"The 2024 intercept shift has a ratio of {f(con.loc['wave (new vs reference), intercept shift', 'ratio_of_or_new_vs_ref'])}, so spikes became likelier at the same predictor values.")
cz, cv23 = cal_v.loc["zero-shot, Sep-Dec 2024"], cal_v.loc["validation, Sep-Dec 2023"]
p(f"**Calibration decays.** The frozen LR predicted a mean spike probability of {f(cz.mean_predicted, 3)} for Sep–Dec 2024, while {f(cz.observed_rate, 3)} of city-days were followed by a spike. "
  f"For Sep–Dec 2023 the figures were {f(cv23.mean_predicted, 3)} and {f(cv23.observed_rate, 3)}. "
  f"The Brier score {updown(cv23.brier, cz.brier)} from {f(cv23.brier, 3)} to {f(cz.brier, 3)} (Fig. 7b).")
h2("Zero-shot generalization and re-training")
TW = ["Persistence", "LR full", "DT full", "RF full", "HGB full"]
SETS = [(S1, "(1)"), (S2A, "(2a)"), (S2B, "(2b)"), (S3A, "(3a)"), (S3B, "(3b)")]
rows = []
for s, sl in SETS:
    if sl == "(2a)":                                   # all of 2024: Supplement Table S5
        continue
    for m in TW:
        rows.append([sl, m] + [f(M3(s, m, k), 3) for k in ["accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc"]]
                    + [f(M3(s, m, "cost_per_1000"), 0)])
tb3 = table("Three-way performance audit at the 5:1 thresholds", ["", "Model", "Acc.", "Prec.", "Rec.", "F1", "ROC", "PR", "Cost"], rows,
            [330, 1000, 500, 500, 500, 480, 500, 480, 500], font=7,
            note="Settings as in Fig. 3(a). (3b) is the mean over 25 purged folds. Cost per 1,000 city-days. Supplement Table S5 has the CIs and setting (2a).")
dz = DL5("LR full (re-trained) − LR full (zero-shot)", "pr_auc")
p(f"**The ranking skill held** ({tb3}, {next_fig()}). Zero-shot on Sep–Dec 2024, LR full reached PR-AUC {M3CI(S2B, 'LR full', 'pr_auc')}, "
  f"against {f(lr_i_pr, 3)} on its own validation season, and ROC-AUC {updown(M3(S1, 'LR full', 'roc_auc'), M3(S2B, 'LR full', 'roc_auc'))} from {f(M3(S1, 'LR full', 'roc_auc'), 3)} to {f(M3(S2B, 'LR full', 'roc_auc'), 3)}. "
  f"Precision and F1 rose with the higher spike rate. "
  f"**The cost of errors grew** from {f(M3(S1, 'LR full', 'cost_per_1000'), 1)} to {f(M3(S2B, 'LR full', 'cost_per_1000'), 1)} per 1,000 city-days: "
  f"{int(TCN(S2B, 'LR full', 'fn'))} missed spikes and {int(TCN(S2B, 'LR full', 'fp'))} false alarms on {int(TCN(S2B, 'LR full', 'n')):,} city-days. "
  f"Persistence cost {f(M3(S2B, 'Persistence', 'cost_per_1000'), 1)}, so the model still saved {f(-DL5('LR full (zero-shot) − Persistence', 'cost'), 1)} per 1,000 city-days.")
hgb_sig = bool(d5.loc[("HGB full (re-trained) − HGB full (zero-shot)", "pr_auc"), "ci_excludes_0"])
p(f"**Re-training did not raise the ranking skill of the final model.** Re-tuned on the combined data, the fixed rule again chose {FINAL5}, with best ensemble {BEST5}. "
  f"The paired test-season difference re-trained − zero-shot for LR is {DL5CI('LR full (re-trained) − LR full (zero-shot)', 'pr_auc')} in PR-AUC "
  f"and {ci(DL5('LR full (re-trained) − LR full (zero-shot)', 'cost'), DL5('LR full (re-trained) − LR full (zero-shot)', 'cost', 'ci_low'), DL5('LR full (re-trained) − LR full (zero-shot)', 'cost', 'ci_high'), 1)} in cost. "
  f"For HGB it is {DL5CI('HGB full (re-trained) − HGB full (zero-shot)', 'pr_auc')}{', the only interval that excludes 0' if hgb_sig else ''}, and for RF {DL5CI('RF full (re-trained) − RF full (zero-shot)', 'pr_auc')}. "
  f"Re-trained, RF − LR is {DL5CI('RF full (re-trained) − LR full (re-trained)', 'pr_auc')} and HGB − LR {DL5CI('HGB full (re-trained) − LR full (re-trained)', 'pr_auc')}. "
  f"The CV PR-AUC of LR rose from {f(rts.loc['LR full', 'cv_pr_auc_initial'], 3)} to {f(rts.loc['LR full', 'cv_pr_auc_retrained'], 3)} with more training winters. "
  f"Fires still added no skill to LR (LR full ≡ LR no-fire), and AQ history still did: LR no-fire − LR weather-only {DL5CI('LR no-fire (re-trained) − LR weather-only (re-trained)', 'pr_auc')}.")
g_all = gap[(gap.subset == "all test rows") & (gap.model == "LR full (re-trained)")].iloc[0]
g_no = gap[(gap.subset == "without fire-gap rows") & (gap.model == "LR full (re-trained)")].iloc[0]
rl_f = rel[(rel.label_rule.str.startswith("frozen")) & (rel.model.str.endswith("(re-trained)"))].iloc[0]
rl_r = rel[(rel.label_rule.str.startswith("re-learned")) & (rel.model.str.endswith("(re-trained)"))].iloc[0]
p(f"**Sensitivity.** Dropping the {int(g_all.n - g_no.n)} test rows that read a VIIRS gap day moves the re-trained LR PR-AUC from {f(g_all.pr_auc, 3)} to {f(g_no.pr_auc, 3)}. "
  f"Re-learning the spike thresholds on the expanded training rows changes them by {f(thrr['change'].min())} to {f(thrr['change'].max())}. "
  f"The test spike rate falls to {pct(rl_r.test_spike_rate)}%, with a PR-AUC of {f(rl_r.pr_auc, 3)} for LR and {f(rel[(rel.label_rule.str.startswith('re-learned')) & (rel.model == 'Persistence')].pr_auc.iloc[0], 3)} for persistence. "
  "A moving threshold would hide part of the 2024 deterioration, so we keep the frozen label as the headline.")
figure("8_three_way", "PR-AUC by evaluation setting. Bars show 95% week-block bootstrap CIs, except in (3b), where they show ±1 SD over the 25 CV folds.",
       "PR-AUC of persistence, logistic regression, random forest and gradient boosting in four evaluation settings. The intervals overlap within every setting.")
h2("Fairness shift")
rows = []
for s, sl, model in [(FS1, "(1)", "LR full"), (FS2B, "(2b)", "LR full"), (FS3A, "(3a)", FINAL5)]:
    for rule, rl in [(R1, "one"), (RT, "per tier")]:
        rows.append([sl, rl, f(FS(s, model, rule, CT, "dp_diff"), 3), f"{f(FS(s, model, rule, CT, 'dir_vs_priv_min'))}–{f(FS(s, model, rule, CT, 'dir_vs_priv_max'))}",
                     f(FS(s, model, rule, CT, "eop_diff"), 3), f(FS(s, model, rule, CT, "pe_diff"), 3), f(FS(s, model, rule, CT, "eo_diff"), 3),
                     f(FS(s, model, rule, "country", "eo_diff"), 3)])
tbf = table("Fairness between city tiers before and after the data expansion", ["", "Threshold", "ΔDP", "DIR", "ΔTPR", "ΔFPR", "EO", "EO country"], rows,
            [430, 760, 520, 860, 560, 560, 540, 700],
            note="The last column compares countries, and the others compare city tiers. Terms as in the Section V table. 95% CIs: Supplement Table S7.")
fz1, fz2, fz3 = (FGR(s, mdl, R1, CT, T3, "fpr") for s, mdl in [(FS1, "LR full"), (FS2B, "LR full"), (FS3A, FINAL5)])
tz1 = (FGR(FS1, "LR full", R1, CT, T1, "fpr"), FGR(FS2B, "LR full", R1, CT, T1, "fpr"), FGR(FS3A, FINAL5, R1, CT, T1, "fpr"))
p(f"**Under one threshold, the tier gaps did not widen beyond their uncertainty** ({tbf}, {next_fig()}). "
  f"Zero-shot, the false-alarm rate rose in every tier: metros {pct(tz1[0])}% → {pct(tz1[1])}%, small cities {pct(fz1)}% → {pct(fz2)}%. "
  f"The predictive-equality gap moved from {f(FS(FS1, 'LR full', R1, CT, 'pe_diff'), 3)} to {FSCI(FS2B, 'LR full', R1, CT, 'pe_diff')}. "
  f"Re-training moved it to {FSCI(FS3A, FINAL5, R1, CT, 'pe_diff')}, a paired change of "
  f"{ci(FDL(R1, CT, 'pe_diff'), FDL(R1, CT, 'pe_diff', 'ci_low'), FDL(R1, CT, 'pe_diff', 'ci_high'))}. "
  f"The tier DIR still fails the 80% rule, but it follows the base rates: Tier 3 had {pct(FGR(FS2B, 'LR full', R1, CT, T3, 'base_rate'))}% spike days in Sep–Dec 2024 against {pct(FGR(FS2B, 'LR full', R1, CT, T1, 'base_rate'))}% in metros. "
  f"Between countries the equalized-odds gap stayed at {f(FS(FS2B, 'LR full', R1, 'country', 'eo_diff'), 3)} zero-shot and {f(FS(FS3A, FINAL5, R1, 'country', 'eo_diff'), 3)} re-trained.")
dir_pt = FDL(RT, CT, "dir_vs_priv_max")
p(f"**The per-tier thresholds lose their small-city adjustment.** The initial ones ranged from {f(min(THR4.values()), 3)} to {f(max(THR4.values()), 3)}, with the highest for Tier 3. "
  f"Re-chosen on the combined data, they nearly converge ({f(min(THR5.values()), 3)} to {f(max(THR5.values()), 3)}). "
  f"With per-tier thresholds, the re-trained alert widens the tier ΔDP by {ci(FDL(RT, CT, 'dp_diff'), FDL(RT, CT, 'dp_diff', 'ci_low'), FDL(RT, CT, 'dp_diff', 'ci_high'))} over the initial alert, "
  f"and the DIR by {ci(dir_pt, FDL(RT, CT, 'dir_vs_priv_max', 'ci_low'), FDL(RT, CT, 'dir_vs_priv_max', 'ci_high'))}. The other per-tier changes are within their uncertainty. "
  f"**H6 is partly supported.** The ranking skill held, and the one-threshold fairness gaps did not change beyond their uncertainty. "
  f"But the learned relation changed, and calibration slipped.")
p(f"**Exposure.** Weighting by census population, the {N_TEST_SPIKES} spike days of Sep–Dec 2024 add up to {f(EX(FS2B, 'all cities', 'person_days_exposed_m'), 0)} million person-days. "
  f"The zero-shot alert missed {pct(EX(FS2B, 'all cities', 'share_exposure_missed'))}% of them. "
  f"The three Pakistani metros hold {pct(mp_t1, 0)}% of the missed person-days, since one missed day there affects millions.")
figure("9_fairness_tiers", "(a) Recall and (b) false-alarm rate by city tier, with 95% week-block bootstrap CIs. Each test covers September–December. All settings use one threshold unless marked per-tier.",
       "Recall and false-alarm rate with confidence intervals for three city-size tiers in four settings. The intervals overlap between settings within every tier.")

# =====================================================================
# VII. Policy
# =====================================================================
h1("Policy Recommendations")
h2("FATEN governance")
p(f"{next_table()} reviews the alert against the FATEN principles: fairness, autonomy, trust, equity and non-maleficence.")
table("The alert against the FATEN principles after the 2024 test",
      ["", "Evidence", "Safeguard"],
      [["Fairness", f"Similar error rates by country. Tier ΔFPR {f(FS(FS2B, 'LR full', R1, CT, 'pe_diff'), 3)} zero-shot. Re-chosen per-tier thresholds widen the alert-rate gap.",
        "Re-audit each season. Check new tier thresholds on held-out weeks."],
       ["Autonomy", "The model advises. Officials set the cost ratio and the threshold.", "An official decides on closures and logs overrides."],
       ["Trust", f"Two readable inputs. Ranking skill held in 2024 (PR-AUC {f(lr_zs_pr, 3)}), but calibration slipped.", "Publish alerts, errors and monthly drift scores."],
       ["Equity", "Small cities have more false alarms. Metros have most missed person-days.", "Add support to each alert, and low-cost sensors in Tier 3."],
       ["Non-maleficence", f"{int(TCN(S2B, 'LR full', 'fn'))} spikes missed in Sep–Dec 2024. The frozen model under-predicted the spike rate.",
        "Keep existing advisories, and re-calibrate each season."]],
      [900, 2250, 1750], align="left")
h2("Living-lab pilot and failure modes")
p(f"A living lab tests an innovation with its users in a real setting {cite('leminen12')}. "
  "We propose a one-season pilot with the Environment Protection Department of Punjab in two cities per tier. "
  f"{next_fig()} shows the proposed loop. Each evening, the model would issue an advisory. Officials would record their own decision, and the team would log the outcome.")
p("The 2024 test revealed four failure modes, each with a safeguard:")
bullets(["**Prior shift:** a worse winter raises the spike rate and the cost. Re-calibrate the intercept on the latest weeks and track observed against predicted rates monthly.",
         "**Concept drift:** the stagnation and fire effects changed. Run the PSI, domain and interaction tests before each season, with fixed alarm levels.",
         "**Satellite gaps:** VIIRS missed 3–5 November 2024. Flag fire inputs as missing, never as zero, and fall back to the no-fire model.",
         "**Threshold transfer:** tier thresholds re-chosen on new data lost the small-city adjustment and raised the tier DIR. Validate any new threshold on held-out weeks before use."])
figure("10_living_lab", "Proposed living-lab loop. It has not been tested yet.",
       "Seven-step loop: drift check, re-calibration and hold-out test before each season, then a city advisory, an official's decision and a log of the outcome each evening, and a monthly board review.")
p("Each month, a board with officials from all three tiers, a public-health expert and a community representative would review fairness, drift and every missed spike. "
  "This guards against digital marginalisation of small cities.")
h2("Recommendations for stakeholders")
bullets(["**Environment agencies:** issue a next-day advisory for each city from today's index margin and temperature. This alert cost less than persistence in 2024. Keep closures an official's decision.",
         "**Alert operators:** re-calibrate and re-audit before every winter. Re-training did not raise skill, but it keeps the thresholds current.",
         "**Hospitals and schools:** use the one-day notice to plan staff and protect children, and expect some false alarms.",
         "**Agriculture departments:** treat fire control as source reduction. Fire counts added no skill to the final model.",
         f"**Regulators in both countries:** share one alert method. Error rates are similar in both countries, and India's GRAP already acts on daily levels {cite('tribune24')}."])
h2("Limitations")
p("CAMS forecast-based estimates on a coarse grid stand in for monitors, and Islamabad and Rawalpindi share one series. The models use observed, not forecast, weather. "
  "The tiers rest on population only, with a 2011 census for India. Each test season has about 18 weeks, so the CIs are wide. "
  "Exposure uses census population per city, not a 1 km population grid. "
  "The alert does not replace transport models that attribute smog to its sources.")
h2("Conclusion")
p(f"A transparent two-input alert forecast next-day smog spikes in 11 cross-border cities and kept its ranking skill on an unseen 2024 season (PR-AUC {f(lr_zs_pr, 3)}). "
  "The 2024 wave brought more spikes and changed how stagnation and fires relate to them. The alert under-predicted risk, and its errors cost more. "
  "Re-training did not improve its ranking, and the ensembles still did not beat logistic regression. "
  "Under one threshold, the fairness gaps between countries and city tiers did not change beyond their uncertainty. "
  "The alert is useful only if it is re-calibrated each season, audited by tier and kept under human review.")

# =====================================================================
# VIII. Target publication strategy (facts from the official pages, read on 30 Nov 2026)
# =====================================================================
MAIN_WORDS = sum(len(b.get("text", "").replace("**", "").split()) + sum(len(i.replace("**", "").split()) for i in b.get("items", []))
                 for b in blocks if b["t"] in ("p", "bullets"))
main_h = int(round(MAIN_WORDS, -2))
assert main_h < 4000, f"the COMPASS length sentence assumes fewer than 4,000 words, got {MAIN_WORDS}"
h1("Target Publication Strategy")
p(f"We compared ACM COMPASS and *Environmental Data Science* (EDS) on their official pages on 30 November 2026 ({next_table()}). Supplement Table S10 links each fact to its page.", noindent=True)
table("The two target venues", ["", "COMPASS (conference)", "EDS (open-access journal)"],
      [["Length", "Typically 7,000–8,000 words", "Abstract up to 250 words. No limit given for application papers"],
       ["Review", "Double-blind", "Single-anonymised, with published reports"],
       ["Submission", "2026: 21 March (extended). 2027: not announced", "Open all year"],
       ["Event", "2026: 27–31 July, online. 2027: not announced", "None"],
       ["Fee", "2026: US$250–350, unless ACM Open covers it", "£2,610 or US$3,655. Waivers on request"]],
      [860, 1980, 2060], align="left", note="The COMPASS entries describe the 2026 call. Any 2027 rules may differ.")
h2("ACM COMPASS")
p(f"**Fit.** COMPASS covers computing and sustainable societies. Its 2026 call {cite('compass26')} includes themes on AI and data science, on environment and climate change, and on development and policy. "
  "Our cross-border alert, fairness audit and governance plan address all three.")
p("**Audience.** The call invites researchers and practitioners, and it especially welcomes activists and worker advocates. In our view, the leakage and drift tests suit computer scientists. "
  "The cost, fairness and failure analysis suits practitioners and policy makers.")
p("**Format and standards.** The 2026 call asked for anonymous papers in the single-column ACM format. Papers under 4,000 or over 12,000 words risked desk rejection. "
  "Review covered relevance, quality of exposition and potential for impact. Authors had to disclose generative-AI use. "
  f"Sections I–VII have only about {main_h:,} words of main text, without the tables and captions. "
  f"A COMPASS version needs about {7000 - main_h:,} more words to reach the typical range.")
p("**Dates.** In 2026, decisions came on 1 May, and final versions were due on 1 June. We assume a similar cycle in 2027 and will check the site from January.")
h2("Environmental Data Science")
p(f"**Fit.** EDS covers data-driven methods for environmental problems, and its scope names air quality {cite('eds_call')}. "
  "Our study fits its application papers, which use data science on a real environmental problem.")
p("**Audience.** The call places the journal where data science, AI and the environment meet. In our view, its readers are mainly environmental and data scientists. "
  "The frozen labels, drift tests and calibration analysis speak to both groups.")
p("**Format and standards.** Authors add a 120-word impact statement and declare competing interests and AI use. They also add a data availability statement, which cannot say \"available on request\". "
  "Code on GitHub should also be archived on Zenodo. "
  "Authors can ask for a fee waiver, but the pages we read do not say whether Pakistan is eligible.")
p("**Dates.** EDS welcomes submissions throughout the year. Its partner conference, Climate Informatics, met on 27–30 April 2026. We found no 2027 dates.")
h2("Submission plan")
p("We would submit to COMPASS first if its 2027 call fits, and otherwise to EDS. We would not submit to both at once. Before either submission, we will:", noindent=True)
bullets(["archive the code and the processed tables with a DOI, where the data licences allow it,",
         "write an AI-use statement in the authors' own words,",
         "for COMPASS, make the paper anonymous and single-column, and expand the methods and related work,",
         "for EDS, use its template and add its statements."])

# =====================================================================
# References
# =====================================================================
h1_plain("References")
blocks.append({"t": "ieee_refs", "items": [REFS[k] for k in order]})
assert set(order) == set(REFS), f"listed but not cited: {set(REFS) - set(order)}"
assert counters["figure"] == 10
body = " ".join([b["text"] for b in blocks if b["t"] == "p"] + [i for b in blocks if b["t"] == "bullets" for i in b["items"]])
for n_ in range(1, 11):
    assert re.search(rf"Fig\. {n_}(?!\d)", body), f"Fig. {n_} is not cited in the text"
for n_ in range(1, counters["table"] + 1):
    assert re.search(rf"Table {ROMAN[n_ - 1]}(?![IVX])", body), f"Table {ROMAN[n_ - 1]} is not cited in the text"

# =====================================================================
# Supplement (its own document, one column)
# =====================================================================
paper, blocks = blocks, []
blocks.append({"t": "title", "text": "Supplement: Detail Tables"})
blocks.append({"t": "authors", "text": "Munir Tariq, Ismail Nooruddin, Bilal Ayub"})
blocks.append({"t": "affil", "text": "Data Science for Social Good, Habib University, Karachi, Pakistan"})
p("This supplement accompanies the paper \"" + paper[0]["text"] + "\". The paper cites Tables S1 to S10 by these numbers. "
  "Settings (1) to (3b) are the evaluation settings of Section VI in the paper. All costs use the 5:1 ratio of a missed spike to a false alarm.", noindent=True)
counters["table"] = 0
ROMAN_SAVED = ROMAN[:]
ROMAN[:] = [f"S{i}" for i in range(1, 16)]
table("Schema reconciliation of the raw files", ["Issue", "Evidence", "Action"],
      act.replace(r" \(decision D11\)", "", regex=True).values.tolist(), [1500, 4400, 4540], font=7, align="left")
rows = [[r.table, r.run, f"{int(r.rows):,}", int(r.columns_compared), int(r.cells_differing), r.columns_differing, int(r.cells_differing_from_lead_in)] for r in rep.itertuples()]
table("Reproduction check of the automated ingestion against the committed 2022–23 tables", ["Table", "Run", "Rows", "Cols", "Cells differing", "Columns differing", "In window"], rows,
      [1200, 2600, 700, 500, 900, 3640, 900], font=6.5,
      note="'In window' counts differing cells from three days before 4 Aug 2022 (the earliest day the master reads). The master's 2023-12-29 to 31 targets differ because they now point into 2024 instead of being empty.")
qrows = [[r.stream, r.check, f(r.initial, 0), f(r.new, 0)] for r in tab("m5_quality_audit").itertuples()]
table("Data-quality audit by wave", ["Stream", "Check", "Initial", "2024"], qrows, [1000, 6640, 1400, 1400], font=7)
rows = []
for ft in drift[drift.comparison == SM].feature:
    a = drift[(drift.feature == ft) & (drift.comparison == WW)].iloc[0]
    b = drift[(drift.feature == ft) & (drift.comparison == SM)].iloc[0]
    rows.append([a.label, a.test, f(a.statistic, 3), pv(a.q_value_bh), f(a.psi, 3), f(b.statistic, 3), pv(b.q_value_bh), f(b.psi, 3),
                 "–" if pd.isna(b.ref_mean) else f"{f(b.ref_mean, 2)} → {f(b.new_mean, 2)}"])
table("All drift tests (whole wave and season-matched)", ["Feature", "Test", "Stat.", "q", "PSI", "Stat. SM", "q SM", "PSI SM", "Mean SM"], rows,
      [2700, 1200, 700, 800, 700, 800, 800, 800, 1940], font=6.5,
      note=f"SM = season-matched (Sep–Dec). Domain-classifier ROC-AUC, all features: whole wave {f(dww, 3)}, season-matched {f(dsm, 3)}.")
rows = []
for s, sl in SETS[:4]:
    for m in TW:
        rows.append([sl, m] + [f(M3(s, m, k), 3) for k in ["accuracy", "precision", "f1"]] + [M3CI(s, m, "pr_auc"), M3CI(s, m, "roc_auc"), M3CI(s, m, "recall"), ci(M3(s, m, "cost_per_1000"), M3(s, m, "cost_per_1000", "ci_low"), M3(s, m, "cost_per_1000", "ci_high"), 1)])
table("Three-way audit with 95% week-block bootstrap CIs", ["", "Model", "Acc.", "Prec.", "F1", "PR-AUC", "ROC-AUC", "Recall", "Cost per 1,000"], rows,
      [480, 1100, 600, 600, 600, 1750, 1750, 1750, 1810], font=6.5, note="Accuracy, precision and F1 are point estimates. (2a) is the initial model on all of 2024, zero-shot.")
rows = [[m, r.best_params_retrained.replace('"', ""), f(r.cv_pr_auc_initial, 3), f(r.cv_pr_auc_retrained, 3), f(r.threshold_initial, 3), f(r.threshold_retrained, 3)]
        for m, r in rts.iterrows()]
table("Re-trained models: selected settings, CV PR-AUC and 5:1 thresholds (initial → re-trained)", ["Model", "Selected setting", "CV PR init.", "CV PR re-tr.", "Thr. init.", "Thr. re-tr."],
      rows, [1300, 5400, 900, 900, 900, 1040], font=6.5)
rows = []
for s, sl, model in [(FS1, "(1)", "LR full"), (FS2A, "(2a)", "LR full"), (FS2B, "(2b)", "LR full"), (FS3A, "(3a)", FINAL5)]:
    for rule in [R1, RT, REO]:
        for g in ["country", CT]:
            rows.append([sl, rule, g] + [FSCI(s, model, rule, g, k) for k in ["dp_diff", "eop_diff", "pe_diff", "eo_diff", "dir_vs_priv_max"]])
section("one", newpage=True)
table("Fairness metrics with 95% week-block bootstrap CIs", ["", "Rule", "Grouping", "ΔDP", "ΔTPR", "ΔFPR", "EO", "DIR (max)"], rows,
      [380, 1500, 1000, 1500, 1500, 1500, 1500, 1560], font=6.5,
      note="ΔDP = gap in alert rates. ΔTPR and ΔFPR = largest gaps in recall and false-alarm rate. EO = the larger of the two. DIR (max) = highest alert-rate ratio to the reference group (Pakistan or Tier 1).")
rows = [[r.setting, r.group, f(r.population_m, 2), int(r.spike_days), f(r.person_days_exposed_m, 1), int(r.missed_spike_days), f(r.missed_person_days_m, 1), int(r.false_alarm_days)]
        for r in expo[expo.grouping != "country"].itertuples()]
table("Population exposure: census population × spike days", ["Setting", "Group", "Pop. (M)", "Spike days", "Exposed (M p-d)", "Missed days", "Missed (M p-d)", "False alarms"],
      rows, [2700, 1900, 800, 800, 1100, 900, 1100, 1140], font=6.5, note="M p-d = million person-days. Single 5:1 threshold unless the setting says otherwise.")
rows = [[r.label_rule, r.model, pct(r.test_spike_rate), f(r.recall, 3), f(r.precision, 3), f(r.pr_auc, 3), f(r.cost_per_1000, 1), f(r.tier_pe_diff, 3)] for r in rel.itertuples()]
table("Sensitivity: frozen vs re-learned spike thresholds, Sep–Dec 2024 test", ["Label rule", "Model", "Spike rate (%)", "Recall", "Precision", "PR-AUC", "Cost", "Tier ΔFPR"],
      rows, [2300, 2300, 900, 800, 900, 800, 800, 1440], font=6.5)
EDS_URL = "https://www.cambridge.org/core/journals/environmental-data-science"
table("Sources of the venue facts in Section VIII (all pages read on 30 November 2026)", ["Venue", "Facts", "Page"],
      [["COMPASS", "2026 themes, length, desk-rejection limits, review criteria, format, anonymity, AI disclosure, dates and fees", "https://compass.acm.org/call-for-papers/"],
       ["COMPASS", "2026 event dates, and no 2027 dates announced", "https://compass.acm.org/"],
       ["EDS", "Open all year, air quality in scope, application papers, impact statement and review model", f"{EDS_URL}/announcements/call-for-papers/environmental-data-science-call-for-submissions"],
       ["EDS", "Open access, and air quality in scope", f"{EDS_URL}/information"],
       ["EDS", "Abstract limit, impact statement, competing interests, data availability statement and AI declaration", f"{EDS_URL}/information/author-instructions/preparing-your-materials"],
       ["EDS", "Data statements cannot say \"available on request\", and GitHub code should be archived on Zenodo", f"{EDS_URL}/information/research-transparency"],
       ["EDS", "Article fee", f"{EDS_URL}/information/author-instructions/fees-and-pricing"],
       ["EDS", "Waiver requests", f"{EDS_URL}/information/journal-policies/open-access-options"],
       ["EDS", "Partner conference and its 2026 dates", f"{EDS_URL}/announcements/call-for-papers/climate-informatics-2026-information-for-authors"]],
      [900, 4300, 5240], font=6.5, align="left",
      note="The audience descriptions marked \"in our view\", the 2027 cycle and the submission plan are our own judgements, not statements from the venues.")
ROMAN[:] = ROMAN_SAVED

assert counters["table"] == 10
supplement, blocks = blocks, paper
OUT.write_text(json.dumps({"blocks": blocks}, ensure_ascii=False, indent=1), encoding="utf-8")
OUT_SUPP.write_text(json.dumps({"blocks": supplement}, ensure_ascii=False, indent=1), encoding="utf-8")
whole = json.dumps([blocks, supplement], ensure_ascii=False).replace("figures", "")
for bad in ["Milestone", "milestone", "Appendix", "Table A", "final project", "the proposal's", "0e+00"]:
    assert bad not in whole, f"course or draft wording left in the text: {bad!r}"
abstract_words = len(" ".join(next(b for b in blocks if b["t"] == "abstract")["items"]).split())
assert abstract_words <= 250, f"the abstract has {abstract_words} words (the EDS limit is 250)"
words = sum(len(b.get("text", "").split()) + sum(len(i.split()) for i in b.get("items", [])) for b in blocks
            if b["t"] in ("p", "bullets", "abstract"))
print(f"wrote {OUT.name}: {len(blocks)} blocks, {counters['figure']} figures, ~{words} words of body text, {len(order)} references")
print(f"abstract {abstract_words} words; Sections I-VII about {MAIN_WORDS} words of main text")
