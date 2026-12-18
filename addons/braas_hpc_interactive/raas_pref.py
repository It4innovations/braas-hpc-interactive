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

    def execute(self, context):
        prefs = preferences()
        functions = context.scene.raas_config_functions

        if prefs.raas_interactive_scripts_installed and not self.update:
            self.report({'INFO'}, "Scripts are already installed")
            return {"FINISHED"}

        if not braas_hpc.raas_connection.valid_remote_install_path(prefs.raas_interactive_scripts_remote_path, 'braas-hpc-interactive'):
            self.report({'ERROR'}, "Scripts remote path is not valid (e.g. ~/braas-hpc-interactive)")
            return {"CANCELLED"}

        # First enabled preset of each cluster
        presets = {}
        for p in braas_hpc.raas_pref.preferences().cluster_presets:
            if p.is_enabled and p.cluster_name not in presets:
                presets[p.cluster_name] = p

        if not presets:
            self.report({'ERROR'}, "No enabled cluster preset in BRaaS-HPC")
            return {"CANCELLED"}

        for cluster_name, p in presets.items():
            try:
                server = functions.call_get_server_from_type(cluster_name)

                # Install scripts (git clone into the scripts remote path)
                self.report({'INFO'}, "Install scripts on '%s'" % cluster_name)
                cmd = functions.call_get_git_addon_command_interactive(prefs.raas_interactive_scripts_repository, prefs.raas_interactive_scripts_repository_branch)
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

        box = layout.box()
        box.label(text='Install scripts:')
        rep_split = box.split(**factor(0.25), align=True)
        rep_split.label(text='Git Repository (Scripts):')
        rep_box1 = rep_split.row(align=True)
        rep_box = rep_box1.row(align=True)
        # rep_box.enabled = False
        rep_box.prop(self, 'raas_interactive_scripts_repository', text='')
        rep_box = rep_box1.row(align=True)
        # rep_box.enabled = True
        rep_box.prop(self, 'raas_interactive_scripts_repository_branch', text='')

        rep_split = box.split(**factor(0.25), align=True)
        rep_split.label(text='Scripts remote path:')
        rep_split.row(align=True).prop(self, 'raas_interactive_scripts_remote_path', text='')

        rep_split = box.split(**factor(0.25), align=True)
        rep_split.label(text='Link (BlenderPhi):')
        rep_box1 = rep_split.row(align=True)
        rep_box = rep_box1.row(align=True)
        rep_box.prop(self, 'raas_interactive_blenderphi_link', text='')

        rep_split = box.split(**factor(0.25), align=True)
        rep_split.label(text='Manual Installation / Scripts already installed:')
        rep_box1 = rep_split.row(align=True)
        rep_box = rep_box1.row(align=True)
        rep_box.prop(self, 'raas_interactive_scripts_installed', text='')

        if self.raas_interactive_scripts_installed == False: # or self.raas_blender_installed == False:
            if not self.raas_interactive_scripts_installed:
                box.label(text='Scripts are not installed', icon='ERROR')

            box.operator(RAASINTERACTIVE_OT_install_scripts.bl_idname,
                            icon="CONSOLE", text="Install scripts on the cluster(s)")
        else:
            box.operator(RAASINTERACTIVE_OT_install_scripts.bl_idname,
                            icon="CONSOLE", text="Update scripts on the cluster(s)").update = True        

def ctx_preferences():
    """Returns bpy.context.preferences."""
    return bpy.context.preferences


def preferences() -> RaasInteractivePreferences:
    """Return the preferences of this add-on."""
    return ctx_preferences().addons[ADDON_NAME].preferences

def register():
    """register."""

    bpy.utils.register_class(RAASINTERACTIVE_OT_install_scripts)
    bpy.utils.register_class(RaasInteractivePreferences)

    return

def unregister():
    """unregister."""

    bpy.utils.unregister_class(RAASINTERACTIVE_OT_install_scripts)
    bpy.utils.unregister_class(RaasInteractivePreferences)

    return
