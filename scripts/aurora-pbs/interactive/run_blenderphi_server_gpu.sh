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

# BlenderPhi interactive server (GPU): renders the blend file of the job
# (path in <job>/interactive/blendfile) with Cycles on ONEAPI and serves the
# BRaaS-HPC RenderEngine client. Started by the add-on in <job>/interactive;
# $1 = server port.

set +e
###############################################
ROOT_DIR=${PWD}/../

LOG_DIR=${ROOT_DIR}/log
IN_DIR=${ROOT_DIR}/in
OUT_DIR=${ROOT_DIR}/out
CACHE_DIR=${ROOT_DIR}/cache

LOG=${ROOT_DIR}/interactive/command.log
###############################################

mkdir -p ${LOG_DIR}
mkdir -p ${IN_DIR}
mkdir -p ${OUT_DIR}
mkdir -p ${CACHE_DIR}

###############################################
# A non-login shell (ssh to the node of a PBS job) may lack the module command
type module >/dev/null 2>&1 || . /etc/profile >/dev/null 2>&1
###############################################
BLENDER=~/blenderphi/blender
if [ ! -x "${BLENDER}" ]; then
  echo "ERROR: BlenderPhi not found: ${BLENDER} (install it with the add-on)" >> ${LOG}
  exit 1
fi
###############################################
# interactive/blendfile holds the path relative to the job directory (in/<file>.blend)
BLEND_FILE=`cat ${ROOT_DIR}/interactive/blendfile`
FRAME_CMD="--render-frame 1"
CYCLES_DEVICE_CMD="--cycles-device ONEAPI"
###############################################
export CYCLES_BRAAS_HPC_INTERACTIVE_MODE=1
export CYCLES_BRAAS_HPC_SERVER_PORT=${1:-8000}

echo "Using port: ${CYCLES_BRAAS_HPC_SERVER_PORT}"

# a previous server of this job may still be running
killall blender 2>/dev/null

"${BLENDER}" --factory-startup --enable-autoexec -noaudio --background ${ROOT_DIR}/${BLEND_FILE} -E CYCLES --render-output ${OUT_DIR}/###### ${FRAME_CMD} -- ${CYCLES_DEVICE_CMD} >> ${LOG} 2>&1
