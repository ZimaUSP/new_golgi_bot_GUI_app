#!/usr/bin/env bash
set -Eeuo pipefail

applications_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
rm -f -- "$applications_dir/GolgiBotGUI.desktop"
