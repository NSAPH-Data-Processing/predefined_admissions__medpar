import duckdb
import yaml
import logging
from pathlib import Path

import hydra
from omegaconf import DictConfig


LOGGER = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


def read_outcome_config(outcome_yml, icdset_key, inclusioncriteria_key):
    with open(outcome_yml, "r") as f:
        outcome_file = yaml.load(f, Loader=yaml.FullLoader)

    if len(outcome_file) != 1:
        raise ValueError(f"Expected one outcome in {outcome_yml}, found: {list(outcome_file.keys())}")

    _, outcome = next(iter(outcome_file.items()))
    predefined_admission = outcome["short_name"]

    if icdset_key not in outcome:
        raise ValueError(f"ICD set '{icdset_key}' not found in {outcome_yml}")

    icdset = outcome[icdset_key]

    if inclusioncriteria_key not in icdset:
        raise ValueError(f"Inclusion criteria '{inclusioncriteria_key}' not found under '{icdset_key}'")

    return predefined_admission, icdset, icdset[inclusioncriteria_key]


def format_icd_codes(codes):
    if not codes:
        raise ValueError("ICD code list is empty.")
    return ",".join(f"'{code}'" for code in codes)


def get_admission_condition(icdset, criteria):
    outcome_criteria = criteria["outcome_criteria"]

    if outcome_criteria == "first_n":
        codes = (icdset.get("icd9", []) or []) + (icdset.get("icd10", []) or [])
        icd_string = format_icd_codes(codes)
        first_n = int(criteria["first_n"])
        return " OR ".join(f"i.diagnoses[{i}] IN ({icd_string})" for i in range(1, first_n + 1))

    if outcome_criteria == "conditional":
        primary_codes = (criteria.get("primary_icd9", []) or []) + (criteria.get("primary_icd10", []) or [])
        secondary_codes = (criteria.get("secondary_icd9", []) or []) + (criteria.get("secondary_icd10", []) or [])

        primary_icd = format_icd_codes(primary_codes)
        secondary_icd = format_icd_codes(secondary_codes)

        primary_position = int(criteria.get("primary_position", 1))
        secondary_start = int(criteria.get("secondary_start_position", 2))
        secondary_end = int(criteria.get("secondary_end_position", 25))

        secondary_condition = " OR ".join(
            f"i.diagnoses[{i}] IN ({secondary_icd})"
            for i in range(secondary_start, secondary_end + 1)
        )

        return f"i.diagnoses[{primary_position}] IN ({primary_icd}) AND ({secondary_condition})"

    raise ValueError(f"Unsupported outcome_criteria: {outcome_criteria}")


def create_admissions_table(conn, admissions_prefix, years, predefined_admission, icdset, criteria):
    condition = get_admission_condition(icdset, criteria)
    files = [f"{admissions_prefix}_{year}.parquet" for year in years]
    file_string = ",".join(f"'{file}'" for file in files)

    conn.execute(f"""
        CREATE OR REPLACE TABLE admissions AS
        SELECT
            i.bene_id,
            i.year,
            i.adm_id,
            i.admission_date,
            i.discharge_date,
            '{predefined_admission}' AS predefined_admission,
            i.ffs_ind,
            i.age_65plus_ind,
            i.ffs65plus_ind,
            i.disabled_ind,
            i.sample_20pct_ind
        FROM read_parquet([{file_string}]) AS i
        WHERE {condition}
    """)


def exclude_readmissions(conn, readmission_days):
    conn.execute("""
        CREATE OR REPLACE TABLE admissions_ordered AS
        SELECT *,
            ROW_NUMBER() OVER (
                PARTITION BY bene_id
                ORDER BY admission_date, discharge_date, adm_id
            ) AS rn
        FROM admissions
    """)

    conn.execute(f"""
        CREATE OR REPLACE TABLE admissions_filtered AS
        WITH RECURSIVE admission_sequence AS (
            SELECT *, discharge_date AS index_discharge_date, TRUE AS keep_admission
            FROM admissions_ordered
            WHERE rn = 1

            UNION ALL

            SELECT
                n.*,
                CASE
                    WHEN DATE_DIFF('day', p.index_discharge_date, n.admission_date) >= {readmission_days}
                    THEN n.discharge_date
                    ELSE p.index_discharge_date
                END AS index_discharge_date,
                DATE_DIFF('day', p.index_discharge_date, n.admission_date) >= {readmission_days} AS keep_admission
            FROM admission_sequence p
            JOIN admissions_ordered n
                ON p.bene_id = n.bene_id
                AND n.rn = p.rn + 1
        )
        SELECT * EXCLUDE (rn, index_discharge_date, keep_admission)
        FROM admission_sequence
        WHERE keep_admission
    """)


def write_yearly_outputs(conn, output_dir, icdset_key, criteria_name, years):
    output_dir.mkdir(parents=True, exist_ok=True)

    for year in years:
        output_file = output_dir / f"admissions_{icdset_key}_{criteria_name}_{year}.parquet"

        conn.execute(f"""
            COPY (
                SELECT *
                FROM admissions_filtered
                WHERE year = {year}
                ORDER BY bene_id, admission_date
            )
            TO '{output_file}' (FORMAT PARQUET)
        """)

        LOGGER.info("Saved %s", output_file)


@hydra.main(config_path="../conf", config_name="config", version_base=None)
def main(cfg: DictConfig):
    outcome_yaml = Path("conf/outcomes") / f"{cfg.run.predefined_admission}.yaml"

    predefined_admission, icdset, criteria = read_outcome_config(
        outcome_yaml,
        cfg.run.icdset,
        cfg.run.inclusioncriteria
    )
    if "exclude_readmissions_days" not in criteria:
        raise ValueError("Selected inclusion criteria does not define 'exclude_readmissions_days'.")

    criteria_name = criteria["criteria_name"]
    readmission_days = int(criteria["exclude_readmissions_days"])
    years = [int(year) for year in cfg.run.years]

    admissions_prefix = Path(cfg.datapaths.dirs.input.admissions) / "admissions"
    output_dir = Path(cfg.datapaths.dirs.output) / predefined_admission
    output_dir.mkdir(parents=True, exist_ok=True)

    db_path = output_dir / f"{predefined_admission}_{criteria_name}.db"
    LOGGER.info("Temporary DuckDB: %s", db_path)

    conn = duckdb.connect(str(db_path))

    try:
        create_admissions_table(conn, admissions_prefix, years, predefined_admission, icdset, criteria)

        n_admissions = conn.execute("SELECT COUNT(*) FROM admissions").fetchone()[0]
        LOGGER.info("Found %s qualifying admissions", n_admissions)

        exclude_readmissions(conn, readmission_days)

        n_filtered = conn.execute("SELECT COUNT(*) FROM admissions_filtered").fetchone()[0]
        LOGGER.info("Retained %s admissions after readmission exclusion", n_filtered)

        write_yearly_outputs(conn, output_dir, cfg.run.icdset, criteria_name, years)

    finally:
        conn.close()
    
    # Delete temporary database only after successful processing
    if db_path.exists():
        db_path.unlink()
        LOGGER.info("Deleted temporary DuckDB database: %s", db_path)

    LOGGER.info("Finished readmission exclusion")


if __name__ == "__main__":
    main()