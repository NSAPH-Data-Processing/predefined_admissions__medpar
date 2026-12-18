import duckdb
import logging
import os

import hydra
from omegaconf import DictConfig

LOGGER = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

def get_county_strat_counts_yearly(denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission):
    return f"""
        WITH denom AS (
            SELECT 
                bene_id, 
                year, 
                county, 
                state,
                CASE
                    WHEN age_dob < 65 THEN '<65'
                    WHEN age_dob BETWEEN 65 AND 74 THEN '[65,74]'
                    WHEN age_dob BETWEEN 75 AND 84 THEN '[75,84]'
                    WHEN age_dob BETWEEN 85 AND 94 THEN '[85,94]'
                    WHEN age_dob BETWEEN 95 AND 104 THEN '[95,104]'
                    WHEN age_dob BETWEEN 105 AND 115 THEN '[105,115]'
                    ELSE NULL
                END AS age_grp,
                sex, 
                race, 
                race_rti, 
                dual,
                hmo,
                buyin,
                partd
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        ),
        adm_counts AS (
            SELECT 
                d.county, 
                d.state, 
                d.year, 
                d.age_grp, 
                d.sex, 
                d.race, 
                d.race_rti, 
                d.dual, 
                d.hmo, 
                d.buyin,
                d.partd,
                COUNT(*) AS n_admissions_{predefined_admission}__total,
                SUM(a.ffs_ind) AS n_admissions_{predefined_admission}__ffs,
                SUM(a.age_65plus_ind) AS n_admissions_{predefined_admission}__65plus,
                SUM(a.ffs65plus_ind) AS n_admissions_{predefined_admission}__ffs65plus,
                SUM(a.disabled_ind) AS n_admissions_{predefined_admission}__disabled,
                SUM(a.sample_20pct_ind) AS n_admissions_{predefined_admission}__sample20pct
            FROM read_parquet('{predefined_admission_file}') a
            INNER JOIN denom d 
                ON a.bene_id = d.bene_id
            GROUP BY d.county, d.state, d.year, d.age_grp, d.sex, d.race, d.race_rti, d.dual, d.hmo, d.buyin, d.partd
        ),
        unique_county AS (
            SELECT county, state, year
            FROM read_parquet('{unique_county_prefix}_{year}.parquet')
            UNION
            SELECT county, state, year
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        )
        SELECT 
            uc.county, 
            uc.state, 
            uc.year,
            s.age_grp, 
            s.sex,
            s.race,
            s.race_rti,
            s.dual,
            s.hmo, 
            s.buyin,
            s.partd,
            COALESCE(a.n_admissions_{predefined_admission}__total, 0) AS n_admissions_{predefined_admission}__total,
            COALESCE(a.n_admissions_{predefined_admission}__ffs, 0) AS n_admissions_{predefined_admission}__ffs,
            COALESCE(a.n_admissions_{predefined_admission}__65plus, 0) AS n_admissions_{predefined_admission}__65plus,
            COALESCE(a.n_admissions_{predefined_admission}__ffs65plus, 0) AS n_admissions_{predefined_admission}__ffs65plus,
            COALESCE(a.n_admissions_{predefined_admission}__disabled, 0) AS n_admissions_{predefined_admission}__disabled,
            COALESCE(a.n_admissions_{predefined_admission}__sample20pct, 0) AS n_admissions_{predefined_admission}__sample20pct
        FROM unique_county uc
        CROSS JOIN all_strata s
        LEFT JOIN adm_counts a
            ON uc.county = a.county 
            AND uc.state = a.state 
            AND uc.year = a.year
            AND s.age_grp = a.age_grp 
            AND s.sex = a.sex 
            AND s.race = a.race
            AND s.race_rti = a.race_rti 
            AND s.dual IS NOT DISTINCT FROM a.dual
            AND s.hmo = a.hmo 
            AND s.buyin = a.buyin
            AND s.partd IS NOT DISTINCT FROM a.partd
    """


def get_county_strat_counts_daily(denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission):
    return f"""
        WITH unique_county AS (
            SELECT county, state
            FROM read_parquet('{unique_county_prefix}_{year}.parquet')
            UNION
            SELECT county, state
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        ),
        denom AS (
            SELECT bene_id, county, state,
                CASE
                    WHEN age_dob < 65 THEN '<65'
                    WHEN age_dob BETWEEN 65 AND 74 THEN '[65,74]'
                    WHEN age_dob BETWEEN 75 AND 84 THEN '[75,84]'
                    WHEN age_dob BETWEEN 85 AND 94 THEN '[85,94]'
                    WHEN age_dob BETWEEN 95 AND 104 THEN '[95,104]'
                    WHEN age_dob BETWEEN 105 AND 115 THEN '[105,115]'
                    ELSE NULL
                END AS age_grp,
                sex, 
                race, 
                race_rti,
                dual, 
                hmo, 
                buyin,
                partd
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        ),
        daily_adm AS (
            SELECT 
                d.county, 
                d.state,
                a.admission_date AS date,
                d.age_grp, d.sex, d.race, d.race_rti, d.dual, d.hmo, d.buyin, d.partd,
                COUNT(*) AS n_admissions_{predefined_admission}__total,
                SUM(a.ffs_ind) AS n_admissions_{predefined_admission}__ffs,
                SUM(a.age_65plus_ind) AS n_admissions_{predefined_admission}__65plus,
                SUM(a.ffs65plus_ind) AS n_admissions_{predefined_admission}__ffs65plus,
                SUM(a.disabled_ind) AS n_admissions_{predefined_admission}__disabled,
                SUM(a.sample_20pct_ind) AS n_admissions_{predefined_admission}__sample20pct
            FROM read_parquet('{predefined_admission_file}') a
            INNER JOIN denom d 
                ON a.bene_id = d.bene_id
            GROUP BY d.county, d.state, a.admission_date, d.age_grp, d.sex, d.race, d.race_rti, d.dual, d.hmo, d.buyin, d.partd
        )
        SELECT 
            a.county, 
            a.state, 
            a.date,
            a.age_grp, 
            a.sex, 
            a.race, 
            a.race_rti, 
            a.dual, 
            a.hmo, 
            a.buyin,
            a.partd,
            a.n_admissions_{predefined_admission}__total,
            a.n_admissions_{predefined_admission}__ffs,
            a.n_admissions_{predefined_admission}__65plus,
            a.n_admissions_{predefined_admission}__ffs65plus,
            a.n_admissions_{predefined_admission}__disabled,
            a.n_admissions_{predefined_admission}__sample20pct
        FROM daily_adm a
        INNER JOIN unique_county uc
            ON a.county = uc.county 
            AND a.state = uc.state
    """


def create_all_strata(conn):
    conn.execute("""
        CREATE OR REPLACE TEMP TABLE all_strata AS
        SELECT *
        FROM (VALUES
            ('<65'), ('[65,74]'), ('[75,84]'), ('[85,94]'), ('[95,104]'), ('[105,115]')
        ) AS age(age_grp)
        CROSS JOIN (VALUES ('0'), ('1'), ('2')) AS sexes(sex)
        CROSS JOIN (VALUES ('0'), ('1'), ('2'), ('3'), ('4'), ('5'), ('6')) AS races(race)
        CROSS JOIN (VALUES ('0'), ('1'), ('2'), ('3'), ('4'), ('5'), ('6')) AS races_rti(race_rti)
        CROSS JOIN (VALUES (0), (1), (NULL)) AS duals(dual)
        CROSS JOIN (VALUES (0), (1)) AS buyins(buyin)
        CROSS JOIN (VALUES (0), (1)) AS hmos(hmo)
        CROSS JOIN (VALUES (0), (1), (NULL)) AS partds(partd)
    """)


@hydra.main(config_path="../conf", config_name="config", version_base=None)
def main(cfg: DictConfig):
    year = int(cfg.run.year)
    freq = cfg.run.temporal_frequency
    predefined_admission = cfg.run.predefined_admission
    icdset = cfg.run.icdset
    criteria = cfg.run.criteria_name

    geo_dir = cfg.datapaths.dirs.input.us_geoboundaries__census
    denom_prefix = f"{cfg.datapaths.dirs.input.denom}/denom"
    predefined_admission_dir = f"{cfg.datapaths.dirs.output}/{predefined_admission}"
    predefined_admission_file = f"{predefined_admission_dir}/admissions_{icdset}_{criteria}_{year}.parquet"
    unique_county_prefix = f"{geo_dir}/us_uniqueid__census/county_yearly/us_uniqueid__census__county_yearly_"

    output_dir = f"{predefined_admission_dir}/county_{freq}"
    output_name = "strat_counts" if freq == "yearly" else "strat_sparse_counts"
    output_file = f"{output_dir}/{output_name}_{icdset}_{criteria}_{year}.parquet"

    os.makedirs(output_dir, exist_ok=True)

    with duckdb.connect(":memory:") as conn:
        if freq == "yearly":
            create_all_strata(conn)
            query = get_county_strat_counts_yearly(
                denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission
            )
        elif freq == "daily":
            query = get_county_strat_counts_daily(
                denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission
            )
        else:
            raise ValueError(f"Unsupported temporal_frequency: {freq}")

        LOGGER.info("Preparing %s county strat counts for %s", freq, predefined_admission)
        LOGGER.info("Writing output to %s", output_file)
        conn.execute(f"""
            COPY ({query})
            TO '{output_file}'
            (FORMAT PARQUET)
        """)
        LOGGER.info("Successfully written output to %s", output_file)

if __name__ == "__main__":
    main()