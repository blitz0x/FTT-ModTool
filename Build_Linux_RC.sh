#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
python=${FTT_BUILD_PYTHON:-python3.12}
"$python" -m venv .build-venv
.build-venv/bin/python -m pip install -r packaging/requirements-build.txt
if [[ -n ${DISPLAY:-} ]]; then
  .build-venv/bin/python packaging/build_rc.py "$@"
else
  xvfb-run -a .build-venv/bin/python packaging/build_rc.py "$@"
fi
