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

"""BRaaS-HPC-Interactive: interactive rendering on HPC clusters for BRaaS-HPC.

Extends the BRaaS-HPC add-on (which must be enabled) with interactive sessions:
a server (BlenderPhi, CyclesPhi, HayStack or pynari) is started in a running
job on a compute node and is reached from Blender over an SSH tunnel.

Modules:
    raas_pref       - add-on preferences (scripts repository, installation)
    raas_render     - UI panels and operators of the interactive session
    raas_jobs       - commands that start the interactive server in a job
    raas_connection - SSH tunnels / remote commands (paramiko, asyncssh, ssh)
    raas_config     - per-cluster interactive scripts, overrides of BRaaS-HPC config
"""

bl_info = {
    "name" : "BRaaS-HPC-Interactive",
    "author" : "Milan Jaros, Petr Strakos, Lubomir Riha",
    "description" : "Rendering-as-a-service for Blender on HPC with Interactive support",
    "blender" : (5, 2, 0),
    "version" : (5, 2, 1),
    "location" : "Addon Preferences panel",
    "doc_url" : "https://github.com/It4innovations/braas-hpc-interactive/",
    "category" : "System",
}

import logging

log = logging.getLogger(__name__)


def register():
    """Late-loads and registers the Blender-dependent submodules."""

    from . import raas_pref
    from . import raas_render

    raas_pref.register()
    raas_render.register()


def unregister():
    """Unregisters the submodules in reverse order; a RuntimeError from
    classes that are already unregistered is ignored."""

    from . import raas_pref
    from . import raas_render

    for module in (raas_render, raas_pref):
        try:
            module.unregister()
        except RuntimeError:
            pass
