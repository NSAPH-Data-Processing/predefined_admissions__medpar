#!/bin/bash
#SBATCH --job-name=predefined_admissions
#SBATCH --array=0-896%20
#SBATCH --cpus-per-task=2
#SBATCH --mem=108G
#SBATCH --time=02:00:00
#SBATCH --partition=dominici-ultra
#SBATCH --output=logs/slurm-%A_%a.out
#SBATCH --error=logs/slurm-%A_%a.err

mkdir -p logs

# Activate environment
source null 
micromamba activate nsaph_data_cms_data_prep

# Read outcomes from config.yaml
mapfile -t OUTCOMES < <(
    python -c "from omegaconf import OmegaConf; cfg = OmegaConf.load('conf/config.yaml'); print('\n'.join(cfg.run.outcomes))"
)

# One outcome-year per array task
NUM_YEARS=23
YEAR=$((2000 + SLURM_ARRAY_TASK_ID % NUM_YEARS))
OUTCOME_INDEX=$((SLURM_ARRAY_TASK_ID / NUM_YEARS))
OUTCOME="${OUTCOMES[$OUTCOME_INDEX]}"
echo "Processing outcome: $OUTCOME, year: $YEAR"

snakemake \
    --snakefile snakefile_admissions \
    --config year="$YEAR" outcome="$OUTCOME" \
    --cores 1 \
    --rerun-incomplete \
    --nolock 
