#!/usr/bin/env python3
"""The same silver step as silver.sql, written for PySpark (the alternative we measure).

Same cleaning rules: -1 / empty / N/A / U+00A0 become NULL, decimal comma fixed, ids reduced to
digits, one road ranked per accident (named road first, then source order). Differences with the
DuckDB version, kept on purpose and listed in the report: the time of day is kept as the text
"HH:MM" (Spark has no stable TIME type here) and the hour is derived from it.

Usage : python3 src/spark_silver.py --bronze s3://<bucket>/accidents/bronze/year=2024/dep=75 \
                                    --silver s3://<bucket>/accidents/silver_spark
Needs : pyspark (already in the Onyxia vscode-pyspark service), S3 credentials in the environment.
"""
import argparse
import os
import time

from common import banner

TABLES = ["silver_caract", "silver_lieux", "silver_usagers", "silver_vehicules"]


def nr(c):
    return f"nullif(nullif(nullif(trim(replace({c}, chr(160), '')), ''), '-1'), 'N/A')"


def toint(c):
    return f"try_cast({nr(c)} AS INT)"


def digits(c):
    return f"regexp_replace({c}, '[^0-9]', '')"


SQL = {
    "silver_caract": f"""
SELECT Num_Acc,
  make_date({toint('an')}, {toint('mois')}, {toint('jour')}) AS accident_date,
  hrmn AS accident_time, try_cast(split(hrmn, ':')[0] AS INT) AS accident_hour,
  {toint('lum')} AS lum, {nr('dep')} AS dep, {nr('com')} AS com, {toint('agg')} AS agg,
  {toint('`int`')} AS intersection, {toint('atm')} AS atm, {toint('col')} AS collision, {nr('adr')} AS adr,
  try_cast(replace({nr('lat')}, ',', '.') AS DOUBLE) AS lat,
  try_cast(replace({nr('`long`')}, ',', '.') AS DOUBLE) AS lon
FROM raw_caract""",
    "silver_lieux": f"""
SELECT Num_Acc,
  row_number() OVER (PARTITION BY Num_Acc ORDER BY ({nr('voie')} IS NULL), src_order) AS road_rank,
  {toint('catr')} AS catr, {nr('voie')} AS voie, {toint('circ')} AS circ, {toint('nbv')} AS nbv,
  {toint('prof')} AS prof, {toint('plan')} AS plan, {toint('surf')} AS surf, {toint('infra')} AS infra,
  {toint('situ')} AS situ, {toint('vma')} AS vma
FROM (SELECT monotonically_increasing_id() AS src_order, * FROM raw_lieux)""",
    "silver_usagers": f"""
SELECT Num_Acc, {digits('id_usager')} AS id_usager, {digits('id_vehicule')} AS id_vehicule,
  {nr('num_veh')} AS num_veh, {toint('place')} AS place, {toint('catu')} AS catu, {toint('grav')} AS grav,
  {toint('sexe')} AS sexe, {toint('an_nais')} AS birth_year, {toint('trajet')} AS trajet,
  {toint('secu1')} AS secu1, {toint('secu2')} AS secu2, {toint('secu3')} AS secu3
FROM raw_usagers""",
    "silver_vehicules": f"""
SELECT Num_Acc, {digits('id_vehicule')} AS id_vehicule, {nr('num_veh')} AS num_veh,
  {toint('senc')} AS senc, {toint('catv')} AS catv, {toint('obs')} AS obs, {toint('obsm')} AS obsm,
  {toint('choc')} AS choc, {toint('manv')} AS manv, {toint('motor')} AS motor
FROM raw_vehicules""",
}


def s3a(path):
    return path.replace("s3://", "s3a://", 1)


def session():
    from pyspark.sql import SparkSession

    endpoint = os.environ.get("AWS_S3_ENDPOINT", "")
    if endpoint and not endpoint.startswith("http"):
        endpoint = "https://" + endpoint
    b = (SparkSession.builder.master("local[*]").appName("silver_spark")
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.showConsoleProgress", "false")
         .config("spark.hadoop.fs.s3a.endpoint", endpoint)
         .config("spark.hadoop.fs.s3a.path.style.access", "true"))
    if os.environ.get("AWS_ACCESS_KEY_ID"):  # S3 credentials are only needed for s3:// paths
        b = (b.config("spark.hadoop.fs.s3a.access.key", os.environ["AWS_ACCESS_KEY_ID"])
             .config("spark.hadoop.fs.s3a.secret.key", os.environ["AWS_SECRET_ACCESS_KEY"]))
    if os.environ.get("AWS_SESSION_TOKEN"):
        b = (b.config("spark.hadoop.fs.s3a.session.token", os.environ["AWS_SESSION_TOKEN"])
             .config("spark.hadoop.fs.s3a.aws.credentials.provider",
                     "org.apache.hadoop.fs.s3a.TemporaryAWSCredentialsProvider"))
    spark = b.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def build(spark, bronze, silver):
    """Read the 4 bronze CSV, apply the silver rules, write Parquet. Returns (seconds, {table: rows})."""
    t0 = time.perf_counter()
    for name in ["caract", "lieux", "usagers", "vehicules"]:
        (spark.read.option("sep", ";").option("quote", '"').option("header", True)
         .csv(s3a(f"{bronze.rstrip('/')}/{name}-2024-dep75.csv")).createOrReplaceTempView(f"raw_{name}"))
    counts = {}
    for t, q in SQL.items():
        df = spark.sql(q)
        df.write.mode("overwrite").parquet(s3a(f"{silver.rstrip('/')}/{t}.parquet"))
        counts[t] = df.count()
    return time.perf_counter() - t0, counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--silver", required=True)
    args = ap.parse_args()
    banner("spark_silver: silver tables with PySpark")
    t0 = time.perf_counter()
    spark = session()
    print(f"spark session started in {time.perf_counter() - t0:.2f} s (version {spark.version})")
    seconds, counts = build(spark, args.bronze, args.silver)
    for t, n in counts.items():
        print(f"{t:18s} {n:7d} rows")
    print(f"silver built in {seconds:.2f} s")
    spark.stop()


if __name__ == "__main__":
    main()
