"""Test actual packaged resources, isolated project storage, Tk and export."""
import io
import json
import os
from pathlib import Path
import platform
import sys
import tempfile


def smoke(output):
    report = {'platform': platform.platform(), 'python': sys.version, 'frozen': bool(getattr(sys,'frozen',False)), 'checks': {}}
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        from diagnostics import VERSION
        report['version'] = VERSION
        with tempfile.TemporaryDirectory(prefix='ftt-rc-smoke-') as temp:
            root = Path(temp)
            for name in ('LOCALAPPDATA','APPDATA','XDG_CONFIG_HOME'):
                os.environ[name] = temp
            os.environ['NVF_SOFTWARE'] = '1'
            os.environ.pop('NVF_DIAGNOSTIC_SESSION', None)
            from startup_bridge import ENV
            os.environ.pop(ENV, None)
            from launcher_check import check
            error = check()
            if error: raise RuntimeError(error)
            import numpy, scipy
            from scipy.spatial import cKDTree
            if cKDTree(numpy.array([[0.,0.,0.],[2.,0.,0.]])).query([0.,0.,0.])[0] != 0: raise RuntimeError('SciPy check failed')
            report['checks']['image_numpy_scipy'] = True
            from community_license_ui import read_document, DOCUMENTS
            from nvforever_backend import CATALOG
            if not all(read_document(x).strip() for x in DOCUMENTS) or not CATALOG: raise RuntimeError('Missing packaged resources')
            report['checks']['resources'] = True
            from project_store import write, read
            from core import World, export, export_archive
            w = World(size=1)
            path = root/'smoke.ftt'
            write(path, w.__dict__, expected=None)
            if read(path) != w.__dict__: raise RuntimeError('Project roundtrip failed')
            report['checks']['project_roundtrip'] = True
            from release_check import activate_test_suite
            activate_test_suite()
            from test_core import Tests
            fixture = Tests(); fixture.setUp()
            try:
                exported = root/'Smoke.esm'
                export(w, fixture.m, exported)
                if exported.stat().st_size <= 24: raise RuntimeError('Empty synthetic export')
                from portable_release import verify_archive
                archive = root/'Smoke.zip'
                package = export_archive(w, fixture.m, archive)
                if verify_archive(archive, package['package_manifest']) < 1: raise RuntimeError('Empty portable archive')
                report['checks']['portable_archive'] = True
            finally: fixture.tearDown()
            report['checks']['native_export'] = True
            from app import App
            app = App(root/'settings.json')
            errors=[]
            try:
                app.report_callback_exception=lambda *exc:errors.append(str(exc[1]))
                app.update()
                if not app.winfo_exists(): raise RuntimeError('Editor did not start')
                if errors: raise RuntimeError('; '.join(errors))
                report['checks']['editor_window'] = True
            finally: app.destroy()
        report['status']='passed'
    except BaseException as exc:
        report['status']='failed'; report['error']=repr(exc)
        raise
    finally:
        output.write_text(json.dumps(report,indent=2),encoding='utf-8')
