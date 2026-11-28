#!/usr/bin/env python3
"""Upload the raw subset files to the bronze prefix of our Onyxia S3 bucket, then verify.

The credentials are NOT in this repo. Inside an Onyxia service they are already exposed as
environment variables: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN (if any),
AWS_S3_ENDPOINT, AWS_DEFAULT_REGION.

Usage : python3 src/upload_bronze.py --input data/raw --bucket <bucket>            # upload + verify
        python3 src/upload_bronze.py --input data/raw --bucket <bucket> --dry-run  # show only
Needs : pip install boto3
"""
import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from common import banner

PREFIX = "accidents/bronze/year=2024/dep=75/"


def client():
    import boto3

    endpoint = os.environ.get("AWS_S3_ENDPOINT", "")
    if endpoint and not endpoint.startswith("http"):
        endpoint = "https://" + endpoint
    return boto3.client("s3", endpoint_url=endpoint or None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="folder with the 4 subset CSV files")
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--prefix", default=PREFIX)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    banner("upload_bronze: upload raw files to S3")

    files = sorted(Path(args.input).glob("*-2024-dep75.csv"))
    if len(files) != 4:
        sys.exit(f"expected 4 files in {args.input}, found {len(files)}")
    total = sum(f.stat().st_size for f in files)
    print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC | {len(files)} files, {total} bytes")

    if args.dry_run:
        for f in files:
            print(f"would upload {f.name} ({f.stat().st_size} bytes) -> s3://{args.bucket}/{args.prefix}{f.name}")
        return

    s3 = client()
    for f in files:
        s3.upload_file(str(f), args.bucket, args.prefix + f.name)
        print(f"uploaded {f.name}")

    # verification: list the prefix and compare each size with the local file
    listed = {o["Key"]: o["Size"] for o in s3.list_objects_v2(Bucket=args.bucket, Prefix=args.prefix).get("Contents", [])}
    ok = True
    for f in files:
        remote = listed.get(args.prefix + f.name)
        status = "OK" if remote == f.stat().st_size else "MISMATCH"
        ok &= status == "OK"
        print(f"{status:9s} s3://{args.bucket}/{args.prefix}{f.name}  remote={remote} local={f.stat().st_size}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
