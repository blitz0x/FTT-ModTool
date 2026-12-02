"""Per-user settings, independent of the extracted application version."""
import json
import os
from pathlib import Path
import tempfile


def settings_path():
    # Keep the legacy folder so rebranding preserves settings and the Linux runtime.
    root = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else os.environ.get('XDG_CONFIG_HOME')
    return (Path(root) if root else Path.home() / '.config') / 'NVFModTool' / 'settings.json'


def read_settings(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember_master(path, master_path):
    update_settings(path, master_path=str(Path(master_path).resolve()))


def update_settings(path, **changes):
    data = read_settings(path)
    data.update(changes)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            temporary = Path(f.name)
            json.dump(data, f, indent=2)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
