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

# Builds the software of the interactive pynari and HayStack servers on
# Polaris (x86_64, NVIDIA A100 (sm_80), Barney OptiX/CUDA renderer):
#   ANARI-SDK -> Barney (ANARI device "barney")
#             -> pynari (Python module)
#             -> BRaaS-HPC RenderEngine (Python module braas_hpc_renderengine_dll)
#             -> HayStack hsBlender (ANARI backend; the BRaaS-HPC server)
# and writes <dir>/env.sh, which the server scripts in ../interactive source.
#
# usage: build.sh <dir> [stage...]
#   <dir>    install directory, e.g. ~/braas-hpc-interactive-sw (the server
#            scripts find it as $BRAAS_HPC_INTERACTIVE_SW, as
#            braas-hpc-interactive-sw next to the scripts installation, or as
#            ~/braas-hpc-interactive-sw)
#   stages   sources anari barney pynari renderengine haystack env (default: all)
#
# The repositories of ANARI-SDK, Barney, pynari and HayStack (with the BRaaS-HPC
# changes) and their branches are set in repos.sh next to this script or in
# scripts/common/sw/repos.sh (copy scripts/common/sw/repos.example.sh; repos.sh
# is not in git), or in the environment (which wins).
# Run it on a login node of Polaris. The build steps are in
# scripts/common/sw/build_common.sh.

set -e
if [ $# -lt 1 ]; then
  sed -n '/^# Builds/,/^$/p' "$0"; exit 1
fi
export SW_CLUSTER=Polaris
export SW_BACKEND=cuda                 # Barney OptiX/CUDA backend
export SW_CUDA_ARCH=80
export SW_MODULE_USE="/soft/modulefiles"   # verify on Polaris
export SW_MODULES="PrgEnv-gnu cudatoolkit-standalone cmake cray-python"   # verify on Polaris
export SW_CC=gcc SW_CXX=g++
export SW_REPOS_DIR=$(cd "$(dirname "$0")" && pwd)
exec bash "$(cd "$(dirname "$0")/../../common/sw" && pwd)/build_common.sh" "$@"
