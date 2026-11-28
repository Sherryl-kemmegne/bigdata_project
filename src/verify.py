#!/usr/bin/env python3
"""Independent check of the gold results, computed from the RAW CSV files only.

No silver or gold table is used for the recomputation: the raw files are read with the csv
module (no DuckDB), people are matched to their accident hour through Num_Acc, and the
serious-injury rates are recomputed by hand. The gold Parquet is read only to compare.

Usage : python3 src/verify.py --bronze data/raw --gold data/gold   (--gold may be an s3:// prefix)
Needs : pip install duckdb   (only to read the gold Parquet file)
Exit code 0 if every check passes.
"""
import argparse
import csv
import sys
from pathlib import Path

from common import banner
from run_silver import connect


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f, delimiter=";")
        return [r for r in rd if r["Num_Acc"]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--gold", required=True)
    args = ap.parse_args()
    banner("verify: independent check from the raw CSV")
    b = Path(args.bronze)

    caract = read(b / "caract-2024-dep75.csv")
    usagers = read(b / "usagers-2024-dep75.csv")
    hour = {r["Num_Acc"]: int(r["hrmn"].split(":")[0]) for r in caract}

    def rate(select):
        sel = [u for u in usagers if select(u)]
        ser = sum(1 for u in sel if u["grav"].strip() in ("2", "3"))
        return len(sel), ser, round(100.0 * ser / len(sel), 2)

    expected = {
        ("hour_band", "1_night_22h_5h"): rate(lambda u: hour[u["Num_Acc"]] >= 22 or hour[u["Num_Acc"]] <= 5),
        ("catu", "3"): rate(lambda u: u["catu"].strip() == "3"),  # pedestrians
        ("catu", "1"): rate(lambda u: u["catu"].strip() == "1"),  # drivers
    }

    con = connect(args.gold)  # handles s3:// through the Onyxia environment variables
    gold = args.gold.rstrip("/")
    rows = con.sql(f"SELECT factor, level, people, serious_people, serious_rate_pct "
                   f"FROM read_parquet('{gold}/gold_serious_rate_by_factor.parquet')").fetchall()
    got = {(f, l): (p, s, r) for f, l, p, s, r in rows}
    n_gold = con.sql(f"SELECT count(*), count(DISTINCT Num_Acc) FROM read_parquet('{gold}/gold_person_accident.parquet')").fetchall()[0]

    ok = True
    for key, exp in expected.items():
        status = "OK" if got.get(key) == exp else "MISMATCH"
        ok &= status == "OK"
        print(f"{status:9s} {key[0]}={key[1]}: raw (people, serious, rate%) = {exp} | gold = {got.get(key)}")
    for label, a, e in [("people in gold = rows of usagers file", n_gold[0], len(usagers)),
                        ("accidents in gold = rows of caract file", n_gold[1], len(caract))]:
        status = "OK" if a == e else "MISMATCH"
        ok &= status == "OK"
        print(f"{status:9s} {label}: gold {a} | raw {e}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
