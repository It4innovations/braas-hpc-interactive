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

# Build steps of the interactive pynari and HayStack server software, called by
# scripts/<cluster>/sw/build.sh, which sets:
#   SW_CLUSTER      cluster name (messages only)
#   SW_BACKEND      cpu  (Barney CPU/Embree backend, ANARI device "barney_cpu")
#                   cuda (Barney OptiX/CUDA backend, ANARI device "barney")
#   SW_CUDA_ARCH    CUDA architecture (cuda backend), e.g. 80 (A100), 90 (GH200)
#   SW_MODULE_USE   module directories to add (module use), may be empty
#   SW_MODULES      modules to load (also written to env.sh)
#   SW_CC, SW_CXX   C and C++ compilers
#   SW_REPOS_DIR    directory of the cluster's repos.sh (optional)
#
# usage (through scripts/<cluster>/sw/build.sh): build.sh <dir> [stage...]
#   stages   sources anari barney pynari renderengine haystack env (default: all)
#
# Repositories: ANARI_REPO/ANARI_BRANCH, BARNEY_REPO/BARNEY_BRANCH,
# PYNARI_REPO/PYNARI_BRANCH, HAYSTACK_REPO/HAYSTACK_BRANCH from the environment,
# else from repos.sh in SW_REPOS_DIR or next to this script (copy
# repos.example.sh; repos.sh is not in git). The HayStack patches are taken
# from scripts/lumi-slurm/sw/patches (PATCHES overrides the directory).

set -e
if [ $# -lt 1 ] || [ -z "${SW_BACKEND}" ]; then
  echo "usage: scripts/<cluster>/sw/build.sh <dir> [stage...]" >&2
  exit 1
fi
case "${SW_BACKEND}" in
  cpu|cuda) ;;
  *) echo "error: unknown SW_BACKEND '${SW_BACKEND}' (cpu or cuda)" >&2; exit 1 ;;
esac
if [ "${SW_BACKEND}" = "cuda" ] && [ -z "${SW_CUDA_ARCH}" ]; then
  echo "error: SW_CUDA_ARCH is not set" >&2; exit 1
fi

COMMON_DIR=$(cd "$(dirname "$0")" && pwd)
SW=$(mkdir -p "$1" && cd "$1" && pwd); shift
STAGES=${@:-sources anari barney pynari renderengine haystack env}
PATCHES=${PATCHES:-$(cd "${COMMON_DIR}/../../lumi-slurm/sw/patches" 2>/dev/null && pwd)}
J=${J:-16}

# Repositories: the environment wins over repos.sh (not in git, see repos.example.sh).
REPO_VARS="ANARI_REPO ANARI_BRANCH BARNEY_REPO BARNEY_BRANCH PYNARI_REPO PYNARI_BRANCH HAYSTACK_REPO HAYSTACK_BRANCH"
REPOS=""
for f in "${SW_REPOS_DIR:+${SW_REPOS_DIR}/repos.sh}" "${COMMON_DIR}/repos.sh"; do
  [ -n "${f}" ] && [ -f "${f}" ] && { REPOS=${f}; break; }
done
if [ -n "${REPOS}" ]; then
  for v in ${REPO_VARS}; do
    [ -n "${!v}" ] && eval "_env_${v}=\${${v}}"
  done
  . <(tr -d '\r' < "${REPOS}")   # also when the file was edited on Windows (CRLF)
  for v in ${REPO_VARS}; do
    e="_env_${v}"; [ -n "${!e}" ] && eval "${v}=\${${e}}"
  done
fi
case " ${STAGES} " in *" sources "*)
  missing=""
  for v in ${REPO_VARS}; do
    [ -z "${!v}" ] && missing="${missing} ${v}"
  done
  if [ -n "${missing}" ]; then
    echo "error: not set:${missing}" >&2
    echo "Copy scripts/common/sw/repos.example.sh to repos.sh (next to it or next to the build.sh of the cluster) and fill in the repositories, or set them in the environment." >&2
    exit 1
  fi
  if [ ! -f "${PATCHES}/hayStack-nanovdb.patch" ]; then
    echo "error: HayStack patches not found in '${PATCHES}' (set PATCHES)" >&2
    exit 1
  fi;;
esac
RENDERENGINE_REPO=${RENDERENGINE_REPO:-https://github.com/It4innovations/braas-hpc-renderengine.git}; RENDERENGINE_BRANCH=${RENDERENGINE_BRANCH:-main}

# Software environment (also written to env.sh)
type module >/dev/null 2>&1 || . /etc/profile >/dev/null 2>&1
for d in ${SW_MODULE_USE}; do module use "${d}"; done
module load ${SW_MODULES}

echo "Building the interactive software for ${SW_CLUSTER} (${SW_BACKEND}${SW_CUDA_ARCH:+, sm_${SW_CUDA_ARCH}}) in ${SW}"

P=${SW}/install
COMMON="-DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=${P} -DCMAKE_PREFIX_PATH=${P} -DCMAKE_C_COMPILER=${SW_CC:-gcc} -DCMAKE_CXX_COMPILER=${SW_CXX:-g++}"
if [ "${SW_BACKEND}" = "cuda" ]; then
  COMMON="${COMMON} -DCMAKE_CUDA_ARCHITECTURES=${SW_CUDA_ARCH}"
fi

clone() { # <dir> <repo> <branch> [submodules to skip...]
  local dir=$1 repo=$2 branch=$3; shift 3
  [ -d "${SW}/src/${dir}" ] && { echo "using existing ${SW}/src/${dir}"; return; }
  git clone -q -b "${branch}" "${repo}" "${SW}/src/${dir}"
  local skip=""; for s in "$@"; do skip="${skip} -c submodule.${s}.update=none"; done
  git -C "${SW}/src/${dir}" ${skip} submodule update -q --init --recursive
}

apply_patch() { # <patch> (applied once)
  if patch -d "${SW}/src/hayStack" -p1 -N --dry-run -s < "${PATCHES}/$1" > /dev/null 2>&1; then
    patch -d "${SW}/src/hayStack" -p1 -N < "${PATCHES}/$1"
  fi
}

for stage in ${STAGES}; do
  echo "######## ${stage} $(date)"
  case ${stage} in
  sources)
    mkdir -p "${SW}/src"
    clone ANARI-SDK "${ANARI_REPO}" "${ANARI_BRANCH}"
    if [ "${SW_BACKEND}" = "cpu" ]; then
      clone barney "${BARNEY_REPO}" "${BARNEY_BRANCH}" submodules/optix
    else
      clone barney "${BARNEY_REPO}" "${BARNEY_BRANCH}"
    fi
    clone pynari "${PYNARI_REPO}" "${PYNARI_BRANCH}"
    clone hayStack "${HAYSTACK_REPO}" "${HAYSTACK_BRANCH}" submodules/cuteeOWL
    clone braas-hpc-renderengine "${RENDERENGINE_REPO}" "${RENDERENGINE_BRANCH}" submodules/braas-hpc-gpujpeg
    # hsBlender without CUDA (CPU backend only)
    if [ "${SW_BACKEND}" = "cpu" ]; then
      apply_patch hayStack-hsBlender-cpu.patch
    fi
    # NanoVDB (nvdb://) in hayStack/hsBlender, headers from barney/3rdParty/nanovdb
    apply_patch hayStack-nanovdb.patch ;;
  anari)
    cmake -S ${SW}/src/ANARI-SDK -B ${SW}/build/anari ${COMMON} \
      -DBUILD_EXAMPLES=OFF -DBUILD_VIEWER=OFF -DBUILD_TESTING=OFF -DBUILD_CTS=OFF \
      -DBUILD_HELIDE_DEVICE=ON -DBUILD_REMOTE_DEVICE=OFF
    cmake --build ${SW}/build/anari -j ${J} && cmake --install ${SW}/build/anari ;;
  barney)
    if [ "${SW_BACKEND}" = "cpu" ]; then
      BARNEY_BACKEND="-DBARNEY_BACKEND_CPU=ON -DBARNEY_BACKEND_OPTIX=OFF -DBARNEY_BACKEND_CUDA=OFF"
    else
      # OptiX/CUDA backend (ANARI device "barney"); verify the option names with the Barney branch
      BARNEY_BACKEND="-DBARNEY_BACKEND_CPU=OFF -DBARNEY_BACKEND_OPTIX=ON"
    fi
    cmake -S ${SW}/src/barney -B ${SW}/build/barney ${COMMON} ${BARNEY_BACKEND} -DBARNEY_MPI=OFF
    cmake --build ${SW}/build/barney -j ${J} && cmake --install ${SW}/build/barney ;;
  pynari)
    cmake -S ${SW}/src/pynari -B ${SW}/build/pynari ${COMMON} -DPYNARI_ENABLE_CUDA=OFF \
      -DPython3_EXECUTABLE=$(which python3) -DPython_EXECUTABLE=$(which python3)
    cmake --build ${SW}/build/pynari -j ${J} && cmake --install ${SW}/build/pynari ;;
  renderengine)
    # no GPUJPEG / CUDA codecs (the frames are sent with the CPU codecs)
    cmake -S ${SW}/src/braas-hpc-renderengine -B ${SW}/build/renderengine ${COMMON} \
      -DWITH_CLIENT_GPUJPEG=OFF -DWITH_CLIENT_HDR_BLOCK_CODEC=OFF -DWITH_CLIENT_EPOXY=OFF -DWITH_CLIENT_LHC=OFF
    cmake --build ${SW}/build/renderengine -j ${J}
    mkdir -p ${P}/python/braas_hpc_renderengine_dll
    cp ${SW}/src/braas-hpc-renderengine/python/braas_hpc_renderengine_dll/__init__.py ${P}/python/braas_hpc_renderengine_dll/
    cp $(find ${SW}/build/renderengine -name 'libbraas_hpc_renderengine.so' | head -1) ${P}/python/braas_hpc_renderengine_dll/ ;;
  haystack)
    # hsBlender has its own copy of the RenderEngine protocol: use the sources of
    # braas-hpc-renderengine, so that it matches the BRaaS-HPC RenderEngine add-on
    cp ${SW}/src/braas-hpc-renderengine/src/renderengine_data.h ${SW}/src/braas-hpc-renderengine/src/renderengine_tcp.h \
       ${SW}/src/braas-hpc-renderengine/src/renderengine_tcp.cpp ${SW}/src/hayStack/viewer/blender/
    if [ "${SW_BACKEND}" = "cpu" ]; then
      HS_CUDA="-DHS_HAVE_CUDA=OFF"
    else
      HS_CUDA="-DHS_HAVE_CUDA=ON"
    fi
    # ANARI backend (Barney through ANARI), no Qt viewer
    cmake -S ${SW}/src/hayStack -B ${SW}/build/haystack ${COMMON} \
      ${HS_CUDA} -DHS_BARNEY=OFF -DHS_ANARI=ON -DHS_MPI=OFF -DHS_CUTEE=OFF \
      -DHS_VIEWER=OFF -DHS_BLENDER=ON -DHS_NANOVDB=ON -DWITH_CLIENT_GPUJPEG=OFF
    cmake --build ${SW}/build/haystack -j ${J} --target hsBlender
    mkdir -p ${P}/bin && cp ${SW}/build/haystack/hsBlender ${P}/bin/ ;;
  env)
    {
      echo "# Environment of the interactive servers on ${SW_CLUSTER} (written by build.sh, backend ${SW_BACKEND})"
      echo "# /etc/profile and module load do not end with 0 everywhere: without set -e here"
      echo 'case $- in *e*) _braas_hpc_errexit=1; set +e ;; *) _braas_hpc_errexit= ;; esac'
      echo "type module >/dev/null 2>&1 || . /etc/profile >/dev/null 2>&1"
      for d in ${SW_MODULE_USE}; do echo "module use ${d} >/dev/null 2>&1"; done
      echo "module load ${SW_MODULES} >/dev/null 2>&1"
      echo "export PATH=${P}/bin:\${PATH}"
      echo "export LD_LIBRARY_PATH=${P}/lib64:${P}/lib:\${LD_LIBRARY_PATH}"
      echo "export PYTHONPATH=${P}/python:${P}/lib64:\${PYTHONPATH}"
      echo '[ -z "${_braas_hpc_errexit}" ] || set -e; unset _braas_hpc_errexit'
    } > ${SW}/env.sh
    echo "written ${SW}/env.sh" ;;
  *) echo "unknown stage ${stage}"; exit 1 ;;
  esac
  echo "######## ${stage} done $(date)"
done
