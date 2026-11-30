#!/usr/bin/env python3
"""Two figures for the report, computed from the gold table (same numbers as analysis.py).

Left : serious-injury rate with Wilson 95% interval for each vehicle group (people with fewer than
       30 in the group are left out, as in analysis.py).
Right: odds ratios of model A (log scale, 95% interval, standard errors clustered by accident).

Usage : python3 src/make_figures.py --gold data/gold --out figures [--lang fr]      (or --gold s3://...)
Needs : duckdb pandas scipy statsmodels matplotlib
"""
import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analysis import MIN_N, QUERY, factor_table, fit_models, label
from common import banner
from run_silver import connect

FR = {"title_a": "Taux de blessures graves par groupe de véhicule", "xlab_a": "personnes gravement blessées (%), IC à 95 %",
      "title_b": "Modèle A : odds ratios (réf. voiture)",
      "xlab_b": "odds ratio (échelle log), rouge : intervalle sans 1",
      "names": {"pedestrian": "piéton", "motorised_2_3_wheeler": "2-3 roues motorisés", "bicycle_or_scooter_edp": "vélo, trottinette",
                "heavy_or_public_transport": "poids lourd, transp. en commun", "car_or_van": "voiture, VUL"},
      "nice": {"vehicle: pedestrian": "piéton", "vehicle: motorised_2_3_wheeler": "2-3 roues motorisés",
               "vehicle: bicycle_or_scooter_edp": "vélo, trottinette", "vehicle: heavy_or_public_transport": "poids lourd, transp. en commun",
               "speed limit: 4_over_50": "limite au-dessus de 50", "speed limit: 3_31_to_50": "limite de 31 à 50",
               "speed limit: 1_up_to_20": "limite jusqu'à 20", "night": "nuit (22 h à 5 h)"}, "dec": ","}
EN = {"title_a": "Serious-injury rate by vehicle group", "xlab_a": "people seriously injured (%), 95% interval",
      "title_b": "Model A odds ratios (ref.: car or van, limit 30, day)", "xlab_b": "odds ratio (log scale); red = interval excludes 1",
      "names": None, "nice": None, "dec": "."}

NAMES = {"pedestrian": "pedestrian", "motorised_2_3_wheeler": "motorised 2-3 wheelers",
         "bicycle_or_scooter_edp": "bicycle, e-scooter", "heavy_or_public_transport": "heavy, public transport",
         "car_or_van": "car, van"}


NICE = {"vehicle: pedestrian": "pedestrian", "vehicle: motorised_2_3_wheeler": "motorised 2-3 wheelers",
        "vehicle: bicycle_or_scooter_edp": "bicycle, e-scooter", "vehicle: heavy_or_public_transport": "heavy, public transport",
        "speed limit: 4_over_50": "limit above 50", "speed limit: 3_31_to_50": "limit 31 to 50",
        "speed limit: 1_up_to_20": "limit up to 20", "night": "night (22h to 5h)"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--out", default="figures")
    ap.add_argument("--lang", choices=["en", "fr"], default="en", help="language of the figure labels")
    args = ap.parse_args()
    banner("make_figures: rates and odds ratios")
    L = FR if args.lang == "fr" else EN
    names_map = L["names"] or NAMES
    nice_map = L["nice"] or NICE
    gold = args.gold.rstrip("/")
    df = connect(gold).sql(QUERY.replace("{gold}", gold)).df()
    Path(args.out).mkdir(parents=True, exist_ok=True)

    rows, _ = factor_table(df, "veh_group")
    rows = sorted((r for r in rows if r[1] >= MIN_N), key=lambda r: r[3])
    fit = fit_models(df)[0][2]
    ci = fit.conf_int()
    names = [n for n in fit.params.index[1:]]
    names.sort(key=lambda n: fit.params[n])

    fig, (a, b) = plt.subplots(1, 2, figsize=(8.4 if args.lang == "en" else 10.4, 3.3), gridspec_kw={"width_ratios": [1, 1.25]})
    y = range(len(rows))
    a.barh(list(y), [r[3] for r in rows], color="#4c78a8")
    a.errorbar([r[3] for r in rows], list(y), xerr=[[r[3] - r[4] for r in rows], [r[5] - r[3] for r in rows]],
               fmt="none", ecolor="black", capsize=3, lw=1)
    a.set_yticks(list(y), [names_map[r[0]] for r in rows], fontsize=9)
    a.set_xlabel(L["xlab_a"], fontsize=9)
    a.set_title(L["title_a"], fontsize=10)
    for yi, r in zip(y, rows):
        a.text(r[5] + 0.5, yi, f"{r[3]:.1f}% (n={r[1]})".replace(".", L["dec"]), va="center", fontsize=8)
    a.set_xlim(0, 24)

    y2 = range(len(names))
    for yi, n in zip(y2, names):
        b.plot([math.exp(ci.loc[n, 0]), math.exp(ci.loc[n, 1])], [yi, yi], color="black", lw=1)
        b.plot(math.exp(fit.params[n]), yi, "o", color="#e45756" if ci.loc[n, 0] > 0 or ci.loc[n, 1] < 0 else "grey")
    b.axvline(1, color="grey", ls="--", lw=0.8)
    b.set_xscale("log")
    b.set_yticks(list(y2), [nice_map.get(label(n), label(n)) for n in names], fontsize=9)
    b.set_xlabel(L["xlab_b"], fontsize=9)
    b.set_title(L["title_b"], fontsize=10)
    fig.tight_layout()
    out = Path(args.out) / ("serious_injury_factors_fr.png" if args.lang == "fr" else "serious_injury_factors.png")
    fig.savefig(out, dpi=200)
    print(f"written {out}")


if __name__ == "__main__":
    main()
