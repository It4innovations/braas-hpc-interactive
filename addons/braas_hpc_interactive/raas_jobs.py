# ##### BEGIN GPL LICENSE BLOCK #####
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 3
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ##### END GPL LICENSE BLOCK #####

# (c) IT4Innovations, VSB-TUO

import functools
import logging
import tempfile
import os
from pathlib import Path, PurePath
import typing
import json

################################
import time
################################

import bpy
from bpy.types import AddonPreferences, Operator, WindowManager, Scene, PropertyGroup, Panel
from bpy.props import StringProperty, EnumProperty, PointerProperty, BoolProperty, IntProperty

from bpy.types import Header, Menu

import pathlib
import re

import time

################################

from . import raas_pref
from . import raas_config
from . import raas_connection

import braas_hpc

################################
log = logging.getLogger(__name__)
################################

# Node names and job ids read from the job files are checked before they are
# used in a command or as an SSH target.
_NODE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]*$')
_JOBID_RE = re.compile(r'^[0-9]+(_[0-9]+)?$')                                 # Slurm: 123 or 123_4
_PBS_JOBID_RE = re.compile(r'^[0-9]+(\[[0-9]*\])?(\.[A-Za-z0-9][A-Za-z0-9.-]*)?$')  # PBS: 123.server[.domain], 123[].server

# Port of the interactive server when the BRaaS-HPC RenderEngine add-on (its Server panel Port) is not
# available; the same default as that add-on.
DEFAULT_SERVER_PORT = 8000


def _interactive_job_files(context, jobid_re):
    """Return (item, job, node, jobid, server_port, base, script) of the job
    selected in the job list.

    The node name and the job id are written by the job into
    <job>/interactive/hostname.txt and jobid.txt (downloaded before). The
    cluster, job type, partition and interactive type are those saved with
    the selected job (see raas_config.selected_job_info). ``base`` (the
    remote interactive directory of the job) and ``script`` (the server
    script) are quoted for the shell (a leading ~/ stays unquoted).
    """
    idx = context.scene.raas_list_jobs_index

    if idx == -1:
        raise Exception('No job selected.')

    item = context.scene.raas_list_jobs[idx]
    job = raas_config.selected_job_info(context, quiet=True)

    local_storage_interactive = braas_hpc.raas_connection.get_job_local_storage(item.Name) / 'interactive'
    # Read hostname from file
    hostname_file = local_storage_interactive / 'hostname.txt'
    if not hostname_file.exists():
        raise Exception('The job has not written its node name yet (%s is missing): '
                        'wait until the job is running and try again.' % hostname_file.name)
    with open(hostname_file, 'r') as f:
        hostname = f.read().strip()
    node = hostname.split('.')[0]  # Get just the node name
    if not _NODE_RE.match(node):
        raise Exception('Invalid node name in %s: %r' % (hostname_file, hostname))

    jobid_file = local_storage_interactive / 'jobid.txt'
    if not jobid_file.exists():
        raise Exception('The job has not written its job id yet (%s is missing): '
                        'wait until the job is running and try again.' % jobid_file.name)
    with open(jobid_file, 'r') as f:
        jobid = f.read().strip()
    if not jobid_re.match(jobid):
        raise Exception('Invalid job id in %s: %r' % (jobid_file, jobid))

    remote_storage_interactive = str(braas_hpc.raas_connection.convert_path_to_linux(item.Name))
    sharedBasepath = f'{braas_hpc.raas_connection.get_direct_access_remote_storage(context)}/{remote_storage_interactive}/interactive'

    da_interactive_script = context.scene.raas_config_functions.call_get_da_interactive_script(context)
    if not da_interactive_script:
        raise Exception('The interactive type is not supported for this cluster and job type.')

    server_port = DEFAULT_SERVER_PORT
    try:
        server_port = int(context.scene.braas_hpc_renderengine.server_settings.braas_hpc_renderengine_port)
    except Exception:
        pass

    # Paths are quoted (a leading ~/ stays unquoted so that it is expanded)
    base = braas_hpc.raas_connection.shell_quote_path(sharedBasepath)
    script = braas_hpc.raas_connection.shell_quote_path(da_interactive_script)

    return item, job, node, jobid, server_port, base, script


def CmdCreatePBSJob(context):
    """Return (cmd, node, jobid, server_port) to start the interactive server
    in the running PBS job (Polaris, Aurora) selected in the job list.

    PBS has no "srun --overlap": the command runs on the login node and starts
    the server on the (first) node of the job with ssh, which PBS allows for
    the nodes of the user's running jobs. The add-on then forwards the local
    port through the login node to <node>:<port>.
    """
    item, job, node, jobid, server_port, base, script = _interactive_job_files(context, _PBS_JOBID_RE)

    # The command on the node; quoted once more for the ssh of the login node
    # (the remote shell expands a leading ~/ of the paths).
    node_cmd = f"cd {base} && {script} {server_port}"
    cmd = (f"cd {base} && ssh -T -o BatchMode=yes -o StrictHostKeyChecking=accept-new {node} "
           f"{braas_hpc.raas_connection.shell_quote(node_cmd)}")

    print(cmd)
    return cmd, node, jobid, server_port

def CmdCreateSLURMJob(context):
    """Return (cmd, node, jobid, server_port) to start the interactive server
    in the running Slurm job selected in the job list (see _interactive_job_files)."""
    item, job, node, jobid, server_port, base, script = _interactive_job_files(context, _JOBID_RE)

    # Partition of the job (the one saved with it, else the scene's new job)
    pid_queue = job.get('job_partition')
    if not pid_queue:
        pid_name, pid_queue, pid_dir = context.scene.raas_config_functions.call_get_current_pid_info(context, braas_hpc.raas_pref.preferences())

    # The server step gets the GPU of the job (requested by the job with --gres,
    # see raas_config.GetDAJobSpecialFlags; Karolina: --gpus from BRaaS-HPC).
    custom_flags = ''
    if ('gpu' in (pid_queue or '') and job['cluster_type'] == 'KAROLINA') or \
            raas_config.InteractiveGpuGres(job['cluster_type'], job['job_type']):
        custom_flags += '--gres=gpu:1'  # fixed number of GPUs

    if context.scene.raas_config_functions.call_get_da_support_ssh_proxy_jump(context):
        # Started directly on the compute node (SSH ProxyJump)
        cmd = f"cd {base} && {script} {server_port}"
    else:
        # Started from the login node in the allocation of the job. A job step gets
        # one CPU by default: the job script may write the number of cores of the
        # allocation into interactive/cpus.txt, otherwise 1 is used.
        cpus = "$(cat cpus.txt 2>/dev/null || echo 1)"
        cmd = f"cd {base} && srun --overlap -n 1 --cpus-per-task={cpus} --jobid={jobid} {custom_flags} {script} {server_port}"

    print(cmd)
    return cmd, node, jobid, server_port

def CmdCreateJob(context):
    """Return (cmd, node, jobid, server_port) starting the interactive server in
    the selected job; raises an exception with the reason if the server
    cannot be started (placeholder server script, ...)."""
    functions = context.scene.raas_config_functions
    job = raas_config.selected_job_info(context, quiet=True)

    # The scheduler of the job's cluster (not of the scene's current preset)
    scheduler = raas_config.GetSchedulerOfCluster(job['cluster_type'], functions)

    reason = raas_config.CheckInteractiveSupport(job['cluster_type'], job['job_type'], job['raas_interactive_type'], functions)
    if reason:
        raise Exception(reason)

    if scheduler == 'SLURM':
        return CmdCreateSLURMJob(context)
    elif scheduler == 'PBS':
        return CmdCreatePBSJob(context)
    else:
        raise ValueError("Unknown scheduler type: {}".format(scheduler))

################################
