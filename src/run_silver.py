#!/usr/bin/env python3
"""Build the silver tables with DuckDB and write them as Parquet.

Usage : python3 src/run_silver.py --bronze data/raw --silver data/silver
        python3 src/run_silver.py --bronze s3://<bucket>/accidents/bronze/year=2024/dep=75 \
                                  --silver s3://<bucket>/accidents/silver
On S3 the credentials come from the Onyxia environment variables (AWS_*).
Needs : pip install duckdb
"""
import argparse
import os
import time
from pathlib import Path

import duckdb

from common import banner

TABLES = ["silver_caract", "silver_lieux", "silver_usagers", "silver_vehicules"]


def connect(*paths):
    con = duckdb.connect()
    if any(p.startswith("s3://") for p in paths):
        endpoint = os.environ.get("AWS_S3_ENDPOINT", "").replace("https://", "").replace("http://", "")
        con.sql("INSTALL httpfs; LOAD httpfs;")
        con.sql(f"""CREATE SECRET (TYPE S3, KEY_ID '{os.environ["AWS_ACCESS_KEY_ID"]}',
            SECRET '{os.environ["AWS_SECRET_ACCESS_KEY"]}', SESSION_TOKEN '{os.environ.get("AWS_SESSION_TOKEN", "")}',
            ENDPOINT '{endpoint}', URL_STYLE 'path', REGION '{os.environ.get("AWS_DEFAULT_REGION", "us-east-1")}')""")
    return con


def build(con, bronze, silver):
    """Run silver.sql and write the 4 tables as Parquet. Returns (seconds, {table: rows})."""
    sql = (Path(__file__).with_name("silver.sql")).read_text().replace("{bronze}", bronze.rstrip("/"))
    t0 = time.perf_counter()
    con.sql(sql)
    counts = {}
    for t in TABLES:
        con.sql(f"COPY {t} TO '{silver.rstrip('/')}/{t}.parquet' (FORMAT PARQUET)")
        counts[t] = con.sql(f"SELECT count(*) FROM {t}").fetchall()[0][0]
    return time.perf_counter() - t0, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--silver", required=True)
    args = ap.parse_args()
    banner("run_silver: build silver tables")
    if not args.silver.startswith("s3://"):
        Path(args.silver).mkdir(parents=True, exist_ok=True)

    con = connect(args.bronze, args.silver)
    seconds, counts = build(con, args.bronze, args.silver)
    for t, n in counts.items():
        print(f"{t:18s} {n:7d} rows")
    print(f"silver built in {seconds:.2f} s")


if __name__ == "__main__":
    main()
