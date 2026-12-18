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

# Placeholder: the CyclesPhi server is not implemented for marenostrum5acc-slurm (GPU) yet.
# The add-on refuses this combination before starting it (see "Supported
# combinations" in README.md). Started by hand, it fails with a clear error
# instead of running something half-working.

MSG="ERROR: the CyclesPhi interactive server is not implemented for marenostrum5acc-slurm (GPU) yet (placeholder script $(basename "$0"))."
echo "${MSG}" >&2
echo "${MSG}" >> "${PWD}/command.log" 2>/dev/null
exit 1
