"""One writer per settings/recovery directory, including across updated versions."""
from contextlib import contextmanager
import os
from pathlib import Path
from preferences import settings_path

class AlreadyRunning(RuntimeError):pass

@contextmanager
def session_lock(path=None):
    path=Path(path) if path is not None else settings_path().with_name('editor.lock')
    path.parent.mkdir(parents=True,exist_ok=True)
    # Keep the lock file permanently: unlinking creates a race on POSIX.
    with path.open('a+b') as handle:
        handle.seek(0,2)
        if handle.tell()==0:handle.write(b'\0');handle.flush()
        handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (BlockingIOError,PermissionError) as exc:
            raise AlreadyRunning('FTT ModTool is already running for this user.') from exc
        except OSError as exc:
            if os.name=='nt' and exc.errno in (13,36):raise AlreadyRunning('FTT ModTool is already running for this user.') from exc
            raise
        yield
        # OS releases the lock when the handle closes, including crash exits.

def run_once(factory):
    from diagnostics import run
    try:
        with session_lock():run(factory)
    except AlreadyRunning as exc:
        message=str(exc)+'\nClose the existing window before starting another copy. Your project and recovery files have not been changed.'
        print(message,flush=True)
        from startup_bridge import StartupBridge
        StartupBridge.from_environment().finish()
        try:
            import tkinter as tk
            from tkinter import messagebox
            root=tk.Tk();root.withdraw()
            try:messagebox.showinfo('FTT ModTool already open',message,parent=root)
            finally:root.destroy()
        except Exception:pass
        diagnostic=os.environ.get('NVF_DIAGNOSTIC_SESSION')
        if diagnostic:Path(diagnostic,'clean_exit').write_text('duplicate launch blocked\n',encoding='utf-8')
