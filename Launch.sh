#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
mode=${1:-}
case "$mode" in
  '') unset NVF_SOFTWARE ;;
  --safe) export NVF_SOFTWARE=1 ;;
  --check) ;;
  *) echo 'Usage: bash Launch.sh [--safe|--check]' >&2; exit 2 ;;
esac
unset NVF_EXPERIMENTAL_NATIVE
config=${XDG_CONFIG_HOME:-$HOME/.config}/NVFModTool
python=${NVF_PYTHON:-python3}
if [[ -z ${NVF_PYTHON:-} && -x "$config/LinuxRuntime/bin/python" ]]; then python="$config/LinuxRuntime/bin/python"; fi
if ! command -v "$python" >/dev/null 2>&1; then
  echo 'Python 3.10+ is required. Install Python and Tk for your distribution.' >&2; exit 1
fi
"$python" - <<'PY'
import sys, io
if sys.version_info < (3,10): sys.exit('Python 3.10+ is required.')
try:
    import tkinter
except ImportError: sys.exit('Tkinter is missing. Install python3-tk (Debian/Ubuntu), python3-tkinter (Fedora), or tk (Arch).')
try:
    from PIL import Image, ImageTk
    buf=io.BytesIO(); Image.new('RGBA',(4,4)).save(buf,format='DDS',pixel_format='DXT5')
    if buf.getvalue()[84:88]!=b'DXT5': raise ValueError('DDS encoder unavailable')
except (ImportError, ValueError, OSError): sys.exit('Image support is missing or outdated. Run: bash Setup_Linux.sh')
print('FTT ModTool: Python/Tk and DDS image support OK.')
PY
if [[ "$mode" == --check ]]; then exit 0; fi
if [[ -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]]; then
  echo 'A graphical desktop session is required. Run from a desktop terminal.' >&2; exit 1
fi
exec "$python" diagnostic_launcher.py
