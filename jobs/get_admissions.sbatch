#!/bin/bash
#
#SBATCH -p dominici-med # partition (queue)
#SBATCH -c 4 # number of cores per job in the array
#SBATCH --mem 48GB # total memory in the array
#SBATCH -t 0-02:00 # time (D-HH:MM)
#SBATCH --array=0-22
#SBATCH -o logs/slurm/get_admissions_%A_%a.out
#SBATCH -e logs/slurm/get_admissions_%A_%a.err

mkdir -p logs/slurm 

YEARS=($(seq 2000 2022))
YEAR=${YEARS[$SLURM_ARRAY_TASK_ID]}

source null 
micromamba activate nsaph_data_cms_data_prep

echo "Running year=${YEAR}"

python src/get_admissions.py \
    run.year=${YEAR}