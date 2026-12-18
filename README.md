# Predefined Admissions

The `predefined_admissions` pipeline creates standardized Medicare inpatient admission products for predefined health outcomes.

The pipeline uses outcome-specific YAML configurations to define ICD-9/ICD-10 code sets and inclusion criteria. It identifies qualifying admissions from prepared inpatient data and produces admission-level and geographic aggregate products at the county and ZCTA levels.


## Repository Structure

```text
predefined_admissions/
├── conf/
│   ├── config.yaml
│   ├── datapaths/
│   │   └── predefined_admissions.yaml
│   ├── outcomes/
│   │   ├── resp_diseases.yaml
│   │   ├── cvd.yaml
│   │   └── ...
│   └── icdspec.yaml
│
├── src/
│   ├── get_icd_code.py
│   ├── get_admissions.py
│   ├── exclude_readmissions.py
│   ├── county_counts.py
│   ├── zcta_counts.py
│   ├── county_strat_counts.py
│   └── zcta_strat_counts.py
│
├── Snakefile_admissions
├── Snakefile_readmissions
└── README.md
```

## Pipeline Overview

The pipeline contains two admission workflows:

1. Predefined admissions
2. Readmission-excluded admissions

### Predefined Admissions

`get_admissions.py` identifies admissions that satisfy the selected predefined outcome, ICD code set, and inclusion criterion.

Each year can be processed independently.

```text
Prepared inpatient data
        |
        v
   Outcome YAML
        |
        v
 get_admissions.py
        |
        v
Admission-level Parquet
        |
        +-- County counts
        +-- ZCTA counts
        +-- County stratified counts
        +-- ZCTA stratified counts
```

The workflow is orchestrated by:

```text
Snakefile_admissions
```

### Readmission-Excluded Admissions

An inclusion criterion can optionally define a readmission exclusion window.

For example:

```yaml
exclude_readmissions_days: 30
```

Because readmissions can cross calendar-year boundaries, readmission filtering is performed across all configured years together.

```text
Prepared inpatient data: 2000-2022
              |
              v
       Apply ICD criteria
              |
              v
   Cross-year readmission
          exclusion
              |
              v
 Filtered admissions by year
              |
              +-- County counts
              +-- ZCTA counts
              +-- County stratified counts
              +-- ZCTA stratified counts
```

The workflow is orchestrated by:

```text
Snakefile_readmissions
```

## Configuration

The main pipeline configuration is defined in:

```text
conf/config.yaml
```

Example:

```yaml
run:
  outcomes: conf/outcomes/resp_diseases.yaml
  predefined_admission: resp_diseases
  icdset: icdset1
  inclusioncriteria: inclusioncriteria1
  years: [2000, 2001, 2002, 2003, 2004, 2005, 2006...]
  geoboundaries: [county, zcta]
  temporal_frequencies: [yearly, daily]
```

The selected `inclusioncriteria` determines how admissions are identified.

## Outcome Definitions

Outcome definitions are stored in:

```text
conf/outcomes/
```

For example:

```text
conf/outcomes/resp_diseases.yaml
```

Each predefined admission can contain multiple ICD code sets and multiple inclusion criteria.

Example:

```yaml
resp_diseases:
  short_name: resp_diseases
  long_name: Respiratory Diseases

  icdset1:
    icd9: "..."
    icd10: "..."
    inclusioncriteria1:
      definition_author: "..."
      criteria_name: dx25_all
      outcome_criteria: first_n
      first_n: 25

    inclusioncriteria2:
      definition_author: "..."
      criteria_name: dx25_noreadmissions30d
      outcome_criteria: first_n
      first_n: 25
      exclude_readmissions_days: 30
```

The same structure can be used for other predefined outcomes such as cardiovascular disease, respiratory disease, ADRD, or other disease-specific admission definitions.

## Inclusion Criteria

### First N Diagnosis Positions

The `first_n` criterion identifies admissions where a qualifying ICD code occurs within the first `N` diagnosis positions.

Example:

```yaml
inclusioncriteria1:
  criteria_name: dx25_all
  outcome_criteria: first_n
  first_n: 25
```

### Readmission Exclusion

Readmission exclusion is enabled by adding `exclude_readmissions_days` to an inclusion criterion.

Example:

```yaml
inclusioncriteria2:
  criteria_name: dx25_noreadmissions30d
  outcome_criteria: first_n
  first_n: 25
  exclude_readmissions_days: 30
```

The inclusion criterion can have any identifier, such as:

```text
inclusioncriteria1
inclusioncriteria2
inclusioncriteria3
...
```

The presence of `exclude_readmissions_days` determines whether the readmission workflow is required.

## Input Data

The pipeline expects prepared inpatient data by year.

```text
inpatient_2000.parquet
inpatient_2001.parquet
...
inpatient_2022.parquet
```

The prepared inpatient data contain the admission information, diagnoses, beneficiary characteristics, and geographic information required to identify predefined admissions.

Aggregate scripts additionally use denominator and geographic reference products configured through the repository datapaths.

## Admission-Level Outputs

Admission-level products follow the naming convention:

```text
admissions_<icdset>_<criteria_name>_<year>.parquet
```

Example:

```text
admissions_icdset1_dx25_all_2010.parquet
```

For a readmission-excluded criterion:

```text
admissions_icdset1_dx25_noreadmissions30d_2010.parquet
```

## Aggregate Outputs

Outputs are organized by predefined admission, geography, and temporal frequency.

```text
<predefined_admission>/
|
├── admissions_icdset1_dx25_all_2000.parquet
├── admissions_icdset1_dx25_all_2001.parquet
├── ...
|
├── county_yearly/
│   ├── counts_icdset1_dx25_all_2000.parquet
│   └── strat_counts_icdset1_dx25_all_2000.parquet
|
├── county_daily/
│   ├── counts_icdset1_dx25_all_2000.parquet
│   └── strat_sparse_counts_icdset1_dx25_all_2000.parquet
|
├── zcta_yearly/
│   ├── counts_icdset1_dx25_all_2000.parquet
│   └── strat_counts_icdset1_dx25_all_2000.parquet
|
└── zcta_daily/
    ├── counts_icdset1_dx25_all_2000.parquet
    └── strat_sparse_counts_icdset1_dx25_all_2000.parquet
```

## Admission Counts

County and ZCTA aggregate products contain admission counts for the following populations:

```text
n_admissions_<predefined_admission>__total
n_admissions_<predefined_admission>__65plus
n_admissions_<predefined_admission>__ffs
n_admissions_<predefined_admission>__ffs65plus
n_admissions_<predefined_admission>__disabled
```

## Stratified Products

Stratified products support the following dimensions:

- `age_grp`
- `sex`
- `race`
- `race_rti`
- `dual`
- `hmo`
- `buyin`


### Yearly Stratified Products

Yearly stratified products are dense and include geography × strata combinations with zero admissions.

Output naming:

```text
strat_counts_<icdset>_<criteria_name>_<year>.parquet
```

### Daily Stratified Products

Daily stratified products are sparse and contain observed geography/date/strata combinations.

Output naming:

```text
strat_sparse_counts_<icdset>_<criteria_name>_<year>.parquet
```

## Running Predefined Admissions

Normal predefined admissions can be processed independently by year.

### Dry Run

```bash
snakemake \
    --snakefile Snakefile_admissions \
    --cores 4 \
    --config year=2000 \
    --dry-run \
    --printshellcmds
```

### Run

```bash
snakemake \
    --snakefile Snakefile_admissions \
    --cores 4 \
    --config year=2000 \
    --rerun-incomplete
```

For a complete release, `Snakefile_admissions` can be submitted using a SLURM array with one task per year.

## Running Readmission Exclusion

Readmission exclusion processes all configured years together because readmissions can cross year boundaries.

### Dry Run

```bash
snakemake \
    --snakefile Snakefile_readmissions \
    --cores 4 \
    --dry-run \
    --printshellcmds
```

### Run

```bash
snakemake \
    --snakefile Snakefile_readmissions \
    --cores 4 \
    --rerun-incomplete
```

The readmission workflow should not be split into independent year-level jobs.

## Running Individual Scripts

Individual pipeline components can also be run directly using Hydra overrides.

### Get Admissions

```bash
python src/get_admissions.py \
    run.year=2010
```

### County Counts

```bash
python src/county_counts.py \
    run.year=2010 \
    run.temporal_frequency=yearly
```

### ZCTA Counts

```bash
python src/zcta_counts.py \
    run.year=2010 \
    run.temporal_frequency=yearly
```

### County Stratified Counts

```bash
python src/county_strat_counts.py \
    run.year=2010 \
    run.temporal_frequency=yearly
```

### ZCTA Stratified Counts

```bash
python src/zcta_strat_counts.py \
    run.year=2010 \
    run.temporal_frequency=daily
```

## Adding a New Predefined Admission

To add a new predefined admission:

1. **Check `conf/outcomes/` for an existing outcome YAML.**
   - If the YAML already exists with the required ICD-9 and ICD-10 code set, manually add the new `inclusioncriteria` under the appropriate `icdset`.
   - If the outcome YAML does not exist, define the outcome in `conf/icdspec.yaml` and run:

     ```bash
     python src/get_icd_code.py
     ```

     This generates the ICD code-list YAML under `conf/outcomes/`.

2. **Define one or more inclusion criteria** in the outcome YAML.

3. **Update `conf/config.yaml`** with the `predefined_admission`, `icdset`, and `inclusioncriteria` to run.

   Example:

   ```yaml
   run:
     predefined_admission: cvd
     icdset: icdset1
     inclusioncriteria: inclusioncriteria1
   ```

4. **Run the appropriate workflow.**
   - Use `Snakefile_admissions` for standard predefined admissions.
   - Use `Snakefile_readmissions` when the selected inclusion criterion contains `exclude_readmissions_days`.

Output paths and filenames are derived from the selected predefined admission, ICD set, and inclusion criterion.

## Pipeline Components

| Script | Description |
| --- | --- |
| `get_icd_code.py` | Generates ICD code-list YAMLs from ICD reference files |
| `get_admissions.py` | Identifies admissions satisfying the selected outcome criteria |
| `exclude_readmissions.py` | Applies cross-year readmission exclusion |
| `county_counts.py` | Generates county-level admission counts |
| `zcta_counts.py` | Generates ZCTA-level admission counts |
| `county_strat_counts.py` | Generates county-level stratified admission counts |
| `zcta_strat_counts.py` | Generates ZCTA-level stratified admission counts |
| `Snakefile_admissions` | Orchestrates standard predefined admissions and aggregates |
| `Snakefile_readmissions` | Orchestrates cross-year readmission exclusion and aggregates |