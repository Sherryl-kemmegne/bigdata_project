#!/usr/bin/env python3
"""Build the gold tables from the silver Parquet files and write them as Parquet.

Usage : python3 src/run_gold.py --silver data/silver --gold data/gold [--show]
        python3 src/run_gold.py --silver s3://<bucket>/accidents/silver --gold s3://<bucket>/accidents/gold
Needs : pip install duckdb
"""
import argparse
import time
from pathlib import Path

from common import banner
from run_silver import connect

TABLES = ["gold_person_accident", "gold_serious_rate_by_factor"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--silver", required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--show", action="store_true", help="also print the 35-row rate table")
    args = ap.parse_args()
    banner("run_gold: build gold tables")
    if not args.gold.startswith("s3://"):
        Path(args.gold).mkdir(parents=True, exist_ok=True)

    con = connect(args.silver, args.gold)
    sql = Path(__file__).with_name("gold.sql").read_text().replace("{silver}", args.silver.rstrip("/"))
    t0 = time.perf_counter()
    con.sql(sql)
    for t in TABLES:
        con.sql(f"COPY {t} TO '{args.gold.rstrip('/')}/{t}.parquet' (FORMAT PARQUET)")
        print(f"{t:30s} {con.sql(f'SELECT count(*) FROM {t}').fetchall()[0][0]:6d} rows")
    print(f"gold built in {time.perf_counter() - t0:.2f} s")
    if args.show:
        con.sql("SELECT * FROM gold_serious_rate_by_factor").show(max_rows=60)


if __name__ == "__main__":
    main()
