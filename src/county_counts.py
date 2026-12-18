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


def get_county_counts_yearly(denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission):
    return f"""
        WITH predefined_adm_counts AS (
            SELECT 
                d.county, 
                d.state, 
                d.year, 
                COUNT(*) total, 
                SUM(a.age_65plus_ind) AS age65,
                SUM(a.ffs_ind) AS ffs, 
                SUM(a.ffs65plus_ind) AS ffs65, 
                SUM(a.disabled_ind) AS disabled,
                SUM(a.sample_20pct_ind) sample20pct
            FROM read_parquet('{predefined_admission_file}') a
            INNER JOIN read_parquet('{denom_prefix}_{year}.parquet') d
                ON a.bene_id = d.bene_id
            GROUP BY d.county, d.state, d.year
        ),
        county AS (
            SELECT county, state, year
            FROM read_parquet('{unique_county_prefix}_{year}.parquet')
            UNION
            SELECT county, state, year
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        )
        SELECT 
            c.county, 
            c.state, 
            c.year,
            COALESCE(a.total, 0) AS n_admissions_{predefined_admission}__total,
            COALESCE(a.age65, 0) AS n_admissions_{predefined_admission}__65plus,
            COALESCE(a.ffs, 0) AS n_admissions_{predefined_admission}__ffs,
            COALESCE(a.ffs65, 0) AS n_admissions_{predefined_admission}__ffs65plus,
            COALESCE(a.disabled, 0) AS n_admissions_{predefined_admission}__disabled,
            COALESCE(a.sample20pct, 0) AS n_admissions_{predefined_admission}__sample20pct
        FROM county c
        LEFT JOIN predefined_adm_counts a 
            ON c.county = a.county 
            AND c.state = a.state 
            AND c.year = a.year
    """


def get_county_counts_daily(denom_prefix, predefined_admission_file, unique_county_prefix, year, predefined_admission):
    return f"""
        WITH predefined_adm_counts AS (
            SELECT
                d.county,
                d.state,
                a.admission_date AS date,
                COUNT(*) AS total,
                SUM(a.age_65plus_ind) AS age65,
                SUM(a.ffs_ind) AS ffs,
                SUM(a.ffs65plus_ind) AS ffs65,
                SUM(a.disabled_ind) AS disabled,
                SUM(a.sample_20pct_ind) sample20pct
            FROM read_parquet('{predefined_admission_file}') a
            INNER JOIN read_parquet('{denom_prefix}_{year}.parquet') d
                ON a.bene_id = d.bene_id
            GROUP BY
                d.county,
                d.state,
                a.admission_date
        ),
        county AS (
            SELECT county, state
             FROM read_parquet('{unique_county_prefix}_{year}.parquet')
            UNION
            SELECT county, state
            FROM read_parquet('{denom_prefix}_{year}.parquet')
        ),
        dates AS (
            SELECT UNNEST(GENERATE_SERIES(
                DATE '{year}-01-01', DATE '{year}-12-31', INTERVAL '1 day'
            ))::DATE date
        ),
        county_dates AS (
            SELECT c.county, c.state, d.date 
            FROM county c CROSS JOIN dates d
        )
        SELECT cd.county, cd.state, cd.date,
            COALESCE(a.total, 0) AS n_admissions_{predefined_admission}__total,
            COALESCE(a.age65, 0) AS n_admissions_{predefined_admission}__65plus,
            COALESCE(a.ffs, 0) AS n_admissions_{predefined_admission}__ffs,
            COALESCE(a.ffs65, 0) AS n_admissions_{predefined_admission}__ffs65plus,
            COALESCE(a.disabled, 0) AS n_admissions_{predefined_admission}__disabled,
            COALESCE(a.sample20pct, 0) AS n_admissions_{predefined_admission}__sample20pct
        FROM county_dates cd
        LEFT JOIN predefined_adm_counts a
             ON cd.county = a.county AND cd.state = a.state AND cd.date = a.date
    """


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
    output_dir = f"{predefined_admission_dir}/county_{freq}"
    output_file = f"{output_dir}/counts_{icdset}_{criteria}_{year}.parquet"

    params = dict(
        denom_prefix=denom_prefix,
        predefined_admission_file=predefined_admission_file,
        unique_county_prefix=f"{geo_dir}/us_uniqueid__census/county_yearly/us_uniqueid__census__county_yearly_",
        year=year,
        predefined_admission=predefined_admission,
    )

    if freq == "yearly":
        query = get_county_counts_yearly(**params)
    elif freq == "daily":
        query = get_county_counts_daily(**params)
    else:
        raise ValueError(f"Unsupported temporal_frequency: {freq}")

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    LOGGER.info("Preparing %s county counts for %s", freq, predefined_admission)
    with duckdb.connect(":memory:") as conn:
        LOGGER.info("Writing output to %s", output_file)
        conn.execute(f"""
            COPY ({query})
            TO '{output_file}'
            (FORMAT PARQUET)
        """)
        LOGGER.info("Successfully written output to %s", output_file)


if __name__ == "__main__":
    main()