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

import importlib
import sys
import subprocess
from collections import namedtuple
import functools
import logging
import os.path
import tempfile

import datetime
import typing

import bpy
from bpy.types import AddonPreferences, Operator, WindowManager, Scene, PropertyGroup
from bpy.props import StringProperty, EnumProperty, PointerProperty, BoolProperty, IntProperty
import rna_prop_ui

import braas_hpc
##################################################

ADDON_NAME = 'braas_hpc_interactive'

log = logging.getLogger(__name__)


@functools.lru_cache()
def factor(factor: float) -> dict:
    """Construct the keyword argument for UILayout.split(), i.e. {'factor': factor}."""
    return {'factor': factor}

################################################################

class RAASINTERACTIVE_OT_install_scripts(Operator):
    """Clone the interactive scripts (and install BlenderPhi) on all enabled clusters.

    Uses the cluster presets of BRaaS-HPC: every cluster with an enabled preset
    is installed once, with its first enabled preset. The "installed" flag is
    set only when all clusters succeeded; ``update`` reinstalls even if the
    scripts are already installed.
    """
    bl_idname = 'raas_interactive.install_scripts'
    bl_label = 'Install scripts on the cluster'
    bl_description = ("Install (or update) the interactive scripts on all enabled clusters")

    update: BoolProperty(
        name='Update',
        description='Reinstall the scripts even if they are already installed',
        default=False,
        options={'SKIP_SAVE'}
    ) # type: ignore

    cluster_name: StringProperty(
        name='Cluster',
        description='Install only on this cluster (empty: all enabled clusters)',
        default='',
        options={'SKIP_SAVE'}
    ) # type: ignore

    def execute(self, context):
        prefs = preferences()
        functions = context.scene.raas_config_functions

        if prefs.raas_interactive_scripts_installed and not self.update and not self.cluster_name:
            self.report({'INFO'}, "Scripts are already installed")
            return {"FINISHED"}

        # First enabled preset of each cluster
        presets = {}
        for p in braas_hpc.raas_pref.preferences().cluster_presets:
            if p.is_enabled and p.cluster_name not in presets \
                    and (not self.cluster_name or p.cluster_name == self.cluster_name):
                presets[p.cluster_name] = p

        if not presets:
            self.report({'ERROR'}, "No enabled cluster preset in BRaaS-HPC")
            return {"CANCELLED"}

        # The scripts directory of each cluster (its preset, else the common one)
        for cluster_name, p in presets.items():
            if not braas_hpc.raas_connection.valid_remote_install_path(scripts_path_for_preset(p, prefs), 'braas-hpc-interactive'):
                self.report({'ERROR'}, "Scripts remote path of '%s' is not valid (e.g. ~/braas-hpc-interactive): %s"
                            % (cluster_name, scripts_path_for_preset(p, prefs)))
                return {"CANCELLED"}

        for cluster_name, p in presets.items():
            try:
                server = functions.call_get_server_from_type(cluster_name)

                # Install scripts (git clone into the scripts remote path)
                path = scripts_path_for_preset(p, prefs)
                self.report({'INFO'}, "Install scripts on '%s' into %s" % (cluster_name, path))
                cmd = functions.call_get_git_addon_command_interactive(prefs.raas_interactive_scripts_repository, prefs.raas_interactive_scripts_repository_branch, path)
                if len(cmd) > 0:
                    braas_hpc.raas_connection.ssh_command_sync(server, cmd, p)

                if len(prefs.raas_interactive_blenderphi_link) > 0:
                    # Install BlenderPhi (~/blenderphi)
                    self.report({'INFO'}, "Install BlenderPhi on '%s'" % cluster_name)
                    cmd = functions.call_get_blenderphi_install_command(p, prefs.raas_interactive_blenderphi_link)
                    if len(cmd) > 0:
                        braas_hpc.raas_connection.ssh_command_sync(server, cmd, p)

            except Exception as e:
                import traceback
                traceback.print_exc()

                self.report({'ERROR'}, "Problem with %s on '%s': %s: %s" %
                            (self.bl_label, cluster_name, e.__class__, e))
                self.report({'ERROR'}, "Scripts could not be installed.")
                return {"CANCELLED"}

        if not self.cluster_name:  # all clusters
            prefs.raas_interactive_scripts_installed = True

        self.report({'INFO'}, "'%s' finished (%s)" % (self.bl_label, ', '.join(presets.keys())))
        return {"FINISHED"}

##################################################################           
    
class RaasInteractivePreferences(AddonPreferences):
    bl_idname = ADDON_NAME

    raas_interactive_scripts_installed: BoolProperty(
        default=False
    ) # type: ignore

    raas_interactive_scripts_repository: StringProperty(
        name='Repository',
        default='https://github.com/It4innovations/braas-hpc-interactive.git'
    ) # type: ignore

    raas_interactive_scripts_repository_branch: StringProperty(
        name='Branch',
        default='main'
    ) # type: ignore

    # Remote directory of the interactive scripts (replaced on (re)installation)
    raas_interactive_scripts_remote_path: StringProperty(
        name='Scripts remote path',
        description='Directory on the cluster for the interactive scripts, e.g. ~/braas-hpc-interactive',
        default='~/braas-hpc-interactive'
    ) # type: ignore

    raas_interactive_blenderphi_link: StringProperty(
        name='Link',
        default='https://code.it4i.cz/raas/blenderphi/-/raw/main/releases/blenderphi-v4.5.5/blenderphi-v4.5.5-karolina-linux-x64-gcc13.tar.xz'
    ) # type: ignore    

    def draw(self, context):
        layout = self.layout
        section = getattr(braas_hpc.raas_pref, 'preferences_section', None)

        def open_section(idname, title, icon, default_closed=False):
            if section is not None:
                return section(layout, idname, title, icon, default_closed)
            box = layout.box()
            box.label(text=title, icon=icon)
            return box

        # Scripts: repository, common directory, installation
        body = open_section("braas_hpc_interactive_scripts", "Interactive Scripts on the Clusters", 'IMPORT')
        if body is not None:
            col = _split_column(body)
            row = col.row(align=True)
            row.prop(self, 'raas_interactive_scripts_repository', text='Scripts Repository')
            row.prop(self, 'raas_interactive_scripts_repository_branch', text='')
            col.prop(self, 'raas_interactive_scripts_remote_path', text='Scripts Remote Path')
            col.prop(self, 'raas_interactive_scripts_installed', text='Scripts Installed')

            # Own scripts directory of the cluster presets (the common one when empty)
            presets = [p for p in braas_hpc.raas_pref.preferences().cluster_presets if p.is_enabled]
            if presets and hasattr(presets[0], PRESET_PATH_PROP):
                box = body.box()
                box.label(text='Scripts directory of the enabled cluster presets (empty: Scripts Remote Path):')
                for p in presets:
                    details = ', '.join(v for v in (p.allocation_name, p.raas_da_username) if v)
                    split = box.split(**factor(0.3), align=True)
                    split.label(text=p.cluster_name + (' (%s)' % details if details else ''))
                    right = split.row(align=True)
                    right.prop(p, PRESET_PATH_PROP, text='')
                    op = right.operator(RAAS_INTERACTIVE_INSTALL_ID, icon='IMPORT', text='')
                    op.cluster_name = p.cluster_name
                    op.update = True
                box.label(text='The button installs (git clone) the scripts on that cluster only', icon='INFO')

            if not self.raas_interactive_scripts_installed:
                row = body.row()
                row.alert = True
                row.label(text='Scripts are not installed (or set Installed after a manual installation)', icon='ERROR')
                body.operator(RAAS_INTERACTIVE_INSTALL_ID, icon='IMPORT',
                              text="Install Scripts on All Clusters")
            else:
                body.operator(RAAS_INTERACTIVE_INSTALL_ID, icon='FILE_REFRESH',
                              text="Update Scripts on All Clusters").update = True

        # BlenderPhi
        body = open_section("braas_hpc_interactive_blenderphi", "BlenderPhi", 'BLENDER', default_closed=True)
        if body is not None:
            col = _split_column(body)
            col.prop(self, 'raas_interactive_blenderphi_link', text='BlenderPhi Link')
            body.label(text='Installed into ~/blenderphi together with the scripts (empty link: not installed)', icon='INFO')


RAAS_INTERACTIVE_INSTALL_ID = 'raas_interactive.install_scripts'


def _split_column(layout):
    """Column with the labels on the left and the values on the right (as Blender's preferences)."""
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    return col


def ctx_preferences():
    """Returns bpy.context.preferences."""
    return bpy.context.preferences


def preferences() -> RaasInteractivePreferences:
    """Return the preferences of this add-on."""
    return ctx_preferences().addons[ADDON_NAME].preferences


# Property added to the cluster presets of BRaaS-HPC: the scripts directory of
# this add-on on the cluster of the preset (like their "Scripts Remote Path")
PRESET_PATH_PROP = 'raas_interactive_scripts_remote_path'
DEFAULT_SCRIPTS_REMOTE_PATH = '~/braas-hpc-interactive'


def scripts_path_for_preset(preset, prefs=None):
    """Remote directory of the interactive scripts for a cluster preset of
    BRaaS-HPC: its own path, else the common "Scripts remote path"."""
    path = (getattr(preset, PRESET_PATH_PROP, '') or '').strip() if preset is not None else ''
    if not path:
        try:
            prefs = prefs or preferences()
            path = (prefs.raas_interactive_scripts_remote_path or '').strip()
        except Exception:
            path = ''
    path = (path or DEFAULT_SCRIPTS_REMOTE_PATH).replace('\\', '/')
    return path.rstrip('/') or path


def register():
    """register."""

    bpy.utils.register_class(RAASINTERACTIVE_OT_install_scripts)
    bpy.utils.register_class(RaasInteractivePreferences)

    braas_hpc.raas_pref.ClusterPresets.raas_interactive_scripts_remote_path = StringProperty(
        name='Interactive Scripts Remote Path',
        description=('Directory of the BRaaS-HPC-Interactive scripts on this cluster (optional), '
                     'e.g. /project/user/braas-hpc-interactive. Empty: the common Scripts remote path'),
        default='',
    )

    return

def unregister():
    """unregister."""

    try:
        del braas_hpc.raas_pref.ClusterPresets.raas_interactive_scripts_remote_path
    except AttributeError:
        pass

    bpy.utils.unregister_class(RAASINTERACTIVE_OT_install_scripts)
    bpy.utils.unregister_class(RaasInteractivePreferences)

    return
