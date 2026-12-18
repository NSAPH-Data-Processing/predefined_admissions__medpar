#!/bin/bash
#SBATCH --job-name=readmissions
#SBATCH --array=0-18
#SBATCH --cpus-per-task=2
#SBATCH --mem=500G
#SBATCH --time=03:00:00
#SBATCH --partition=dominici-ultra
#SBATCH --output=logs/readmit-aggregates-%A_%a.out
#SBATCH --error=logs/readmit-aggregates-%A_%a.err

mkdir -p logs

# Activate environment
source null 
micromamba activate nsaph_data_cms_data_prep

OUTCOMES=(tuberculosis west_nile trypanosomiasis tick_encephalitis rickettsioses resp_diseases relapsing_fever pneumonia mosquito_encephalitis malaria lyme leishmaniasis intestinal_viral_infect intestinal_infect intestinal_bacterial_infect dengue cdifficile babesiosis arthropod_hemorrhagic_fever)
OUTCOME=${OUTCOMES[$SLURM_ARRAY_TASK_ID]}

snakemake \
    -s snakefile_readmissions \
    --cores "${SLURM_CPUS_PER_TASK}" \
    --rerun-incomplete \
    --config outcome="$OUTCOME" \
    --nolock 
    