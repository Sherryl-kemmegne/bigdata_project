#!/usr/bin/env python3
"""Answer the question: which factors go with serious injuries (killed or hospitalised)?

Input : the gold person table (one row per person involved) written by run_gold.py.
Output: (1) overall rate, (2) one table per factor with Wilson 95% intervals and a chi-square test,
        (3) a logistic regression with odds ratios, standard errors clustered by accident
        (people of the same accident are not independent).
Levels with fewer than MIN_N people are flagged: their rates are not interpreted.

Usage : python3 src/analysis.py --gold data/gold [--part tables|models]        (or --gold s3://<bucket>/accidents/gold)
Needs : pip install duckdb pandas scipy statsmodels
"""
import argparse
import math

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import chi2_contingency

from common import banner
from run_silver import connect

MIN_N = 30

# Vehicle groups from the BAAC `catv` code (official nomenclature of the annual files; to be
# re-checked against the description file before the final report). No vehicle = pedestrian.
VEH_GROUP = """CASE
  WHEN catu = 3 THEN 'pedestrian'
  WHEN catv IN (1, 50, 60, 80) THEN 'bicycle_or_scooter_edp'
  WHEN catv IN (2, 30, 31, 32, 33, 34, 35, 36, 41, 42, 43) THEN 'motorised_2_3_wheeler'
  WHEN catv IN (3, 7, 10) THEN 'car_or_van'
  WHEN catv IN (13, 14, 15, 16, 17, 37, 38, 39, 40) THEN 'heavy_or_public_transport'
  ELSE 'other_or_unknown' END"""

QUERY = f"""
SELECT Num_Acc, serious::INT AS serious, hour_band, lum, catu, age_band, vma, {VEH_GROUP} AS veh_group,
  CASE WHEN vma IS NULL THEN 'unknown' WHEN vma <= 20 THEN '1_up_to_20' WHEN vma <= 30 THEN '2_30'
       WHEN vma <= 50 THEN '3_31_to_50' ELSE '4_over_50' END AS vma_group,
  CASE WHEN hour_band = '1_night_22h_5h' THEN 1 ELSE 0 END AS night
FROM read_parquet('{{gold}}/gold_person_accident.parquet')"""


def wilson(k, n, z=1.96):
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def factor_table(df, col):
    g = df.groupby(col, dropna=False)["serious"].agg(["count", "sum"]).reset_index()
    g[col] = g[col].fillna("unknown").astype(str)
    rows = []
    for _, r in g.iterrows():
        lo, hi = wilson(int(r["sum"]), int(r["count"]))
        flag = "n<%d" % MIN_N if r["count"] < MIN_N else ""
        rows.append((r[col], int(r["count"]), int(r["sum"]), 100 * r["sum"] / r["count"], lo, hi, flag))
    big = g[g["count"] >= MIN_N]
    p = math.nan
    if len(big) > 1:
        table = np.array([big["sum"], big["count"] - big["sum"]])
        p = chi2_contingency(table)[1]
    return rows, p


def label(name):
    return (name.replace("C(veh_group, Treatment('car_or_van'))[T.", "vehicle: ")
            .replace("C(age_band, Treatment('4_35_49'))[T.", "age: ")
            .replace("C(vma_group, Treatment('2_30'))[T.", "speed limit: ").replace("]", ""))


def fit_models(df):
    """Two logistic regressions with standard errors clustered by accident. Returns [(title, data, fit)].
    Model A: vehicle group, night, speed limit, everyone. Model B: the same plus age, people with a known age.
    The 28 people in 'other_or_unknown' vehicles are left out (0 serious, not estimable). Age is missing for
    380 people, all unharmed (mostly the other driver), so age is only in model B."""
    base = df[(df["veh_group"] != "other_or_unknown") & (df["vma_group"] != "unknown")].copy()
    base["acc"] = base["Num_Acc"].astype("category").cat.codes
    veh = "C(veh_group, Treatment('car_or_van'))"
    vma = "C(vma_group, Treatment('2_30'))"
    models = [("A: everyone", base, f"serious ~ {veh} + night + {vma}"),
              ("B: age known", base[base["age_band"] != "unknown"],
               f"serious ~ {veh} + night + {vma} + C(age_band, Treatment('4_35_49'))")]
    out = []
    for title, data, formula in models:
        fit = smf.logit(formula, data=data).fit(disp=False, cov_type="cluster", cov_kwds={"groups": data["acc"]})
        out.append((title, data, fit))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--part", choices=["all", "tables", "models"], default="all",
                    help="print only the factor tables or only the regressions (one screenshot each)")
    args = ap.parse_args()
    banner(f"analysis ({args.part}): factors of serious injuries")
    gold = args.gold.rstrip("/")
    df = connect(gold).sql(QUERY.replace("{gold}", gold)).df()

    n, k = len(df), int(df["serious"].sum())
    lo, hi = wilson(k, n)
    print(f"people {n} | serious {k} | rate {100 * k / n:.2f}% (95% CI {lo:.2f} to {hi:.2f})\n")

    for col in (["veh_group", "hour_band", "age_band", "vma_group", "lum"] if args.part != "models" else []):
        rows, p = factor_table(df, col)
        print(f"== {col}  (chi-square over levels with n>={MIN_N}: p = {p:.2g})")
        for lvl, cnt, ser, rate, lo, hi, flag in rows:
            print(f"   {lvl:28s} n={cnt:5d} serious={ser:4d} rate={rate:5.2f}%  CI {lo:5.2f} to {hi:5.2f}  {flag}")
        print()

    for title, data, fit in ([] if args.part == "tables" else fit_models(df)):
        ci = fit.conf_int()
        print(f"== logistic regression {title}: {len(data)} people, {int(data['serious'].sum())} serious, "
              f"{data['Num_Acc'].nunique()} accidents, converged={fit.mle_retvals['converged']}")
        for name in fit.params.index[1:]:
            print(f"   {label(name):38s} OR={math.exp(fit.params[name]):6.2f}  CI {math.exp(ci.loc[name, 0]):5.2f} to {math.exp(ci.loc[name, 1]):6.2f}  p={fit.pvalues[name]:.3f}")
        print("   odds ratios, 95% CI, SE clustered by accident; reference: car or van, speed limit 30, daytime"
              + (", age 35 to 49" if "age_band" in fit.model.formula else ""))
        print()


if __name__ == "__main__":
    main()
