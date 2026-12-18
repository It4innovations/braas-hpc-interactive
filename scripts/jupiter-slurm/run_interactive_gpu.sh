#!/bin/bash

# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

# (c) IT4Innovations, VSB-TUO

# Interactive job: writes the node name and the job id into <job>/interactive
# and keeps the allocation until the walltime ends. The add-on starts the
# interactive server in the job with "srun --overlap" from the login node.

set +e
###############################################
# Values from the add-on are passed literally, so expand a leading "~/" here.
work_dir="${work_dir/#\~\//${HOME}/}"
if [ ${#work_dir} -ge 1  ]; then
  cd "${work_dir}"
  mkdir -p job
  cd job

  sacct --format=JobID%20,Jobname%50,state,Submit,start,end -j ${SLURM_JOBID} | grep -v "\." > "${work_dir}.job"
fi
###############################################
ROOT_DIR=${PWD}/../

LOG_DIR=${ROOT_DIR}/log
IN_DIR=${ROOT_DIR}/in
OUT_DIR=${ROOT_DIR}/out
INTERACTIVE_DIR=${ROOT_DIR}/interactive

LOG=${LOG_DIR}/interactive.log
ERR=${LOG_DIR}/interactive.err
###############################################

mkdir -p ${LOG_DIR}
mkdir -p ${IN_DIR}
mkdir -p ${OUT_DIR}
mkdir -p ${INTERACTIVE_DIR}

###############################################
hostname -s > ${INTERACTIVE_DIR}/hostname.txt
echo "$@" > ${INTERACTIVE_DIR}/command.py
echo "${SLURM_JOBID}" > ${INTERACTIVE_DIR}/jobid.txt
# physical cores of the allocation: the add-on starts the interactive server
# with "srun --cpus-per-task=$(cat cpus.txt)" (a step gets 1 CPU by default)
TPC=$(lscpu | awk -F: '/Thread\(s\) per core/ {gsub(/ /, "", $2); print $2}')
echo $(( $(nproc) / ${TPC:-1} )) > ${INTERACTIVE_DIR}/cpus.txt
###############################################
sleep 172800
