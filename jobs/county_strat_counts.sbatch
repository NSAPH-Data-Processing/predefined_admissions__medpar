#!/bin/bash
#SBATCH --job-name=county_strat_counts
#SBATCH -p dominici-large
#SBATCH -c 4
#SBATCH --mem=32GB
#SBATCH -t 0-01:00
#SBATCH --array=0-45
#SBATCH -o logs/slurms/county_strat_counts_%A_%a.out
#SBATCH -e logs/slurms/county_strat_counts_%A_%a.err

YEARS=($(seq 2000 2022))
FREQS=(yearly daily)

YEAR_IDX=$((SLURM_ARRAY_TASK_ID / 2))
FREQ_IDX=$((SLURM_ARRAY_TASK_ID % 2))

YEAR=${YEARS[$YEAR_IDX]}
FREQ=${FREQS[$FREQ_IDX]}

echo "Running year=${YEAR}, freq=${FREQ}"

source null 
micromamba activate nsaph_data_cms_data_prep

python src/county_strat_counts.py \
    run.year=${YEAR} \
    run.temporal_frequency=${FREQ}