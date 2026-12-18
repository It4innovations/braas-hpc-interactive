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
import asyncio
import atexit
import contextlib
import shutil
import textwrap

################################
import time
################################

import bpy
from bpy.types import AddonPreferences, Operator, WindowManager, Scene, PropertyGroup, Panel
from bpy.props import StringProperty, EnumProperty, PointerProperty, BoolProperty, IntProperty

from bpy.types import Header, Menu

from . import raas_pref
from . import raas_config
from . import raas_connection
from . import raas_jobs

import braas_hpc

log = logging.getLogger(__name__)

################################
# class RAASINTERACTIVE_PT_simplify(braas_hpc.raas_render.RAAS_PT_simplify, Panel):
#     bl_label = "BRaaS-HPC-Interactive"
#     bl_options = {'DEFAULT_CLOSED'}

# Settings of the scene's new job that are replaced by those of the selected
# job while a command runs in it (see _job_cluster_scope)
_JOB_SCOPE_KEYS = ('cluster_type', 'job_type', 'job_allocation', 'job_partition', 'job_remote_dir')

# AsyncSSH with a one-time code at login (2FA, one-time passcode): the open
# BRaaS-HPC AsyncSSH connection belongs to the BRaaS-HPC event loop, which runs
# only while a BRaaS-HPC operation runs (driven by a UI timer) and is replaced
# when a file is loaded, so a port forwarding on it would stall between
# operations; a second connection would need a new code.
_ASYNCSSH_2FA_REASON = ("Interactive sessions with AsyncSSH are not possible on clusters that need a one-time code "
                        "at login (2FA, one-time passcode): select 'Paramiko' as SSH library of the cluster preset "
                        "(it uses the open BRaaS-HPC connection).")

# The system ssh in batch mode (2FA) could not log in
_SYSTEM_SSH_2FA_HINT = ("the cluster needs a one-time code at login (2FA, one-time passcode), which the system ssh "
                        "cannot ask for: select 'Paramiko' as SSH library of the cluster preset (it uses the open "
                        "BRaaS-HPC connection), or open a shared OpenSSH connection first (ControlMaster, not "
                        "available in Windows OpenSSH).")


class _Proxy:
    """Attribute proxy: ``overrides`` first, then the wrapped object
    (attributes are set on the wrapped object)."""

    def __init__(self, wrapped, overrides):
        object.__setattr__(self, '_wrapped', wrapped)
        object.__setattr__(self, '_overrides', overrides)

    def __getattr__(self, name):
        overrides = object.__getattribute__(self, '_overrides')
        if name in overrides:
            return overrides[name]
        return getattr(object.__getattribute__(self, '_wrapped'), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, '_wrapped'), name, value)


@contextlib.contextmanager
def _job_cluster_scope(context, job):
    """Use the cluster of the selected job (not the scene's current preset)
    while running a command in it.

    Yields (cluster preset, job context). The job context is a proxy of
    ``context`` whose ``scene.raas_blender_job_info_new`` has the cluster,
    job type, allocation, partition and remote directory of the job (saved
    with it, else from the preset); it is passed to the BRaaS-HPC functions
    (server, scheduler, remote paths, file transfer). The scene's
    ``raas_cluster_presets_index`` (used by BRaaS-HPC for the credentials of
    file transfers) is switched to the job's preset and restored afterwards;
    the scene's new-job settings are not touched (changing their cluster
    would clear the job list). Raises an exception if the job's cluster has
    no enabled preset.
    """
    scene = context.scene
    prefs = braas_hpc.raas_pref.preferences()

    saved_index = scene.raas_cluster_presets_index
    index = raas_config.find_job_preset_index(
        prefs.cluster_presets, job['cluster_type'], job.get('job_allocation'), job.get('job_partition'), saved_index)
    preset = prefs.cluster_presets[index]

    # what update_job_info_preset() would set for the preset, then the job's saved values
    job_info = {
        'cluster_type': preset.cluster_name,
        'job_type': preset.job_type,
        'job_allocation': preset.allocation_name,
        'job_partition': preset.partition_name,
        'job_remote_dir': preset.working_dir,
    }
    if job.get('saved'):
        job_info.update({key: job[key] for key in _JOB_SCOPE_KEYS if job.get(key)})

    job_scene = _Proxy(scene, {
        'raas_blender_job_info_new': _Proxy(scene.raas_blender_job_info_new, job_info),
        'raas_cluster_presets_index': index,
    })
    job_context = _Proxy(context, {'scene': job_scene})

    try:
        if index != saved_index:
            print("[BRaaS-HPC-Interactive] Using the cluster preset %d (%s) of the selected job" % (index, job['cluster_type']))
            scene.raas_cluster_presets_index = index
        yield preset, job_context
    finally:
        if scene.raas_cluster_presets_index != saved_index:
            scene.raas_cluster_presets_index = saved_index


def _report_error(operator, context, message):
    operator.report({'ERROR'}, message)
    context.window_manager.raas_status = "ERROR"
    context.window_manager.raas_status_txt = "There is an error! Check Info Editor!"


##################################################################################
class RAASINTERACTIVE_OT_run_interactive_command(
                        braas_hpc.async_loop.AsyncModalOperatorMixin,
                        braas_hpc.raas_render.AuthenticatedRaasOperatorMixin,                         
                        Operator):
    """Start the interactive server in the selected job and forward its port"""
    bl_idname = 'raas_interactive.run_interactive_command'
    bl_label = 'Run Interactive Command'

    log = logging.getLogger('%s.RAASINTERACTIVE_OT_run_interactive_command' % __name__)

    async def async_execute(self, context):  
        try:
            if not await self.authenticate(context):
                self.quit()
                return

            idx = context.scene.raas_list_jobs_index

            if idx == -1:
                _report_error(self, context, 'No job selected.')
                self.quit()
                return

            item = context.scene.raas_list_jobs[idx]
            functions = context.scene.raas_config_functions

            # Everything below uses the settings saved with the selected job
            # (cluster, job type, interactive type), not the scene's current ones.
            job = raas_config.selected_job_info(context)
            raas_interactive_type = job['raas_interactive_type']
            cyclesphi_type = job['raas_interactive_cyclesphi_type']
            cyclesphi_file = job['raas_interactive_cyclesphi_file'] or ''

            reason = functions.call_check_interactive_support(job['cluster_type'], job['job_type'], raas_interactive_type)
            if reason:
                _report_error(self, context, reason)
                self.quit()
                return

            session = context.scene.raas_interactive_session
            session.close_all()

            with _job_cluster_scope(context, job) as (preset, jctx):
                # jctx: the context with the cluster settings of the job (for BRaaS-HPC)
                if preset.raas_ssh_library == 'ASYNCSSH' and braas_hpc.raas_connection._preset_credentials(preset)[5]:
                    raise Exception(_ASYNCSSH_2FA_REASON)

                ##########################Download#####################################
                fileTransfer = await braas_hpc.raas_connection.start_transfer_files(jctx, item.Id, self.token)

                remote_storage_interactive = braas_hpc.raas_connection.convert_path_to_linux(item.Name) + '/interactive'
                local_storage_interactive = braas_hpc.raas_connection.get_job_local_storage(item.Name)

                await braas_hpc.raas_connection.transfer_files_from_cluster(jctx, fileTransfer, remote_storage_interactive, str(local_storage_interactive), item.Id, self.token)
                ###############################################################

                cyclesphi_remote = raas_interactive_type == 'CYCLESPHI' and cyclesphi_type in ('XML_REMOTE', 'BLEND_REMOTE')

                # pynari: the generated Python script is run as command.py;
                # HayStack: the generated command line is run as command.sh
                if raas_interactive_type in ('PYNARI', 'HAYSTACK'):
                    command_file_name = 'command.py' if raas_interactive_type == 'PYNARI' else 'command.sh'

                    if context.scene.raas_interactive_command is None:
                        raise Exception('Select the text block with the interactive command (generated by the composer).')

                    remote_storage_interactive = str(braas_hpc.raas_connection.convert_path_to_linux(item.Name))
                    local_storage_interactive = braas_hpc.raas_connection.get_job_local_storage(item.Name) / 'interactive'

                    # LF line endings on the cluster (bash fails on CR, e.g. text pasted from Windows)
                    text_content = context.scene.raas_interactive_command.as_string().replace('\r\n', '\n').replace('\r', '\n')

                    self.report({'INFO'}, f'Writing command \"{context.scene.raas_interactive_command.name}\" to \"{local_storage_interactive}/{command_file_name}\".')

                    # Write to file
                    file_path = str(local_storage_interactive / command_file_name)
                    with open(file_path, 'w', encoding='utf-8', newline='\n') as f:
                        f.write(text_content.rstrip() + '\n')

                    await braas_hpc.raas_connection.transfer_files_to_cluster(jctx, fileTransfer, str(local_storage_interactive), remote_storage_interactive, item.Id, self.token)
                    await braas_hpc.raas_connection.end_transfer_files(jctx, fileTransfer, item.Id, self.token)

                elif cyclesphi_remote:
                    remote_storage_interactive = str(braas_hpc.raas_connection.convert_path_to_linux(item.Name))
                    local_storage_interactive = braas_hpc.raas_connection.get_job_local_storage(item.Name) / 'interactive'

                    # Write to file
                    file_path_interactive = str(local_storage_interactive / 'blendfile')
                    with open(file_path_interactive, 'w', encoding='utf-8', newline='\n') as f:
                        f.write(f'{cyclesphi_file}')

                    await braas_hpc.raas_connection.transfer_files_to_cluster(jctx, fileTransfer, str(local_storage_interactive), remote_storage_interactive, item.Id, self.token)
                    await braas_hpc.raas_connection.end_transfer_files(jctx, fileTransfer, item.Id, self.token)

                else:
                    await braas_hpc.raas_connection.end_transfer_files(jctx, fileTransfer, item.Id, self.token)

                # Login node of the job's cluster
                serverHostname = functions.call_get_da_server(jctx)

                cmd, node, jobid, server_port = raas_jobs.CmdCreateJob(jctx)

                if not cmd or not node:
                    raise Exception('No command / node for the selected job on %s.' % job['cluster_type'])

                if cyclesphi_remote:
                    # the remote file name is passed as one (quoted) argument
                    cmd = cmd + ' ' + braas_hpc.raas_connection.shell_quote_path(cyclesphi_file)

                # Credentials of the job's cluster preset, with the BRaaS-HPC rules:
                # clusters with a forced one-time code (JUPITER TOTP) or a one-time
                # passcode as password (Polaris/Aurora MobilePASS+) count as 2FA.
                (username, key_file, preset_key_password, preset_password,
                 use_password, use_2fa) = braas_hpc.raas_connection._preset_credentials(preset)
                # Secrets are kept in memory only; fall back to those entered in the
                # BRaaS-HPC password dialog for this server.
                password, key_password = braas_hpc.raas_connection.session_secrets(
                    serverHostname, preset_password, preset_key_password)
                if not use_password:
                    password = None
                ssh_library = preset.raas_ssh_library

                # With 2FA every new login needs a new code, so the tunnel never
                # opens a second login:
                # - Paramiko runs the command and the forwarding over the open
                #   BRaaS-HPC connection;
                # - AsyncSSH is refused (see _ASYNCSSH_2FA_REASON);
                # - the system ssh runs in batch mode and fails at once (it cannot
                #   ask for the code), unless a shared OpenSSH connection is open.
                login_client = None
                extra_ssh_opts = None
                if use_2fa:
                    if ssh_library == 'ASYNCSSH':
                        raise Exception(_ASYNCSSH_2FA_REASON)
                    elif ssh_library == 'PARAMIKO':
                        raas_session = context.scene.raas_session
                        if not raas_session.is_alive(serverHostname, 'PARAMIKO'):
                            raise Exception('No open SSH connection to %s: the login needs a one-time code, '
                                            'log in with BRaaS-HPC first (e.g. refresh the job list) and repeat.' % serverHostname)
                        login_client = raas_session.paramiko_get_ssh(serverHostname)
                    else:
                        extra_ssh_opts = braas_hpc.raas_connection._system_ssh_options(True)

                proxy_jump = functions.call_get_da_support_ssh_proxy_jump(jctx)

            # When proxy jump is enabled:
            # - serverHostname is the jump/frontend host
            # - node is the destination compute node, the server port is forwarded
            #   to its localhost
            # When proxy jump is disabled:
            # - serverHostname is the direct destination (the command starts the
            #   server with srun on Slurm, with ssh <node> on PBS), the port is
            #   forwarded to the compute node
            local_port = server_port
            remote_port = server_port

            # Wait a moment for a previous session to release the local port
            for _attempt in range(8):
                if not session.is_local_port_in_use(local_port):
                    break
                await asyncio.sleep(0.25)
            else:
                raise Exception(f'Local port {local_port} is already in use (another interactive session or program): '
                                f'close it or change the server port (BRaaS-HPC RenderEngine).')

            if proxy_jump:
                session.create_ssh_command_jump(
                    key_file, key_password, password, serverHostname, node,
                    "localhost", local_port, remote_port, cmd, ssh_library, auto_restart=False,
                    username=username, login_client=login_client, extra_ssh_opts=extra_ssh_opts
                )
            else:
                session.create_ssh_command(
                    key_file, key_password, password, serverHostname,
                    node, local_port, remote_port, cmd, ssh_library, auto_restart=False,
                    username=username, login_client=login_client, extra_ssh_opts=extra_ssh_opts
                )

            # Report success only when the command runs and the port is forwarded
            ok, reason = await session.wait_until_running(local_port)
            if not ok:
                if extra_ssh_opts:
                    _report_error(self, context,
                                  f'The interactive server on node {node} did not start: {reason}: '
                                  f'{_SYSTEM_SSH_2FA_HINT}')
                else:
                    _report_error(self, context,
                                  f'The interactive server on node {node} did not start: {reason} '
                                  f'(see interactive/command.log of the job on the cluster).')
            else:
                self.report({'INFO'}, f'Interactive server running on node {node} (localhost:{local_port}).')

        except Exception as e:
            import traceback
            traceback.print_exc()

            _report_error(self, context, "Problem with run interactive command: %s: %s" % (e.__class__, e))

        self.quit()     

class RAASINTERACTIVE_OT_stop_interactive_command(Operator):
    """Stop the interactive server command and the port forwarding"""
    bl_idname = 'raas_interactive.stop_interactive_command'
    bl_label = 'Stop Interactive Command'

    log = logging.getLogger('%s.RAAS_OT_stop_interactive_command' % __name__)

    def execute(self, context):
        # No job or cluster preset is needed: the session may have been started
        # before another .blend file was loaded.
        try:
            session = getattr(bpy.types.Scene, 'raas_interactive_session', None) or _session
            if session is not None:
                session.close_all()
        except Exception as e:
            import traceback
            traceback.print_exc()

            _report_error(self, context, "Problem with closing process for ssh command: %s: %s" % (e.__class__, e))
            return {'CANCELLED'}

        return {'FINISHED'}


class RAASINTERACTIVE_OT_submit_job(
                        braas_hpc.async_loop.AsyncModalOperatorMixin,
                        braas_hpc.raas_render.AuthenticatedRaasOperatorMixin,                         
                        Operator):
    """submit_job"""
    bl_idname = 'raas_interactive.submit_job'
    bl_label = 'Submit job'

    #stop_upon_exception = True
    log = logging.getLogger('%s.RAASINTERACTIVE_OT_submit_job' % __name__)

    # quit_after_submit = BoolProperty()

    async def async_execute(self, context):  
        try:
            braas_hpc.raas_render.update_job_info_preset(context)

            if not await self.authenticate(context):
                self.quit()
                return
            
            #scene = context.scene
            raas_interactive_type = context.scene.raas_interactive_type
            prefs = braas_hpc.raas_pref.preferences()

            if prefs.cluster_presets[context.scene.raas_cluster_presets_index].is_enabled == False:
                self.report({'ERROR'}, 'Selected configuration is not active.')
                context.window_manager.raas_status = "ERROR"
                context.window_manager.raas_status_txt = "There is an error! Check Info Editor!"

                self.quit()
                return

            # Check the configuration was selected
            if context.scene.raas_blender_job_info_new.cluster_type == "" or \
                context.scene.raas_blender_job_info_new.job_partition == "" or \
                    context.scene.raas_blender_job_info_new.job_allocation == "":                
                self.report({'ERROR'}, 'Select a configuration (cluster, partition, allocation).')
                context.window_manager.raas_status = "ERROR"
                context.window_manager.raas_status_txt = "There is an error! Check Info Editor!"

                self.quit()
                return

            # Do not submit a job whose interactive server cannot be started
            # (PBS cluster, placeholder server script): it would only wait
            # until its walltime ends.
            reason = context.scene.raas_config_functions.call_check_interactive_support(
                context.scene.raas_blender_job_info_new.cluster_type,
                context.scene.raas_blender_job_info_new.job_type,
                raas_interactive_type)
            if reason:
                _report_error(self, context, 'Interactive job not submitted: ' + reason)
                self.quit()
                return

            # Check or create a project name (task)
            if context.scene.raas_blender_job_info_new.job_project is None or \
                len(context.scene.raas_blender_job_info_new.job_project) == 0:
                context.scene.raas_blender_job_info_new.job_project = Path(context.blend_data.filepath).stem

            # the project name is used in remote paths and scheduler arguments
            context.scene.raas_blender_job_info_new.job_project = braas_hpc.raas_render.sanitize_project_name(
                context.scene.raas_blender_job_info_new.job_project)

            # Name directories
            from datetime import datetime
            dt = datetime.now().isoformat('-').replace(':', '').replace('.', '')
            unique_dir = '%s-%s' % (dt[0:19], context.scene.raas_blender_job_info_new.job_project)
            outdir_in = Path(prefs.raas_job_storage_path) / unique_dir / 'in'
            outdir_in.mkdir(parents=True)

            # missing_sources = None

            engine_old = context.scene.render.engine
            context.scene.render.engine = 'CYCLES'
            
            # Prepare blend file
            if raas_interactive_type == 'BLENDERPHI' or (raas_interactive_type == 'CYCLESPHI' and context.scene.raas_interactive_cyclesphi_type == 'BLEND_CURRENT'):
                if context.scene.raas_blender_job_info_new.file_type == 'DEFAULT':
                    # Save to a different file, specifically for Raas.
                    context.window_manager.raas_status = 'SAVING'
                    filepath = await braas_hpc.raas_render.submit_job_save_blendfile(context, outdir_in)
                    context.scene.raas_blender_job_info_new.blendfile = filepath.name

                else: # OTHER or BLEND
                    filepath = Path(braas_hpc.raas_connection.get_blendfile_fullpath(context)).with_suffix('.blend')

                if context.scene.raas_blender_job_info_new.file_type == 'DEFAULT':
                    # BAT-pack the files to the destination directory.
                    missing_sources = await braas_hpc.raas_render.submit_job_bat_pack(filepath, context.scene.raas_blender_job_info_new.job_project, outdir_in)

                    # remove files
                    self.log.info("Removing temporary file %s", filepath)
                    filepath.unlink()                
                elif context.scene.raas_blender_job_info_new.file_type == 'BLEND':
                    # a single .blend file
                    shutil.copy2(str(filepath), str(outdir_in / filepath.name))
                else:
                    # OTHER: the whole directory with the dependencies
                    shutil.copytree(bpy.path.abspath(context.scene.raas_blender_job_info_new.blendfile_dir), str(outdir_in), dirs_exist_ok=True)

                outdir_interactive = Path(prefs.raas_job_storage_path) / unique_dir / 'interactive'
                outdir_interactive.mkdir(parents=True)

                # Write to file
                file_path_interactive = str(outdir_interactive / 'blendfile')  # or your desired path
                with open(file_path_interactive, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(f'in/{filepath.name}') # TODO: context.scene.raas_blender_job_info_new.file_type != 'DEFAULT'


            ###################### Save Job Info
            import json
            
            # Serialize raas_blender_job_info_new to JSON
            job_info = context.scene.raas_blender_job_info_new
            job_info_dict = {
                'job_name': job_info.job_name,
                'job_email': job_info.job_email,
                'job_project': job_info.job_project,
                'job_walltime': job_info.job_walltime,
                'job_walltime_pre': job_info.job_walltime_pre,
                'job_walltime_post': job_info.job_walltime_post,
                'chunk_size': job_info.chunk_size,
                'max_jobs': braas_hpc.raas_jobs.compute_jobs_from_chunk_size(job_info.frame_start, job_info.frame_end, job_info.chunk_size),
                'job_arrays': job_info.job_arrays,
                'job_type': job_info.job_type,
                'job_remote_dir': job_info.job_remote_dir,
                'job_allocation': job_info.job_allocation,
                'job_partition': job_info.job_partition,
                'frame_start': job_info.frame_start,
                'frame_end': job_info.frame_end,
                'frame_current': job_info.frame_current,
                'render_type': job_info.render_type,
                'cluster_type': job_info.cluster_type,
                'file_type': job_info.file_type,
                'blendfile_dir': job_info.blendfile_dir,
                'blendfile': job_info.blendfile,
                'raas_interactive_type': raas_interactive_type,
                'raas_interactive_cyclesphi_type': context.scene.raas_interactive_cyclesphi_type,
                'raas_interactive_cyclesphi_file': context.scene.raas_interactive_cyclesphi_file
            }
            
            # Create job directory and save job.info file
            outdir_job = Path(prefs.raas_job_storage_path) / unique_dir / 'job'
            outdir_job.mkdir(parents=True, exist_ok=True)
            job_info_path = outdir_job / 'job.info'
            
            # ASCII JSON (ensure_ascii), LF: also read by BRaaS-HPC (refresh of the job list)
            with open(job_info_path, 'w', encoding='utf-8', newline='\n') as f:
                json.dump(job_info_dict, f, indent=4)

            ######################                     

            context.scene.render.engine = engine_old

            # Image/animation info
            #context.scene.raas_blender_job_info_new.frame_step = context.scene.frame_step
            context.scene.raas_blender_job_info_new.frame_start = context.scene.frame_start
            context.scene.raas_blender_job_info_new.frame_end = context.scene.frame_end
            context.scene.raas_blender_job_info_new.frame_current = context.scene.frame_current

            context.scene.raas_blender_job_info_new.job_name = unique_dir  

            # Do a final report.
            # if missing_sources:
            #     names = (ms.name for ms in missing_sources)
            #     self.report({'WARNING'}, 'Raas job created with missing files: %s' %
            #                 '; '.join(names
            #                 ))

            # await raas_config.CreateJob(context, self.token)  
            await context.scene.raas_config_functions.call_create_job_interactive(context, self.token)
            
            blender_job_info_new = context.scene.raas_blender_job_info_new

            local_storage_in = str(braas_hpc.raas_connection.get_job_local_storage(blender_job_info_new.job_name))
            remote_storage_in = braas_hpc.raas_connection.convert_path_to_linux(braas_hpc.raas_connection.get_job_remote_storage(blender_job_info_new.job_name))

            submitted_job_info_ext_new = context.scene.raas_submitted_job_info_ext_new

            fileTransfer = await braas_hpc.raas_connection.start_transfer_files(context, submitted_job_info_ext_new.Id, self.token)
            await braas_hpc.raas_connection.transfer_files_to_cluster(context, fileTransfer, local_storage_in, remote_storage_in, submitted_job_info_ext_new.Id, self.token)
            await braas_hpc.raas_connection.end_transfer_files(context, fileTransfer, submitted_job_info_ext_new.Id, self.token)

            # Submit the job, then refresh the job list.
            await braas_hpc.raas_render.SubmitJob(context, self.token)

            await braas_hpc.raas_render.ListSchedulerJobsForCurrentUser(context, self.token)

            self.report({'INFO'}, 'Please refresh the list of tasks.')

        except Exception as e:
            import traceback
            traceback.print_exc()

            self.report({'ERROR'}, "Problem with submitting of job: %s: %s" % (e.__class__, e))
            context.window_manager.raas_status = "ERROR"
            context.window_manager.raas_status_txt = "There is an error! Check Info Editor!"

        self.quit()

def _draw_wrapped(layout, text, icon='ERROR', width=60):
    """Draw a long message as several labels."""
    for i, line in enumerate(textwrap.wrap(text, width) or ['']):
        layout.label(text=line, icon=icon if i == 0 else 'BLANK1')


def _new_job_support_reason(context):
    """Reason why an interactive job of the scene's current settings (cluster
    preset, interactive type) cannot be used, or None."""
    try:
        prefs = braas_hpc.raas_pref.preferences()
        index = context.scene.raas_cluster_presets_index
        if index < 0 or index >= len(prefs.cluster_presets):
            return None
        preset = prefs.cluster_presets[index]
        return context.scene.raas_config_functions.call_check_interactive_support(
            preset.cluster_name, preset.job_type, context.scene.raas_interactive_type)
    except Exception:
        return None


class RAASINTERACTIVE_PT_ListJobs(braas_hpc.raas_render.RaasButtonsPanel, Panel):
    bl_label = "BRaaS-HPC Interactive"
    bl_parent_id = "RAAS_PT_simplify"

    def draw(self, context):
        layout = self.layout

        if context.window_manager.raas_status in {'IDLE', 'ERROR', 'DONE'}:
            layout.enabled = True
        else:
            layout.enabled = False        

        box = layout.box()

        ###########################################        
        # Settings saved with the selected job (interactive jobs only)
        job = None
        try:
            idx = context.scene.raas_list_jobs_index

            if idx == -1:
                raise Exception('No job selected.')

            item = context.scene.raas_list_jobs[idx]

            if 'raas_interactive_type' in item.blender_job_info_json:
                job = raas_config.selected_job_info(context, quiet=True)
                if not job.get('raas_interactive_type'):
                    job = None

        except Exception:
            job = None

        ###########################################

        session = getattr(bpy.types.Scene, 'raas_interactive_session', None)
        ssh_command_running = bool(session is not None and session.is_running())

        ###########################################

        if not ssh_command_running:
            col = box.column()
            
            col.prop(context.scene, "raas_interactive_type")
            if context.scene.raas_interactive_type == 'CYCLESPHI':
                col.prop(context.scene, "raas_interactive_cyclesphi_type")
                if context.scene.raas_interactive_cyclesphi_type != 'BLEND_CURRENT':
                    col.prop(context.scene, "raas_interactive_cyclesphi_file")

            reason = _new_job_support_reason(context)
            if reason:
                _draw_wrapped(col, reason)

            row = col.row()
            row.enabled = reason is None
            row.operator(RAASINTERACTIVE_OT_submit_job.bl_idname, text='Submit Interactive Job')

        if job and not ssh_command_running:
            col = box.column()

            # The type of the selected job decides what is started
            if job['raas_interactive_type'] in ('PYNARI', 'HAYSTACK'):
                col.prop(context.scene, "raas_interactive_command")

            reason = None
            try:
                reason = context.scene.raas_config_functions.call_check_interactive_support(
                    job['cluster_type'], job['job_type'], job['raas_interactive_type'])
            except Exception:
                pass
            if reason:
                _draw_wrapped(col, reason)

            row = col.row()
            row.enabled = reason is None
            row.operator(RAASINTERACTIVE_OT_run_interactive_command.bl_idname, text='Run Interactive Command')
        
        if ssh_command_running:
            # Shown whatever job is selected (also after loading another .blend file)
            col = box.column()
            col.label(text='Interactive server: node %s, localhost:%s' % (session.node, session.local_port), icon='LINKED')
            col.operator(RAASINTERACTIVE_OT_stop_interactive_command.bl_idname, text='Stop Interactive Command')


######################CLEANUP###########################  
# The interactive session of this Blender instance (also stored as
# bpy.types.Scene.raas_interactive_session). Kept here so that it can be
# closed at exit without accessing Blender data.
_session = None


def cleanup_on_exit(dummy=None, *args):
    """Stop the interactive server command and its tunnel.

    Called when Blender exits (atexit) and when the add-on is disabled. Loading
    another .blend file keeps the session running on purpose: it holds no
    Blender data and is stopped with "Stop Interactive Command" (shown in the
    panel whatever file is loaded).
    """
    try:
        session = _session
        if session is not None:
            print("[cleanup_on_exit] Closing SSH connections (interactive)...")
            session.close_all()
            print("[cleanup_on_exit] SSH connections closed successfully (interactive)")

    except Exception as e:
        print(f"[cleanup_on_exit] Error during cleanup (interactive): {e}")

#################################################

# RaasManagerGroup needs to be registered before classes that use it.
_rna_classes = []
_rna_classes.extend(
    cls for cls in locals().values()
    if (isinstance(cls, type)
        and cls.__name__.startswith('RAASINTERACTIVE')
        and cls not in _rna_classes)
)


def register():
    global _session

    # Close the session when Blender exits (Python finalization)
    atexit.unregister(cleanup_on_exit)
    atexit.register(cleanup_on_exit)

    for cls in _rna_classes:
        bpy.utils.register_class(cls)

    scene = bpy.types.Scene
    
    _session = raas_connection.RaasInteractiveSession()
    scene.raas_interactive_session = _session

    #################################
    # Delete raas_config_functions
    try:
        del bpy.types.Scene.raas_config_functions
    except AttributeError:
        pass

    scene.raas_config_functions = raas_config.RaasInteractiveConfigFunctions()
    #################################
    scene.raas_interactive_command = bpy.props.PointerProperty(
        type=bpy.types.Text,
        name="Interactive Command",
        description="Selected text object from text editor"
    )

    scene.raas_interactive_type = bpy.props.EnumProperty(
        name='Interactive Type',
        items=raas_config.interactive_type_items
    )

    scene.raas_interactive_cyclesphi_type = bpy.props.EnumProperty(
        name='CyclesPhi Type',
        items=raas_config.cyclesphi_type_items
    )

    scene.raas_interactive_cyclesphi_file = bpy.props.StringProperty(
        name='CyclesPhi File',
        default=''
    )
    #################################

def unregister():
    global _session

    atexit.unregister(cleanup_on_exit)

    # Stop the interactive session when the add-on is disabled
    cleanup_on_exit()
    _session = None

    for cls in _rna_classes:
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            log.warning('Unable to unregister class %r, probably already unregistered', cls)

    # Remove the scene properties of this add-on
    for name in ('raas_interactive_command', 'raas_interactive_type',
                 'raas_interactive_cyclesphi_type', 'raas_interactive_cyclesphi_file',
                 'raas_interactive_session'):
        try:
            delattr(bpy.types.Scene, name)
        except AttributeError:
            pass

    # Give the configuration back to BRaaS-HPC (it was replaced in register())
    try:
        bpy.types.Scene.raas_config_functions = braas_hpc.raas_config.RaasConfigFunctions()
    except Exception:
        log.warning('Unable to restore the BRaaS-HPC configuration functions')
