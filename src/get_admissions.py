import duckdb
import yaml
import logging
from pathlib import Path
import hydra
from omegaconf import DictConfig

LOGGER = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


def read_outcome_config(outcome_yml, icdset_key, inclusioncriteria_key):
    with open(outcome_yml, "r") as f:
        outcome_file = yaml.load(f, Loader=yaml.FullLoader)

    if len(outcome_file) != 1:
        raise ValueError(
            f"Expected one outcome in {outcome_yml}, "
            f"found: {list(outcome_file.keys())}"
        )

    _, outcome = next(iter(outcome_file.items()))
    predefined_admission = outcome["short_name"]

    if icdset_key not in outcome:
        raise ValueError(f"ICD set '{icdset_key}' not found in {outcome_yml}")

    icdset = outcome[icdset_key]

    if inclusioncriteria_key not in icdset:
        raise ValueError(
            f"Inclusion criteria '{inclusioncriteria_key}' "
            f"not found under '{icdset_key}'"
        )

    criteria = icdset[inclusioncriteria_key]

    return predefined_admission, icdset, criteria


def format_icd_codes(codes):
    if not codes:
        raise ValueError("ICD code list is empty.")

    return ",".join(f"'{code}'" for code in codes)


def get_admissions_query(predefined_admission, icdset, criteria, admissions_prefix, year):
    outcome_criteria = criteria["outcome_criteria"]

    if outcome_criteria == "first_n":
        icd_codes = (icdset.get("icd9", []) or []) + (icdset.get("icd10", []) or [])
        icd_string = format_icd_codes(icd_codes)
        first_n = int(criteria["first_n"])
        where_condition = " OR ".join(f"i.diagnoses[{i}] IN ({icd_string})" for i in range(1, first_n + 1))

    elif outcome_criteria == "conditional":
        primary_codes = (criteria.get("primary_icd9", []) or []) + (criteria.get("primary_icd10", []) or [])
        secondary_codes = (criteria.get("secondary_icd9", []) or []) + (criteria.get("secondary_icd10", []) or [])

        primary_icd = format_icd_codes(primary_codes)
        secondary_icd = format_icd_codes(secondary_codes)

        primary_position = int(criteria.get("primary_position", 1))
        secondary_start = int(criteria.get("secondary_start_position", 2))
        secondary_end = int(criteria.get("secondary_end_position", 25))

        secondary_condition = " OR ".join(f"i.diagnoses[{i}] IN ({secondary_icd})" for i in range(secondary_start, secondary_end + 1))
        where_condition = f"i.diagnoses[{primary_position}] IN ({primary_icd}) AND ({secondary_condition})"

    else:
        raise ValueError(f"Unsupported outcome_criteria: {outcome_criteria}")

    return f"""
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
        FROM read_parquet('{admissions_prefix}_{year}.parquet') AS i
        WHERE {where_condition}
    """


@hydra.main(config_path="../conf", config_name="config", version_base=None)
def main(cfg: DictConfig):
    outcome_yaml = Path("conf/outcomes") / f"{cfg.run.predefined_admission}.yaml"

    predefined_admission, icdset, criteria = read_outcome_config(
        outcome_yaml,
        cfg.run.icdset,
        cfg.run.inclusioncriteria
    )

    year = int(cfg.run.year)
    criteria_name = criteria["criteria_name"]

    LOGGER.info(
        "Processing predefined_admission=%s, year=%s",
        predefined_admission,
        year
    )

    query = get_admissions_query(
        predefined_admission=predefined_admission,
        icdset=icdset,
        criteria=criteria,
        admissions_prefix=Path(cfg.datapaths.dirs.input.admissions) / "admissions",
        year=year
    )

    output_dir = Path(cfg.datapaths.dirs.output) / predefined_admission
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = (output_dir/ f"admissions_{cfg.run.icdset}_{criteria_name}_{year}.parquet")
    conn = duckdb.connect()
    conn.execute(f"COPY ({query}) TO '{output_file}' (FORMAT PARQUET)")
    conn.close()
    LOGGER.info("Saved %s", output_file)


if __name__ == "__main__":
    main()