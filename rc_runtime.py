"""Native package child-process routing; source launchers retain their behavior."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def frozen():
    return bool(getattr(sys, 'frozen', False))


def editor_command(base):
    if frozen():
        return [sys.executable, '--editor-child']
    return [sys.executable, '-u', '-X', 'faulthandler', str(Path(base)/'diagnostics_boot.py')]


def test_command(module):
    if frozen():
        return [sys.executable, '--test-module', module]
    return [sys.executable, '-X', 'faulthandler', '-m', 'unittest', '-v', module]


def baseline_command(base, *args):
    if frozen():
        return [sys.executable, '--baseline', *args]
    return [sys.executable, str(Path(base)/'release_baseline.py'), *args]


def external_environment():
    env = dict(os.environ)
    if frozen():
        for key in ('LD_LIBRARY_PATH', 'LIBPATH'):
            original = env.pop(key + '_ORIG', None)
            if original is None:
                env.pop(key, None)
            else:
                env[key] = original
        for key in ('PYTHONHOME','PYTHONPATH','TCL_LIBRARY','TK_LIBRARY'):
            env.pop(key, None)
    return env


def external_python():
    """Optional AI venvs must use a persistent, independently installed Python."""
    if not frozen():
        return sys.executable
    configured = os.environ.get('FTT_EXTERNAL_PYTHON')
    choices = [configured] if configured else [shutil.which('python3'), shutil.which('python')]
    for candidate in choices:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        try:
            p = subprocess.run([candidate, '-c', 'import sys,venv; assert (3,10)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32; print(sys.executable)'], env=external_environment(), capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode == 0 and Path(p.stdout.strip()).is_file():
                return p.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    raise RuntimeError('Optional creative AI needs a separate 64-bit Python 3.10–3.13 installation with venv support. Set FTT_EXTERNAL_PYTHON to its executable. The core editor does not need it.')


# PyInstaller changes the Windows DLL search directory process-wide. Native
# optional runtimes need their own DLLs, not copies from the one-file bundle.
import threading
_EXTERNAL_LOCK = threading.Lock()

def external_popen(args, **kwargs):
    if os.name != 'nt' or not frozen():return subprocess.Popen(args, **kwargs)
    import ctypes
    with _EXTERNAL_LOCK:
        kernel=ctypes.windll.kernel32
        if not kernel.SetDllDirectoryW(None):raise OSError('Could not restore native DLL search path')
        try:return subprocess.Popen(args, **kwargs)
        finally:kernel.SetDllDirectoryW(str(sys._MEIPASS))
