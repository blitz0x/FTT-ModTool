#!/usr/bin/env bash
# Explicit, per-user install; no sudo or global Python changes.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
python=${NVF_PYTHON:-python3}
config=${XDG_CONFIG_HOME:-$HOME/.config}/NVFModTool
runtime="$config/LinuxRuntime"
if ! command -v "$python" >/dev/null 2>&1; then echo 'Install Python 3.10+ first.' >&2; exit 1; fi
"$python" - <<'PY'
import sys
if sys.version_info < (3,10): sys.exit('Python 3.10+ is required.')
try: import tkinter, venv
except ImportError: sys.exit('Install Tkinter and Python venv support using your distribution package manager first.')
PY
if [[ ! -x "$runtime/bin/python" ]]; then
  "$python" -m venv "$runtime" || { echo 'Could not create the environment. On Debian/Ubuntu install python3-venv.' >&2; exit 1; }
fi
"$runtime/bin/python" -m pip install 'Pillow>=11.3,<13' 'numpy>=1.26,<3' 'scipy>=1.11,<2'
NVF_PYTHON="$runtime/bin/python" bash Launch.sh --check
printf 'Setup complete. Launch with: bash Launch.sh\n'
