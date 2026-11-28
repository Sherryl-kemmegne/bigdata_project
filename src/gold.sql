-- Gold layer: the dataset that answers the question "which factors go with serious injuries?".
-- Placeholder {silver} is filled by src/run_gold.py (local folder or s3:// prefix).

CREATE OR REPLACE VIEW s_caract AS SELECT * FROM read_parquet('{silver}/silver_caract.parquet');
CREATE OR REPLACE VIEW s_lieux AS SELECT * FROM read_parquet('{silver}/silver_lieux.parquet');
CREATE OR REPLACE VIEW s_usagers AS SELECT * FROM read_parquet('{silver}/silver_usagers.parquet');
CREATE OR REPLACE VIEW s_vehicules AS SELECT * FROM read_parquet('{silver}/silver_vehicules.parquet');

-- Grain: one row per person involved (same count as the usagers file).
-- Only the main road of each accident (road_rank = 1) is joined, so no person is duplicated.
-- serious = killed (grav 2) or hospitalised (grav 3). Light injury (4) and unhurt (1) are not serious.
CREATE OR REPLACE TABLE gold_person_accident AS
SELECT
  u.Num_Acc, u.id_usager, u.grav,
  u.grav IN (2, 3) AS serious,
  c.accident_date, c.accident_hour,
  CASE WHEN c.accident_hour >= 22 OR c.accident_hour <= 5 THEN '1_night_22h_5h'
       WHEN c.accident_hour BETWEEN 6 AND 9 THEN '2_morning_6h_9h'
       WHEN c.accident_hour BETWEEN 10 AND 16 THEN '3_day_10h_16h'
       WHEN c.accident_hour BETWEEN 17 AND 21 THEN '4_evening_17h_21h' END AS hour_band,
  c.lum, c.atm, c.intersection,
  l.catr, l.vma, l.surf,
  u.catu, u.sexe,
  CASE WHEN u.birth_year IS NULL THEN 'unknown'
       WHEN 2024 - u.birth_year < 18 THEN '1_under_18'
       WHEN 2024 - u.birth_year < 25 THEN '2_18_24'
       WHEN 2024 - u.birth_year < 35 THEN '3_25_34'
       WHEN 2024 - u.birth_year < 50 THEN '4_35_49'
       WHEN 2024 - u.birth_year < 65 THEN '5_50_64'
       ELSE '6_65_plus' END AS age_band,
  v.catv
FROM s_usagers u
JOIN s_caract c USING (Num_Acc)
LEFT JOIN s_lieux l ON l.Num_Acc = u.Num_Acc AND l.road_rank = 1
LEFT JOIN s_vehicules v ON v.Num_Acc = u.Num_Acc AND v.id_vehicule = u.id_vehicule;

-- Answer table: serious-injury rate for each level of each factor.
CREATE OR REPLACE TABLE gold_serious_rate_by_factor AS
WITH long AS (
  SELECT 'hour_band' AS factor, hour_band AS level, serious FROM gold_person_accident
  UNION ALL SELECT 'lum', CAST(lum AS VARCHAR), serious FROM gold_person_accident
  UNION ALL SELECT 'catr', CAST(catr AS VARCHAR), serious FROM gold_person_accident
  UNION ALL SELECT 'vma', CAST(vma AS VARCHAR), serious FROM gold_person_accident
  UNION ALL SELECT 'catu', CAST(catu AS VARCHAR), serious FROM gold_person_accident
  UNION ALL SELECT 'age_band', age_band, serious FROM gold_person_accident
)
SELECT factor, coalesce(level, 'unknown') AS level, count(*) AS people,
       sum(serious::INT) AS serious_people, round(100.0 * avg(serious::INT), 2) AS serious_rate_pct
FROM long GROUP BY ALL ORDER BY factor, level;
