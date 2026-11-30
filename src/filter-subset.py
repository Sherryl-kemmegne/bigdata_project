#!/usr/bin/env python3
"""Extract a documented subset of the BAAC road accident files (one year, one departement).

Source : data.gouv.fr, "Bases de donnees annuelles des accidents corporels de la
         circulation routiere" (Licence Ouverte), files caract/lieux/usagers/vehicules.
Rule   : keep every accident whose departement code (column `dep` of the caracteristiques
         file) equals --dep, then keep ALL rows of the 4 files linked to those accidents
         through `Num_Acc`. Rows are copied unchanged: no cleaning happens here, so the
         raw layer on S3 stays raw.

Usage  : python3 src/filter_subset.py --input full_2024 --output data/raw --dep 75
Needs  : Python 3.9+, standard library only.
"""
import argparse
import csv
import hashlib
import sys
from pathlib import Path

from common import banner

FILES = ["caract", "lieux", "usagers", "vehicules"]
YEAR = "2024"


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        header = next(reader)
        rows = [r for r in reader if r]  # the source files end with a blank line
    return header, rows


def write(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="folder with caract-2024.csv, lieux-2024.csv, usagers-2024.csv, vehicules-2024.csv")
    ap.add_argument("--output", required=True, help="folder for the subset files (created if missing)")
    ap.add_argument("--dep", default="75", help="departement code to keep (default 75, Paris)")
    args = ap.parse_args()
    banner("filter_subset: extract the subset")

    src, dst = Path(args.input), Path(args.output)
    dst.mkdir(parents=True, exist_ok=True)

    header, caract = read(src / f"caract-{YEAR}.csv")
    i_dep = header.index("dep")
    ids = {r[0] for r in caract if r[i_dep].strip() == args.dep}
    if not ids:
        sys.exit(f"no accident found for dep={args.dep}")

    total = 0
    for name in FILES:
        header, rows = read(src / f"{name}-{YEAR}.csv")
        kept = [r for r in rows if r[0] in ids]
        out = dst / f"{name}-{YEAR}-dep{args.dep}.csv"
        write(out, header, kept)
        size = out.stat().st_size
        total += size
        sha = hashlib.sha256(out.read_bytes()).hexdigest()[:12]
        print(f"{out.name:32s} rows {len(kept):6d} / {len(rows):6d}  {size:9d} bytes  sha256 {sha}")

    # integrity: every linked row must point to an accident that was kept
    print(f"accidents kept: {len(ids)}")
    print(f"total raw size: {total} bytes = {total / 1e6:.2f} Mo (limit 1 to 5 Mo)")
    if not 1e6 <= total <= 5e6:
        sys.exit("size outside the 1 to 5 Mo window")


if __name__ == "__main__":
    main()
