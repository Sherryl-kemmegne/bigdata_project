# Accidents de la route à Paris (2024) : quels facteurs vont avec les blessures graves ?

**Auteurs :** KEMMEGNE DASSI Sherryl et MORRIS Emmanuel (ECE Paris, Écosystème Big Data II, groupe Gr03).

**Prérequis :** un compte Onyxia (https://onyxia.adm.adaltas.cloud) avec un service `vscode-pyspark` lancé (Python 3.13, Java 21, PySpark 4.1.1 ; 4 CPU / 4 Gi utilisés), votre profil S3 collé dans le terminal (Données > paramètres du profil), et `pip install --user duckdb boto3 pandas scipy statsmodels matplotlib`.

**Jeu de données :** « Bases de données annuelles des accidents corporels de la circulation routière », année 2024 (https://www.data.gouv.fr/fr/datasets/53698f4ca3a729239d2036df/), Licence Ouverte, téléchargé le 2026-11-28. Fichiers complets : 33,8 Mo. **Sous-ensemble utilisé : département 75 (Paris), 4 191 accidents, 2 731 148 octets (2,73 Mo)**, extrait par `src/filter_subset.py` (sous-ensemble documenté, accepté par l'enseignante).

**Problématique :** À Paris en 2024, quels facteurs (type de véhicule, heure, vitesse maximale autorisée, âge) sont associés à une blessure grave (tué ou hospitalisé) parmi les personnes impliquées dans des accidents corporels ? Nous calculons des taux de blessures graves et des odds ratios sur les données nettoyées et jointes. Les principaux chiffres sont vérifiés de façon indépendante sur les fichiers bruts.

**Chemins S3** (bucket `user-e-morris-ece`, à remplacer par le vôtre) : brut `s3://user-e-morris-ece/accidents/bronze/year=2024/dep=75/`, traité `.../accidents/silver/` et `.../accidents/gold/`, sorties du benchmark `.../accidents/bench/`.

**Reproduction** (dans le terminal du service, environ 5 minutes) :
```bash
git clone https://github.com/Sherryl-kemmegne/bigdata_project.git && cd bigdata_project
source src/use_profile_credentials.sh        # charge les clés S3 à jour, n'affiche rien
B=https://static.data.gouv.fr/resources/bases-de-donnees-annuelles-des-accidents-corporels-de-la-circulation-routiere-annees-de-2005-a-2024
mkdir full_2024 && (cd full_2024 && for f in 20251021-115900/caract 20251021-115812/lieux 20251107-100240/vehicules 20251021-115506/usagers; do curl -sSfO $B/$f-2024.csv; done)
python3 src/filter_subset.py --input full_2024 --output data/raw --dep 75     # 2731148 octets
BUCKET=user-e-morris-ece; S3=s3://$BUCKET/accidents                            # votre bucket ici
python3 src/upload_bronze.py --input data/raw --bucket $BUCKET                  # bronze + contrôle de taille
python3 src/run_silver.py --bronze $S3/bronze/year=2024/dep=75 --silver $S3/silver   # 4191/6865/9132/7093 lignes
python3 src/run_gold.py --silver $S3/silver --gold $S3/gold                     # 9132 personnes, 35 lignes de taux
python3 src/verify.py --bronze data/raw --gold $S3/gold                         # les 5 contrôles doivent dire OK
python3 src/analysis.py --gold $S3/gold && python3 src/make_figures.py --gold $S3/gold --lang fr   # taux, tests, régressions, figure
python3 src/benchmark.py --bronze $S3/bronze/year=2024/dep=75 --out $S3/bench --runs 3  # DuckDB contre Spark
python3 src/scale_test.py --src data/raw --work /tmp/scale --factors 1,10,100 --runs 2  # x10 et x100, fichiers locaux temporaires
```
**Relance :** chaque étape écrase sa sortie, on peut donc la relancer seule. Les clés S3 expirent après environ 2 jours : coller de nouveau le script du profil, puis `source src/use_profile_credentials.sh` (sinon les anciennes variables `AWS_*` donnent `InvalidAccessKeyId`). `full_2024/` et `data/` sont ignorés par git. Chaque script affiche d'abord `ns=<namespace> | date heure` ; les captures de `evidence/` (01 à 11) viennent de ces exécutions. Les messages affichés par les scripts sont en anglais.
