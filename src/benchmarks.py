#!/usr/bin/env python3
"""Time the same silver step with DuckDB and with PySpark, then check both give the same result.

Every run reads the 4 bronze CSV files and writes the 4 silver Parquet tables (S3 to S3 on Onyxia).
Reported per engine: start-up time (DuckDB connection + httpfs, or Spark session), each run, the
median. A parity check compares row counts and a few column aggregates of the two outputs.

Usage : python3 src/benchmark.py --bronze s3://<bucket>/accidents/bronze/year=2024/dep=75 \
                                 --out s3://<bucket>/accidents/bench --runs 3
Needs : duckdb, pyspark.  Use --engines duckdb to skip Spark (local test).
"""
import argparse
import statistics
from pathlib import Path
import time

from common import banner
from run_silver import TABLES, build as build_duckdb, connect


def parity(out, runs):
    """Compare the first DuckDB output with the first Spark output (counts and aggregates).
    Spark writes each table as a folder of part files, hence the /*.parquet pattern."""
    con = connect(out)
    checks = {
        "silver_caract": "count(*), round(sum(lat), 6), round(sum(lon), 6), count(accident_hour), sum(accident_hour)",
        "silver_lieux": "count(*), count(nbv), sum(vma), sum(road_rank), count(voie)",
        "silver_usagers": "count(*), count(birth_year), sum(grav), count(DISTINCT id_usager)",
        "silver_vehicules": "count(*), count(catv), sum(catv), count(DISTINCT id_vehicule)",
    }
    ok = True
    for t, agg in checks.items():
        d = con.sql(f"SELECT {agg} FROM read_parquet('{out}/duckdb_run1/{t}.parquet')").fetchall()[0]
        s = con.sql(f"SELECT {agg} FROM read_parquet('{out}/spark_run1/{t}.parquet/*.parquet')").fetchall()[0]
        same = tuple(map(float, d)) == tuple(map(float, s))
        ok &= same
        print(f"{'SAME' if same else 'DIFF':5s} {t:18s} duckdb={d} spark={s}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--engines", default="duckdb,spark")
    args = ap.parse_args()
    banner("benchmark: DuckDB vs PySpark, same silver step")
    out = args.out.rstrip("/")
    engines = args.engines.split(",")
    if not out.startswith("s3://"):
        for e in engines:
            for i in range(1, args.runs + 1):
                Path(f"{out}/{e}_run{i}").mkdir(parents=True, exist_ok=True)
    result = {}

    if "duckdb" in engines:
        t0 = time.perf_counter()
        con = connect(args.bronze, out)
        start = time.perf_counter() - t0
        times = [build_duckdb(con, args.bronze, f"{out}/duckdb_run{i}")[0] for i in range(1, args.runs + 1)]
        result["duckdb"] = (start, times)

    if "spark" in engines:
        import spark_silver

        t0 = time.perf_counter()
        spark = spark_silver.session()
        start = time.perf_counter() - t0
        times = [spark_silver.build(spark, args.bronze, f"{out}/spark_run{i}")[0] for i in range(1, args.runs + 1)]
        spark.stop()
        result["spark"] = (start, times)

    print(f"{'engine':8s} {'start-up s':>10s}  runs (s)  median (s)")
    for e, (start, times) in result.items():
        print(f"{e:8s} {start:10.2f}  {' '.join(f'{t:6.2f}' for t in times)}  {statistics.median(times):8.2f}")
    if len(result) == 2:
        ok = parity(out, args.runs)
        print("parity:", "OK" if ok else "DIFFERENCES")


if __name__ == "__main__":
    main()
