#!/usr/bin/env python3
"""List an S3 prefix with sizes, under the evidence header (namespace and date).

Usage : python3 src/list_s3.py --bucket <bucket> --prefix accidents/bronze/
Only our own prefix is listed: never list the bucket root of the shared platform in a screenshot.
Needs : pip install boto3
"""
import argparse

from common import banner
from upload_bronze import client


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--prefix", required=True)
    args = ap.parse_args()
    banner(f"list_s3: s3://{args.bucket}/{args.prefix}")
    total = n = 0
    paginator = client().get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=args.bucket, Prefix=args.prefix):
        for o in page.get("Contents", []):
            n += 1
            total += o["Size"]
            print(f"{o['LastModified']:%Y-%m-%d %H:%M:%S} {o['Size']:>10d}  {o['Key']}")
    print(f"{n} objects, {total} bytes")


if __name__ == "__main__":
    main()
