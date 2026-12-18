#!/bin/bash
#
#SBATCH -p dominici-large # partition (queue)
#SBATCH -c 8 # number of cores per job in the array
#SBATCH --mem 96GB # total memory in the array
#SBATCH -t 0-02:00 # time (D-HH:MM)
#SBATCH --job-name=exclude_readmission
#SBATCH --output=logs/slurm/exclude_readmission_%j.out
#SBATCH --error=logs/slurm/exculde_readmission_%j.err

mkdir -p logs/slurm 

#activate environment 
source null 
micromamba activate nsaph_data_cms_data_prep

echo "Running cross-year readmission exclusion"

python src/exclude_readmissions.py