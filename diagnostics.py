"""Local session diagnostics; no network or registry changes."""
import faulthandler
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import platform
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from uuid import uuid4
from preferences import settings_path

VERSION = '0.9.6-preview.102'
log = logging.getLogger('FTTModTool')
_session = None
_last = {}


def root():
    return settings_path().parent / 'Diagnostics'


def new_session():
    path = root() / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex[:8])
    path.mkdir(parents=True, exist_ok=False)
    return path


def session_path():
    return _session or root()


def sample(key, interval=5):
    """Throttle recurring graphics telemetry, not exceptions."""
    if not log.isEnabledFor(logging.INFO):
        return False
    now = time.monotonic()
    if now - _last.get(key, -float('inf')) < interval:
        return False
    _last[key] = now
    return True


def open_folder():
    path = session_path()
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'win32':
        os.startfile(str(path))
    else:
        import subprocess
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


def run(app_class):
    """app_class may be a lazy factory, so imports are covered too."""
    global _session
    previous = _session
    handler = None
    fault = None
    old_hook = threading.excepthook
    old_level = log.level
    heartbeat_id = None
    app = None
    try:
        try:
            _session = Path(os.environ['NVF_DIAGNOSTIC_SESSION']) if 'NVF_DIAGNOSTIC_SESSION' in os.environ else new_session()
            _session.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(_session/'events.log', maxBytes=2*1024*1024, backupCount=2, encoding='utf-8')
            fault = (_session/'faults.log').open('a', encoding='utf-8', buffering=1)
        except OSError:
            handler = handler or logging.StreamHandler(sys.stderr)
            fault = sys.stderr
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s [%(threadName)s] %(message)s'))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        fault_enabled = False
        try:
            faulthandler.enable(file=fault, all_threads=True)
            fault_enabled = True
        except (OSError, RuntimeError, ValueError):
            log.exception('Could not enable fatal fault handler')
        def heartbeat():
            nonlocal heartbeat_id
            if fault_enabled:
                try:faulthandler.dump_traceback_later(30, repeat=False, file=fault)
                except (OSError, RuntimeError, ValueError):pass
            if app is not None:heartbeat_id = app.after(5000, heartbeat)
        def thread_error(args):
            log.error('Uncaught worker exception', exc_info=(args.exc_type,args.exc_value,args.exc_traceback))
            old_hook(args)
        threading.excepthook = thread_error
        log.info('FTT ModTool %s | Python %s | %s | %s | pid=%s | native=%s software=%s', VERSION, sys.version.split()[0], platform.platform(), platform.machine(), os.getpid(), os.environ.get('NVF_EXPERIMENTAL_NATIVE','0'), os.environ.get('NVF_SOFTWARE','0'))
        heartbeat()
        app = app_class()
        def callback_error(typ, value, tb):
            log.error('Tk callback failed', exc_info=(typ, value, tb))
            traceback.print_exception(typ, value, tb)
        app.report_callback_exception = callback_error
        heartbeat()
        log.info('Initialization complete; entering event loop')
        app.mainloop()
        log.info('Event loop exited normally')
        if _session:
            try:(_session/'clean_exit').write_text('normal\n', encoding='utf-8')
            except OSError:pass
    except BaseException:
        log.exception('Application startup/runtime failure')
        raise
    finally:
        if app is not None and heartbeat_id is not None:
            try:app.after_cancel(heartbeat_id)
            except Exception:pass
        faulthandler.cancel_dump_traceback_later()
        faulthandler.disable()
        threading.excepthook = old_hook
        if handler:
            log.removeHandler(handler);handler.close()
        log.setLevel(old_level)
        if fault is not None and fault is not sys.stderr:fault.close()
        _session = previous
