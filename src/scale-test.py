#!/usr/bin/env python3
"""How do the two engines behave when the dataset is 10 and 100 times larger?

The subset is replicated k times in TEMPORARY local files (accident ids made unique with a prefix),
then the same silver step runs with DuckDB and with PySpark on local disk. The replicated files are
a scaling experiment only: they are never uploaded to the bucket nor committed, the project dataset
stays the 2.73 Mo subset. Written to --work and deleted at the end unless --keep is given.

Usage : python3 src/scale_test.py --src data/raw --work /tmp/scale --factors 1,10,100 --runs 2
Needs : duckdb, pyspark
"""
import argparse
import shutil
import statistics
import time
from pathlib import Path

from common import banner
from run_silver import build as build_duckdb, connect

FILES = ["caract", "lieux", "usagers", "vehicules"]


def replicate(src: Path, dst: Path, factor: int):
    dst.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        lines = (src / f"{name}-2024-dep75.csv").read_text(encoding="utf-8").splitlines()
        header, rows = lines[0], [r for r in lines[1:] if r]
        with open(dst / f"{name}-2024-dep75.csv", "w", encoding="utf-8", newline="") as f:
            f.write(header + "\n")
            for k in range(factor):
                p = f'"{k}' if k else '"'
                f.writelines(p + r[1:] + "\n" for r in rows)  # first field is the quoted Num_Acc


def size_mb(path: Path):
    return sum(f.stat().st_size for f in path.glob("*.csv")) / 1e6


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", default="/tmp/scale")
    ap.add_argument("--factors", default="1,10,100")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    banner("scale_test: DuckDB vs PySpark at 1x, 10x, 100x (local temporary files)")
    import spark_silver

    work = Path(args.work)
    spark = spark_silver.session()
    rows = []
    for factor in [int(x) for x in args.factors.split(",")]:
        bronze = work / f"x{factor}" / "bronze"
        replicate(Path(args.src), bronze, factor)
        mb = size_mb(bronze)
        con = connect()
        d = []
        for i in range(args.runs):
            out = work / f"x{factor}" / f"duckdb_{i}"
            out.mkdir(parents=True, exist_ok=True)
            d.append(build_duckdb(con, str(bronze), str(out))[0])
        s = [spark_silver.build(spark, str(bronze), str(work / f"x{factor}" / f"spark_{i}"))[0] for i in range(args.runs)]
        rows.append((factor, mb, statistics.median(d), statistics.median(s)))
        print(f"x{factor:<4d} {mb:8.1f} Mo  duckdb {statistics.median(d):7.2f} s  spark {statistics.median(s):7.2f} s", flush=True)
        if not args.keep:
            shutil.rmtree(work / f"x{factor}", ignore_errors=True)
    spark.stop()
    print(f"\n{'factor':>6s} {'raw Mo':>8s} {'duckdb s':>9s} {'spark s':>8s} {'spark/duckdb':>13s}   (median of {args.runs} runs, first Spark run includes warm-up)")
    for f, mb, d, s in rows:
        print(f"x{f:<5d} {mb:8.1f} {d:9.2f} {s:8.2f} {s / d:12.1f}x")


if __name__ == "__main__":
    main()
