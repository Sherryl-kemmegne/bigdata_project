-- Silver layer: typed and cleaned tables built from the bronze CSV files.
-- Placeholders {bronze} and {silver} are filled by src/run_silver.py (local folder or s3:// prefix).
-- Raw files: ';' separated, every field quoted, decimal comma, ' -1' = "non renseigne".

-- "Non renseigne" codes (-1), empty strings, N/A and non-breaking spaces (U+00A0) become NULL.
CREATE OR REPLACE MACRO nr(x) AS NULLIF(NULLIF(NULLIF(trim(replace(x, chr(160), '')), ''), '-1'), 'N/A');
CREATE OR REPLACE MACRO toint(x) AS TRY_CAST(nr(x) AS INTEGER);

CREATE OR REPLACE VIEW raw_caract AS SELECT * FROM read_csv('{bronze}/caract-2024-dep75.csv', delim=';', quote='"', header=true, all_varchar=true, hive_partitioning=false);
CREATE OR REPLACE VIEW raw_lieux AS SELECT * FROM read_csv('{bronze}/lieux-2024-dep75.csv', delim=';', quote='"', header=true, all_varchar=true, hive_partitioning=false);
CREATE OR REPLACE VIEW raw_usagers AS SELECT * FROM read_csv('{bronze}/usagers-2024-dep75.csv', delim=';', quote='"', header=true, all_varchar=true, hive_partitioning=false);
CREATE OR REPLACE VIEW raw_vehicules AS SELECT * FROM read_csv('{bronze}/vehicules-2024-dep75.csv', delim=';', quote='"', header=true, all_varchar=true, hive_partitioning=false);

-- One row per accident.
CREATE OR REPLACE TABLE silver_caract AS
SELECT
  Num_Acc,
  make_date(toint(an), toint(mois), toint(jour)) AS accident_date,
  TRY_CAST(hrmn AS TIME) AS accident_time,
  hour(TRY_CAST(hrmn AS TIME)) AS accident_hour,
  toint(lum) AS lum, nr(dep) AS dep, nr(com) AS com, toint(agg) AS agg,
  toint("int") AS intersection, toint(atm) AS atm, toint(col) AS collision, nr(adr) AS adr,
  TRY_CAST(replace(nr("lat"), ',', '.') AS DOUBLE) AS lat,
  TRY_CAST(replace(nr("long"), ',', '.') AS DOUBLE) AS lon
FROM raw_caract;

-- One row per accident and road (an accident at a junction has two rows in the source).
-- road_rank 1 = the road kept for the analysis: a named road first, then source order.
CREATE OR REPLACE TABLE silver_lieux AS
WITH numbered AS (SELECT row_number() OVER () AS src_order, * FROM raw_lieux)
SELECT
  Num_Acc,
  row_number() OVER (PARTITION BY Num_Acc ORDER BY (nr(voie) IS NULL), src_order) AS road_rank,
  toint(catr) AS catr, nr(voie) AS voie, toint(circ) AS circ, toint(nbv) AS nbv,
  toint(prof) AS prof, toint(plan) AS plan, toint(surf) AS surf, toint(infra) AS infra,
  toint(situ) AS situ, toint(vma) AS vma
FROM numbered;

-- One row per person involved. The ids contain U+00A0 as thousands separator: keep digits only.
CREATE OR REPLACE TABLE silver_usagers AS
SELECT
  Num_Acc,
  regexp_replace(id_usager, '[^0-9]', '', 'g') AS id_usager,
  regexp_replace(id_vehicule, '[^0-9]', '', 'g') AS id_vehicule,
  nr(num_veh) AS num_veh, toint(place) AS place, toint(catu) AS catu, toint(grav) AS grav,
  toint(sexe) AS sexe, toint(an_nais) AS birth_year, toint(trajet) AS trajet,
  toint(secu1) AS secu1, toint(secu2) AS secu2, toint(secu3) AS secu3
FROM raw_usagers;

-- One row per vehicle.
CREATE OR REPLACE TABLE silver_vehicules AS
SELECT
  Num_Acc,
  regexp_replace(id_vehicule, '[^0-9]', '', 'g') AS id_vehicule,
  nr(num_veh) AS num_veh, toint(senc) AS senc, toint(catv) AS catv, toint(obs) AS obs,
  toint(obsm) AS obsm, toint(choc) AS choc, toint(manv) AS manv, toint(motor) AS motor
FROM raw_vehicules;
