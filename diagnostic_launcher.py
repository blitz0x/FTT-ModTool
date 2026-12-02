"""Parent process survives a child crash and records the observed process exit."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from diagnostics import new_session, VERSION
from startup_bridge import ENV

BASE = Path(__file__).resolve().parent


def utc():
    return datetime.now(timezone.utc).isoformat()


def find_procdump():
    for name in ('procdump64.exe','procdump.exe'):
        p = BASE/name
        if p.is_file():return str(p)
        p = shutil.which(name)
        if p:return p
    return None


def launch(path, command, *, monitored=False, cwd=BASE, splash=None):
    env = dict(os.environ, NVF_DIAGNOSTIC_SESSION=str(path), PYTHONUNBUFFERED='1')
    # Only the normal UI launcher enables the optional status channel.
    env.pop(ENV, None)
    progress = path/'startup-progress.json'
    if splash is not None: env[ENV] = str(progress)
    report = {'version':VERSION,'started_utc':utc(),'monitor':'ProcDump' if monitored else 'direct','return_code':None}
    print('Diagnostics:',path,flush=True)
    try:
        with (path/'console.log').open('ab', buffering=0) as out:
            proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
            report['launcher_child_pid'] = proc.pid
            if splash is not None:
                try:splash.follow(proc, progress)
                except Exception as exc: print('Startup display unavailable:',exc,flush=True)
                finally:splash.close()
            report['return_code'] = proc.wait()
    except (OSError, KeyboardInterrupt) as exc:
        report['launcher_error'] = str(exc) or type(exc).__name__
    finally:
        if splash is not None:splash.close()
        code = report['return_code']
        report['exit_hex'] = f'0x{code & 0xffffffff:08X}' if code is not None else None
        report['ended_utc'] = utc()
        report['clean_app_exit'] = (path/'clean_exit').exists()
        report['binary_dumps'] = sorted(p.name for p in path.glob('*.dmp'))
        report['abnormal_or_unconfirmed'] = bool(code != 0 or not report['clean_app_exit'] or report['binary_dumps'])
        (path/'exit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    if report['abnormal_or_unconfirmed']:
        print('Abnormal or unconfirmed exit. See',path,flush=True)
        return 1
    return 0


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--procdump',action='store_true');args=parser.parse_args()
    dump = find_procdump() if args.procdump else None
    if args.procdump and not dump:
        print('ProcDump not found. Put procdump64.exe beside this launcher or on PATH.\nhttps://learn.microsoft.com/en-us/sysinternals/downloads/procdump')
        return 2
    splash = None
    try:
        from launcher_splash import LauncherSplash
        splash = LauncherSplash()
    except Exception as exc:
        print('Startup display unavailable:',exc,flush=True)
    try:path = new_session()
    except OSError as exc:
        if splash is not None:splash.close()
        print('Cannot create diagnostics folder:',exc)
        return 1
    from rc_runtime import editor_command
    command=editor_command(BASE)
    if dump:
        # No automatic license acceptance. ProcDump's own console is left visible
        # for first-run EULA; the app writes its own events/fault logs separately.
        command=[dump,'-e','-x',str(path),*command]
        # EULA is a GUI dialog on Windows; console output is retained in the session.
    return launch(path,command,monitored=bool(dump),splash=splash)


if __name__=='__main__':sys.exit(main())
