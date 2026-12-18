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

"""Configuration of the interactive jobs (BRaaS-HPC-Interactive).

Extends the cluster configuration of BRaaS-HPC (braas_hpc.raas_config) with
the interactive job templates, server scripts and install commands.
"""

import bpy
import braas_hpc

##################################################################
interactive_type_items = [
    ("BLENDERPHI", "BlenderPhi", ""),

    # TODO: implement other interactive types
    ("CYCLESPHI", "CyclesPhi", ""),
    ("PYNARI", "pynari", ""),
    ("HAYSTACK", "HayStack", ""),
]

cyclesphi_type_items = [
    ("BLEND_CURRENT", "Current Blender File", ""),
    ("BLEND_REMOTE", "Remote Blender File", ""),
    ("XML_REMOTE", "Remote XML File", ""),
]
##################################################################

async def CreateJob(context, token):
        blender_job_info_new = context.scene.raas_blender_job_info_new
        job_type = blender_job_info_new.job_type

        if blender_job_info_new.cluster_type == 'BARBORA':
            if 'JOB_CPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(36, 11, 10), braas_hpc.raas_jobs.JobTaskInfo(36, 11, 18), braas_hpc.raas_jobs.JobTaskInfo(36, 11, 12), 2, 1)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(24, 12, 13), braas_hpc.raas_jobs.JobTaskInfo(24, 12, 19), braas_hpc.raas_jobs.JobTaskInfo(24, 12, 15), 2, 1)            

        elif blender_job_info_new.cluster_type == 'KAROLINA':
            if 'JOB_CPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(128, 21, 20), braas_hpc.raas_jobs.JobTaskInfo(128, 21, 28), braas_hpc.raas_jobs.JobTaskInfo(128, 21, 22), 2, 2)                
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(128, 22, 23), braas_hpc.raas_jobs.JobTaskInfo(128, 22, 29), braas_hpc.raas_jobs.JobTaskInfo(128, 22, 25), 2, 2)            

        elif blender_job_info_new.cluster_type == 'LUMI':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(128, 31, 30), braas_hpc.raas_jobs.JobTaskInfo(128, 31, 38), braas_hpc.raas_jobs.JobTaskInfo(128, 31, 32), 2, 3)                
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(128, 32, 33), braas_hpc.raas_jobs.JobTaskInfo(128, 32, 39), braas_hpc.raas_jobs.JobTaskInfo(128, 32, 35), 2, 3)            


        elif blender_job_info_new.cluster_type == 'LEONARDO':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 41, 40), braas_hpc.raas_jobs.JobTaskInfo(32, 41, 48), braas_hpc.raas_jobs.JobTaskInfo(32, 41, 42), 2, 4)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 41, 43), braas_hpc.raas_jobs.JobTaskInfo(32, 41, 49), braas_hpc.raas_jobs.JobTaskInfo(32, 41, 45), 2, 4)            

        elif blender_job_info_new.cluster_type == 'MARENOSTRUM5GPP':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 51, 50), braas_hpc.raas_jobs.JobTaskInfo(32, 51, 58), braas_hpc.raas_jobs.JobTaskInfo(32, 51, 52), 2, 5)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 51, 53), braas_hpc.raas_jobs.JobTaskInfo(32, 51, 59), braas_hpc.raas_jobs.JobTaskInfo(32, 51, 55), 2, 5)            

        elif blender_job_info_new.cluster_type == 'MARENOSTRUM5ACC':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 61, 60), braas_hpc.raas_jobs.JobTaskInfo(32, 61, 68), braas_hpc.raas_jobs.JobTaskInfo(32, 61, 62), 2, 6)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 61, 63), braas_hpc.raas_jobs.JobTaskInfo(32, 61, 69), braas_hpc.raas_jobs.JobTaskInfo(32, 61, 65), 2, 6)             

        elif blender_job_info_new.cluster_type == 'POLARIS':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(64, 71, 70), braas_hpc.raas_jobs.JobTaskInfo(64, 71, 78), braas_hpc.raas_jobs.JobTaskInfo(64, 71, 72), 2, 7)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(64, 71, 73), braas_hpc.raas_jobs.JobTaskInfo(64, 71, 79), braas_hpc.raas_jobs.JobTaskInfo(64, 71, 75), 2, 7)            

        elif blender_job_info_new.cluster_type == 'AURORA':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 81, 80), braas_hpc.raas_jobs.JobTaskInfo(32, 81, 88), braas_hpc.raas_jobs.JobTaskInfo(32, 81, 82), 2, 8)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 81, 83), braas_hpc.raas_jobs.JobTaskInfo(32, 81, 89), braas_hpc.raas_jobs.JobTaskInfo(32, 81, 85), 2, 8)            

        elif blender_job_info_new.cluster_type == 'VISTA':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(72, 91, 90), braas_hpc.raas_jobs.JobTaskInfo(72, 91, 98), braas_hpc.raas_jobs.JobTaskInfo(72, 91, 92), 2, 9)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(72, 91, 93), braas_hpc.raas_jobs.JobTaskInfo(72, 91, 99), braas_hpc.raas_jobs.JobTaskInfo(72, 91, 95), 2, 9)            


        elif blender_job_info_new.cluster_type == 'FRONTERA':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 101, 100), braas_hpc.raas_jobs.JobTaskInfo(32, 101, 108), braas_hpc.raas_jobs.JobTaskInfo(32, 101, 102), 2, 10)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 101, 103), braas_hpc.raas_jobs.JobTaskInfo(32, 101, 109), braas_hpc.raas_jobs.JobTaskInfo(32, 101, 105), 2, 10)


        elif blender_job_info_new.cluster_type == 'CS':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId 
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 111, 110), braas_hpc.raas_jobs.JobTaskInfo(32, 111, 118), braas_hpc.raas_jobs.JobTaskInfo(32, 111, 112), 2, 11)
        
            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 111, 113), braas_hpc.raas_jobs.JobTaskInfo(32, 111, 119), braas_hpc.raas_jobs.JobTaskInfo(32, 111, 115), 2, 11)

        elif blender_job_info_new.cluster_type == 'BARBORANG':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(36, 121, 120), braas_hpc.raas_jobs.JobTaskInfo(36, 121, 128), braas_hpc.raas_jobs.JobTaskInfo(36, 121, 122), 2, 12)

            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(24, 122, 123), braas_hpc.raas_jobs.JobTaskInfo(24, 122, 129), braas_hpc.raas_jobs.JobTaskInfo(24, 122, 125), 2, 12)

        elif blender_job_info_new.cluster_type == 'JUPITER':
            if 'JOB_CPU' in job_type:
                # context, token, jobNodes, clusterNodeTypeId, CommandTemplateId, ..., FileTranferMethodId, ClusterId
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 131, 130), braas_hpc.raas_jobs.JobTaskInfo(32, 131, 138), braas_hpc.raas_jobs.JobTaskInfo(32, 131, 132), 2, 13)

            elif 'JOB_GPU' in job_type:
                await braas_hpc.raas_jobs.CreateJobTask3Dep(context, token, braas_hpc.raas_jobs.JobTaskInfo(32, 131, 133), braas_hpc.raas_jobs.JobTaskInfo(32, 131, 139), braas_hpc.raas_jobs.JobTaskInfo(32, 131, 135), 2, 13)

        else:
            await braas_hpc.raas_config.CreateJob(context, token)

##################################################################
# Scripts of the interactive jobs
#
# The interactive scripts live in the braas-hpc-interactive repository on the
# cluster (preference "Scripts remote path", default ~/braas-hpc-interactive):
#   scripts/<cluster dir>/run_interactive_{cpu,gpu}.sh            - the job itself
#   scripts/<cluster dir>/interactive/run_<type>_server_{cpu,gpu}.sh - the server
##################################################################

DEFAULT_SCRIPTS_REMOTE_PATH = '~/braas-hpc-interactive'

# Command templates of the interactive jobs: 10 * ClusterId + 8 (CPU) / + 9 (GPU)
_INTERACTIVE_TEMPLATE_CPU = 8
_INTERACTIVE_TEMPLATE_GPU = 9

# cluster type -> (scripts directory, supported job types)
_INTERACTIVE_CLUSTERS = {
    'BARBORA': ('barbora-slurm', ('JOB_GPU', 'JOB_CPU')),
    'KAROLINA': ('karolina-slurm', ('JOB_GPU', 'JOB_CPU')),
    'LUMI': ('lumi-slurm', ('JOB_GPU', 'JOB_CPU')),
    'LEONARDO': ('leonardo-slurm', ('JOB_GPU',)),
    'MARENOSTRUM5GPP': ('marenostrum5gpp-slurm', ('JOB_CPU',)),
    'MARENOSTRUM5ACC': ('marenostrum5acc-slurm', ('JOB_GPU',)),
    'POLARIS': ('polaris-pbs', ('JOB_GPU',)),
    'AURORA': ('aurora-pbs', ('JOB_GPU',)),
    'VISTA': ('vista-slurm', ('JOB_GPU',)),
    'FRONTERA': ('frontera-slurm', ('JOB_GPU',)),
    'CS': ('cs-slurm', ('JOB_GPU', 'JOB_CPU')),
    'BARBORANG': ('barborang-slurm', ('JOB_GPU', 'JOB_CPU')),
    'JUPITER': ('jupiter-slurm', ('JOB_GPU',)),
}

# Clusters whose compute nodes are reached with SSH ProxyJump through the
# login node (elsewhere "srun --overlap" is used from the login node on Slurm,
# and "ssh <node>" from the login node on PBS).
_SSH_PROXY_JUMP_CLUSTERS = {'CS'}

# Slurm clusters whose interactive GPU jobs (and the server step started in
# them) request one GPU with --gres=gpu:1. BRaaS-HPC adds --gres only to its
# render templates, Karolina uses --gpus (BRaaS-HPC), MareNostrum 5 ACC gets
# --gres from BRaaS-HPC for every job, and PBS jobs get whole nodes.
_INTERACTIVE_GPU_GRES_CLUSTERS = {'BARBORA', 'LUMI', 'LEONARDO', 'BARBORANG', 'JUPITER'}

# Server scripts that are implemented: interactive type -> {cluster type: devices}
# ('*' = every cluster with interactive jobs). All other
# scripts/<cluster>/interactive/run_<type>_server_<device>.sh are placeholders
# that only exit with an error; such combinations are refused by the add-on.
# pynari and HayStack need the software built by scripts/<cluster>/sw/build.sh
# (scripts/lumi-slurm/sw/build_cpu.sh on LUMI).
_IMPLEMENTED_SERVERS = {
    'BLENDERPHI': {'*': ('cpu', 'gpu')},
    'CYCLESPHI': {},
    'HAYSTACK': {'LUMI': ('cpu',), 'LEONARDO': ('gpu',), 'JUPITER': ('gpu',), 'POLARIS': ('gpu',),
                 'AURORA': ('gpu',), 'BARBORANG': ('cpu',)},
    'PYNARI': {'LUMI': ('cpu', 'gpu'), 'LEONARDO': ('gpu',), 'JUPITER': ('gpu',), 'POLARIS': ('gpu',),
               'AURORA': ('gpu',), 'BARBORANG': ('cpu',)},
}

_INTERACTIVE_TYPE_NAMES = {key: name for key, name, _desc in interactive_type_items}


def _cluster_display_name(cluster_type):
    try:
        return braas_hpc.raas_config.Cluster_items_dict.get(cluster_type) or cluster_type
    except Exception:
        return cluster_type


class _ClusterContext:
    """Minimal stand-in for a Blender context whose (new job) cluster is
    ``cluster_type``: used to ask the BRaaS-HPC configuration functions about
    another cluster than the one selected in the scene."""

    class _Scene:
        pass

    def __init__(self, cluster_type):
        self.scene = self._Scene()
        self.scene.raas_blender_job_info_new = self._Scene()
        self.scene.raas_blender_job_info_new.cluster_type = cluster_type


def GetSchedulerOfCluster(cluster_type, functions=None):
    """Return the scheduler ('SLURM', 'PBS', ...) of a cluster type."""
    if functions is None:
        functions = braas_hpc.raas_config.RaasConfigFunctions()
    return functions.call_get_scheduler_from_context(_ClusterContext(cluster_type))


def SupportedInteractiveCombinations():
    """Return the implemented (cluster type, interactive type, device) combinations
    on the clusters where interactive commands can be started."""
    result = []
    for cluster_type, (_scripts_dir, job_types) in _INTERACTIVE_CLUSTERS.items():
        for itype, clusters in _IMPLEMENTED_SERVERS.items():
            devices = clusters.get(cluster_type, clusters.get('*', ()))
            for job_type in job_types:
                device = 'gpu' if job_type == 'JOB_GPU' else 'cpu'
                if device in devices:
                    result.append((cluster_type, itype, device))
    return result


def CheckInteractiveSupport(cluster_type, job_type, interactive_type, functions=None):
    """Return None if an interactive server of ``interactive_type`` can be started
    in a ``job_type`` job on ``cluster_type``, otherwise the reason (error message)."""
    name = _cluster_display_name(cluster_type)
    cluster = _INTERACTIVE_CLUSTERS.get(cluster_type)
    if cluster is None:
        return "Interactive jobs are not available on cluster '%s'." % name

    if GetSchedulerOfCluster(cluster_type, functions) not in ('SLURM', 'PBS'):
        return "Interactive commands are not supported with the scheduler of %s." % name

    device = 'gpu' if job_type == 'JOB_GPU' else 'cpu'
    _scripts_dir, job_types = cluster
    if job_type not in job_types:
        available = ', '.join('GPU' if t == 'JOB_GPU' else 'CPU' for t in job_types)
        return "Interactive %s jobs are not available on %s (available: %s)." % (device.upper(), name, available)

    clusters = _IMPLEMENTED_SERVERS.get(interactive_type)
    if clusters is None:
        return "Unknown interactive type '%s'." % interactive_type

    if device not in clusters.get(cluster_type, clusters.get('*', ())):
        supported = ', '.join(
            '%s %s' % (_cluster_display_name(c), d.upper())
            for c, t, d in SupportedInteractiveCombinations() if t == interactive_type)
        return ("The %s server is not implemented for %s %s jobs yet (the server script is a placeholder). "
                "Supported for %s: %s." % (
                    _INTERACTIVE_TYPE_NAMES.get(interactive_type, interactive_type), name, device.upper(),
                    _INTERACTIVE_TYPE_NAMES.get(interactive_type, interactive_type), supported or 'none'))

    return None


def GetInteractiveScriptsRemotePath(preset=None):
    """Return the remote directory of the braas-hpc-interactive scripts: the one
    of the cluster preset ``preset`` of BRaaS-HPC, else the common one (preference)."""
    try:
        from . import raas_pref
        return raas_pref.scripts_path_for_preset(preset)
    except Exception:
        return DEFAULT_SCRIPTS_REMOTE_PATH


def _preset_of_cluster(cluster_type):
    """The cluster preset of BRaaS-HPC used for a new job on ``cluster_type``:
    the selected one if it is of that cluster, else its first enabled one (None if none)."""
    pref = braas_hpc.raas_pref
    try:
        current = pref.current_preset()
    except Exception:
        current = None
    if current is not None and current.cluster_name == cluster_type:
        return current
    try:
        presets = pref.preferences().cluster_presets
    except Exception:
        return None
    for p in presets:
        if p.is_enabled and p.cluster_name == cluster_type:
            return p
    return None


def GetDAQueueScript(ClusterId, CommandTemplateId, braas_hpc_remote_path=None):
    """Return (cores, remote script path) for a cluster and command template.

    The interactive templates (x8 CPU, x9 GPU) use the scripts of this add-on,
    all other templates are resolved by BRaaS-HPC (with ``braas_hpc_remote_path``,
    the "Scripts remote path" of BRaaS-HPC).
    """
    cluster = braas_hpc.raas_config._DA_QUEUE_SCRIPT_CLUSTERS.get(ClusterId)
    template = CommandTemplateId - 10 * ClusterId
    if cluster is not None and template in (_INTERACTIVE_TEMPLATE_CPU, _INTERACTIVE_TEMPLATE_GPU):
        cpu_cores, gpu_cores, scripts_dir = cluster
        if scripts_dir not in {d for d, _job_types in _INTERACTIVE_CLUSTERS.values()}:
            # a cluster of BRaaS-HPC without interactive scripts
            return None, None
        path = GetInteractiveScriptsRemotePath(_preset_of_cluster(_cluster_type_of_id(ClusterId)))
        if template == _INTERACTIVE_TEMPLATE_CPU:
            return cpu_cores, f'{path}/scripts/{scripts_dir}/run_interactive_cpu.sh'
        return gpu_cores, f'{path}/scripts/{scripts_dir}/run_interactive_gpu.sh'

    if braas_hpc_remote_path is None:
        pref = braas_hpc.raas_pref
        if hasattr(pref, 'scripts_path_for_preset'):
            # the cluster preset may have its own scripts remote path
            braas_hpc_remote_path = pref.scripts_path_for_preset(pref.current_preset())
        else:
            braas_hpc_remote_path = pref.preferences().raas_scripts_remote_path
    return braas_hpc.raas_config.GetDAQueueScript(ClusterId, CommandTemplateId, braas_hpc_remote_path)


# Settings saved with an interactive job (job.info, see RAASINTERACTIVE_OT_submit_job)
# that are used to run commands in it.
SAVED_JOB_KEYS = ('cluster_type', 'job_type', 'job_allocation', 'job_partition', 'job_remote_dir',
                  'raas_interactive_type', 'raas_interactive_cyclesphi_type', 'raas_interactive_cyclesphi_file')


def selected_job_info(context, quiet=False):
    """Return the settings of the job selected in the job list as a dict with
    the keys SAVED_JOB_KEYS and 'saved' (True if they come from the job).

    The values come from the job info saved with the job (blender_job_info_json).
    Values missing there fall back to: the cluster from the job list, the job
    type of the scene's new job if it is on the same cluster ('JOB_CPU'
    otherwise), the interactive settings of the scene; allocation, partition
    and remote directory are then None (taken from the cluster preset).
    """
    idx = context.scene.raas_list_jobs_index

    if idx == -1:
        raise Exception('No job selected.')

    item = context.scene.raas_list_jobs[idx]

    saved = {}
    try:
        import json
        saved = json.loads(item.blender_job_info_json)
        if not isinstance(saved, dict):
            saved = {}
    except Exception:
        saved = {}

    if not saved.get('cluster_type') and not quiet:
        print('Could not read blender_job_info_json, using defaults.')

    info = {key: saved.get(key) or None for key in SAVED_JOB_KEYS}
    info['saved'] = bool(saved.get('cluster_type'))

    scene = context.scene
    new_job = getattr(scene, 'raas_blender_job_info_new', None)

    if not info['cluster_type']:
        info['cluster_type'] = getattr(item, 'ClusterName', None) or getattr(new_job, 'cluster_type', None)

    if not info['job_type']:
        same_cluster = new_job is not None and getattr(new_job, 'cluster_type', None) == info['cluster_type']
        info['job_type'] = (getattr(new_job, 'job_type', None) if same_cluster else None) or 'JOB_CPU'

    for key, prop in (('raas_interactive_type', 'raas_interactive_type'),
                      ('raas_interactive_cyclesphi_type', 'raas_interactive_cyclesphi_type'),
                      ('raas_interactive_cyclesphi_file', 'raas_interactive_cyclesphi_file')):
        if info[key] is None:
            info[key] = getattr(scene, prop, None)

    return info


def _selected_job_cluster_and_type(context):
    """Return (cluster type, job type) of the job selected in the job list
    (see selected_job_info)."""
    info = selected_job_info(context)
    return info['cluster_type'], info['job_type']


def find_job_preset_index(presets, cluster_type, job_allocation=None, job_partition=None, current_index=-1):
    """Return the index of the BRaaS-HPC cluster preset to use for a job on
    ``cluster_type``: an enabled preset of that cluster, preferably with the
    job's allocation and partition, then the currently selected one.

    Raises an exception with a clear message if there is no such preset.
    """
    candidates = [i for i, p in enumerate(presets)
                  if p.cluster_name == cluster_type and p.is_enabled]
    if not candidates:
        raise Exception("No enabled cluster preset for the cluster '%s' of the selected job: "
                        "add (or enable) one in the BRaaS-HPC preferences." % _cluster_display_name(cluster_type))

    def matches(i, partition):
        p = presets[i]
        if job_allocation and p.allocation_name.lower() != job_allocation.lower():
            return False
        if partition and job_partition and p.partition_name != job_partition:
            return False
        return True

    ordered = ([current_index] if current_index in candidates else []) + candidates
    for partition in (True, False):
        for i in ordered:
            if matches(i, partition):
                return i
    return ordered[0]


def GetDAInteractiveScript(context):
    """Return the remote path of the server script of the selected job and
    interactive type (BlenderPhi, CyclesPhi, HayStack, pynari), or None if the
    combination is not supported on the cluster.

    The interactive type is the one saved with the job (the scene's current
    type for jobs without it); see CheckInteractiveSupport for placeholders."""
    info = selected_job_info(context)
    cluster_type, job_type = info['cluster_type'], info['job_type']

    cluster = _INTERACTIVE_CLUSTERS.get(cluster_type)
    if cluster is None:
        return None

    scripts_dir, job_types = cluster
    raas_interactive_type = info['raas_interactive_type']
    if job_type not in job_types or raas_interactive_type not in ('BLENDERPHI', 'CYCLESPHI', 'HAYSTACK', 'PYNARI'):
        return None

    device = 'gpu' if job_type == 'JOB_GPU' else 'cpu'
    # the scripts directory of the job's cluster preset (as for the job's other commands)
    preset = None
    try:
        presets = braas_hpc.raas_pref.preferences().cluster_presets
        index = find_job_preset_index(presets, cluster_type, info.get('job_allocation'), info.get('job_partition'),
                                      getattr(context.scene, 'raas_cluster_presets_index', -1))
        preset = presets[index]
    except Exception:
        preset = _preset_of_cluster(cluster_type)
    path = GetInteractiveScriptsRemotePath(preset)
    return f'{path}/scripts/{scripts_dir}/interactive/run_{raas_interactive_type.lower()}_server_{device}.sh'


def GetDASupportSSHProxyJump(context):
    """Return True if the compute node of the selected job is reached with SSH ProxyJump."""
    return selected_job_info(context, quiet=True)['cluster_type'] in _SSH_PROXY_JUMP_CLUSTERS


def InteractiveGpuGres(cluster_type, job_type):
    """Return True if an interactive job of ``job_type`` on ``cluster_type``
    requests its GPU with --gres=gpu:1 (job and server step)."""
    return job_type == 'JOB_GPU' and cluster_type in _INTERACTIVE_GPU_GRES_CLUSTERS


def _cluster_type_of_id(ClusterId):
    cluster = braas_hpc.raas_config._DA_QUEUE_SCRIPT_CLUSTERS.get(ClusterId)
    if cluster is None:
        return None
    for cluster_type, (scripts_dir, _job_types) in _INTERACTIVE_CLUSTERS.items():
        if scripts_dir == cluster[2]:
            return cluster_type
    return None


def GetDAJobSpecialFlags(context, ClusterId, CommandTemplateId, pid_queue):
    """BRaaS-HPC scheduler flags, plus --gres=gpu:1 for the interactive GPU
    template (10 * ClusterId + 9) on _INTERACTIVE_GPU_GRES_CLUSTERS."""
    flags = braas_hpc.raas_config.GetDAJobSpecialFlags(context, ClusterId, CommandTemplateId, pid_queue)
    if (CommandTemplateId - 10 * ClusterId == _INTERACTIVE_TEMPLATE_GPU
            and InteractiveGpuGres(_cluster_type_of_id(ClusterId), 'JOB_GPU')
            and '--gres' not in flags):
        flags += ' --gres=gpu:1'  # fixed number of GPUs
    # LUMI-G shared nodes (small-g): 1 CPU by default, here the CPUs of one GCD
    if (CommandTemplateId - 10 * ClusterId == _INTERACTIVE_TEMPLATE_GPU
            and _cluster_type_of_id(ClusterId) == 'LUMI'
            and pid_queue in getattr(braas_hpc.raas_config, 'LUMI_SHARED_GPU_PARTITIONS', ())
            and ' -c ' not in flags):
        flags += ' -c 7'
    return flags


def GetGitAddonCommand(repository, branch, braas_hpc_interactive_remote_path=None):
    """Return the shell command that (re)clones the interactive scripts on the cluster.

    The repository is cloned into a temporary directory first, so a failed
    clone keeps the existing installation.
    """
    path = braas_hpc_interactive_remote_path or GetInteractiveScriptsRemotePath()
    if not braas_hpc.raas_connection.valid_remote_install_path(path, 'braas-hpc-interactive'):
        raise Exception("Invalid remote path %r: use e.g. ~/braas-hpc-interactive" % path)

    q = braas_hpc.raas_connection.shell_quote
    qp = braas_hpc.raas_connection.shell_quote_path
    tmp = qp(path.rstrip('/') + '.tmp')
    return (
        f'rm -rf {tmp} && '
        f'git clone -q -b {q(branch)} {q(repository)} {tmp} && '
        f'rm -rf {qp(path)} && mv {tmp} {qp(path)}'
    )


def GetBlenderPhiInstallCommand(preset, url_link):
    """Return the shell command that downloads and unpacks BlenderPhi into the home directory.

    The single top-level directory of the archive becomes ~/blenderphi (used
    by the server scripts); an existing installation is replaced only after a
    successful download.
    """
    url = braas_hpc.raas_connection.shell_quote(url_link)
    return (
        'cd ~/ && rm -rf blenderphi.tmp && mkdir blenderphi.tmp && '
        f'wget -q -O blenderphi.tmp/blenderphi.tar.xz {url} && '
        'tar -xf blenderphi.tmp/blenderphi.tar.xz -C blenderphi.tmp && rm -f blenderphi.tmp/blenderphi.tar.xz && '
        'rm -rf blenderphi && mv blenderphi.tmp/* blenderphi && rmdir blenderphi.tmp'
    )


class RaasInteractiveConfigFunctions(braas_hpc.raas_config.RaasConfigFunctions):
    """Configuration functions of BRaaS-HPC extended for interactive jobs.

    An instance replaces ``scene.raas_config_functions`` while this add-on is
    enabled: the queue scripts and job creation are overridden, the other
    functions and all ``call_*`` methods come from BRaaS-HPC.
    """

    def __init__(self):
        super().__init__()

        # Overrides of BRaaS-HPC functions
        self.get_da_queue_script = GetDAQueueScript
        self.get_special_job_flags = GetDAJobSpecialFlags

        # Interactive jobs
        self.get_da_interactive_script = GetDAInteractiveScript
        self.get_da_support_ssh_proxy_jump = GetDASupportSSHProxyJump
        self.create_job_interactive = CreateJob
        self.get_git_addon_command_interactive = GetGitAddonCommand
        self.get_blenderphi_install_command = GetBlenderPhiInstallCommand
        self.check_interactive_support = CheckInteractiveSupport

    def call_check_interactive_support(self, cluster_type, job_type, interactive_type):
        """Returns None if the interactive server can be started, otherwise the reason"""
        return self.check_interactive_support(cluster_type, job_type, interactive_type, self)

    async def call_create_job_interactive(self, context, token):
        """Creates an interactive job with the given context and token"""
        return await self.create_job_interactive(context, token)

    def call_get_git_addon_command_interactive(self, repository, branch, remote_path=None):
        """Gets the command installing the interactive scripts (into remote_path,
        default: the common scripts remote path)"""
        return self.get_git_addon_command_interactive(repository, branch, remote_path)

    def call_get_blenderphi_install_command(self, preset, url_link):
        """Gets the BlenderPhi install command"""
        return self.get_blenderphi_install_command(preset, url_link)

    def call_get_da_interactive_script(self, context):
        """Gets the server script of the selected interactive job"""
        return self.get_da_interactive_script(context)

    def call_get_da_support_ssh_proxy_jump(self, context):
        """Returns True if the compute node is reached with SSH ProxyJump"""
        return self.get_da_support_ssh_proxy_jump(context)
