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

# Builds the software of the interactive CPU servers on LUMI-C (pynari and
# HayStack with the Barney CPU/Embree renderer):
#   ANARI-SDK -> Barney (CPU backend, ANARI device "barney_cpu")
#             -> pynari (Python module)
#             -> BRaaS-HPC RenderEngine (CPU, Python module braas_hpc_renderengine_dll)
#             -> HayStack hsBlender (ANARI backend; the BRaaS-HPC server)
# and writes <dir>/env.sh, which the server scripts in ../interactive source.
#
# usage: build_cpu.sh <dir> [stage...]
#   <dir>    install directory, e.g. /scratch/<project>/<user>/braas-hpc-interactive-sw
#            (the server scripts find it as $BRAAS_HPC_INTERACTIVE_SW, as
#            braas-hpc-interactive-sw next to the scripts installation, or as
#            ~/braas-hpc-interactive-sw)
#   stages   sources anari barney pynari renderengine haystack env (default: all)
#
# The sources are cloned into <dir>/src unless they already exist there. The
# ANARI-SDK, Barney, pynari and HayStack repositories (with the BRaaS-HPC
# changes) and their branches are set in repos.sh next to this script (copy
# repos.example.sh) or in the environment: ANARI_REPO/ANARI_BRANCH,
# BARNEY_REPO/BARNEY_BRANCH, PYNARI_REPO/PYNARI_BRANCH, HAYSTACK_REPO/HAYSTACK_BRANCH.
# Run it on a login node (about 10 minutes with J=16 parallel jobs).

set -e
if [ $# -lt 1 ]; then
  sed -n '/^# Builds/,/^$/p' "$0"; exit 1
fi
SW=$(mkdir -p "$1" && cd "$1" && pwd); shift
STAGES=${@:-sources anari barney pynari renderengine haystack env}
PATCHES=$(cd "$(dirname "$0")" && pwd)/patches
J=${J:-16}

# Repositories: the environment wins over repos.sh (not in git, see repos.example.sh).
REPOS=$(cd "$(dirname "$0")" && pwd)/repos.sh
if [ -f "${REPOS}" ]; then
  for v in ANARI_REPO ANARI_BRANCH BARNEY_REPO BARNEY_BRANCH PYNARI_REPO PYNARI_BRANCH HAYSTACK_REPO HAYSTACK_BRANCH; do
    [ -n "${!v}" ] && eval "_env_${v}=\${${v}}"
  done
  . <(tr -d '\r' < "${REPOS}")   # also when the file was edited on Windows (CRLF)
  for v in ANARI_REPO ANARI_BRANCH BARNEY_REPO BARNEY_BRANCH PYNARI_REPO PYNARI_BRANCH HAYSTACK_REPO HAYSTACK_BRANCH; do
    e="_env_${v}"; [ -n "${!e}" ] && eval "${v}=\${${e}}"
  done
fi
case " ${STAGES} " in *" sources "*)
  missing=""
  for v in ANARI_REPO ANARI_BRANCH BARNEY_REPO BARNEY_BRANCH PYNARI_REPO PYNARI_BRANCH HAYSTACK_REPO HAYSTACK_BRANCH; do
    [ -z "${!v}" ] && missing="${missing} ${v}"
  done
  if [ -n "${missing}" ]; then
    echo "error: not set:${missing}" >&2
    echo "Copy repos.example.sh to repos.sh next to this script and fill in the repositories, or set them in the environment." >&2
    exit 1
  fi;;
esac
RENDERENGINE_REPO=${RENDERENGINE_REPO:-https://github.com/It4innovations/braas-hpc-renderengine.git}; RENDERENGINE_BRANCH=${RENDERENGINE_BRANCH:-main}

# Software environment (also written to env.sh)
MODULES="LUMI/25.03 partition/C PrgEnv-gnu/8.6.0 cray-python/3.11.7 buildtools/25.03"
module load ${MODULES}

P=${SW}/install
COMMON="-DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=${P} -DCMAKE_PREFIX_PATH=${P} -DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++"

clone() { # <dir> <repo> <branch> [submodules to skip...]
  local dir=$1 repo=$2 branch=$3; shift 3
  [ -d "${SW}/src/${dir}" ] && { echo "using existing ${SW}/src/${dir}"; return; }
  git clone -q -b "${branch}" "${repo}" "${SW}/src/${dir}"
  local skip=""; for s in "$@"; do skip="${skip} -c submodule.${s}.update=none"; done
  git -C "${SW}/src/${dir}" ${skip} submodule update -q --init --recursive
}

for stage in ${STAGES}; do
  echo "######## ${stage} $(date)"
  case ${stage} in
  sources)
    mkdir -p "${SW}/src"
    clone ANARI-SDK "${ANARI_REPO}" "${ANARI_BRANCH}"
    clone barney "${BARNEY_REPO}" "${BARNEY_BRANCH}" submodules/optix
    clone pynari "${PYNARI_REPO}" "${PYNARI_BRANCH}"
    clone hayStack "${HAYSTACK_REPO}" "${HAYSTACK_BRANCH}" submodules/cuteeOWL
    clone braas-hpc-renderengine "${RENDERENGINE_REPO}" "${RENDERENGINE_BRANCH}" submodules/braas-hpc-gpujpeg
    # hsBlender without CUDA (applied once)
    if patch -d "${SW}/src/hayStack" -p1 -N --dry-run -s < "${PATCHES}/hayStack-hsBlender-cpu.patch" > /dev/null 2>&1; then
      patch -d "${SW}/src/hayStack" -p1 -N < "${PATCHES}/hayStack-hsBlender-cpu.patch"
    fi
    # NanoVDB (nvdb://) in hayStack/hsBlender, headers from barney/3rdParty/nanovdb (applied once)
    if patch -d "${SW}/src/hayStack" -p1 -N --dry-run -s < "${PATCHES}/hayStack-nanovdb.patch" > /dev/null 2>&1; then
      patch -d "${SW}/src/hayStack" -p1 -N < "${PATCHES}/hayStack-nanovdb.patch"
    fi ;;
  anari)
    cmake -S ${SW}/src/ANARI-SDK -B ${SW}/build/anari ${COMMON} \
      -DBUILD_EXAMPLES=OFF -DBUILD_VIEWER=OFF -DBUILD_TESTING=OFF -DBUILD_CTS=OFF \
      -DBUILD_HELIDE_DEVICE=ON -DBUILD_REMOTE_DEVICE=OFF
    cmake --build ${SW}/build/anari -j ${J} && cmake --install ${SW}/build/anari ;;
  barney)
    cmake -S ${SW}/src/barney -B ${SW}/build/barney ${COMMON} \
      -DBARNEY_BACKEND_CPU=ON -DBARNEY_BACKEND_OPTIX=OFF -DBARNEY_BACKEND_CUDA=OFF -DBARNEY_MPI=OFF
    cmake --build ${SW}/build/barney -j ${J} && cmake --install ${SW}/build/barney ;;
  pynari)
    cmake -S ${SW}/src/pynari -B ${SW}/build/pynari ${COMMON} -DPYNARI_ENABLE_CUDA=OFF \
      -DPython3_EXECUTABLE=$(which python3) -DPython_EXECUTABLE=$(which python3)
    cmake --build ${SW}/build/pynari -j ${J} && cmake --install ${SW}/build/pynari ;;
  renderengine)
    # CPU only: no GPUJPEG / CUDA codecs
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
    # ANARI backend (Barney through ANARI), no CUDA, no Qt viewer
    cmake -S ${SW}/src/hayStack -B ${SW}/build/haystack ${COMMON} \
      -DHS_HAVE_CUDA=OFF -DHS_BARNEY=OFF -DHS_ANARI=ON -DHS_MPI=OFF -DHS_CUTEE=OFF \
      -DHS_VIEWER=OFF -DHS_BLENDER=ON -DHS_NANOVDB=ON -DWITH_CLIENT_GPUJPEG=OFF
    cmake --build ${SW}/build/haystack -j ${J} --target hsBlender
    mkdir -p ${P}/bin && cp ${SW}/build/haystack/hsBlender ${P}/bin/ ;;
  env)
    cat > ${SW}/env.sh <<ENV
# Environment of the interactive CPU servers (written by build_cpu.sh)
# module load does not end with 0 everywhere: without set -e here
case \$- in *e*) _braas_hpc_errexit=1; set +e ;; *) _braas_hpc_errexit= ;; esac
module load ${MODULES} >/dev/null 2>&1
export PATH=${P}/bin:\${PATH}
export LD_LIBRARY_PATH=${P}/lib64:${P}/lib:\${LD_LIBRARY_PATH}
export PYTHONPATH=${P}/python:${P}/lib64:\${PYTHONPATH}
[ -z "\${_braas_hpc_errexit}" ] || set -e; unset _braas_hpc_errexit
ENV
    echo "written ${SW}/env.sh" ;;
  *) echo "unknown stage ${stage}"; exit 1 ;;
  esac
  echo "######## ${stage} done $(date)"
done
