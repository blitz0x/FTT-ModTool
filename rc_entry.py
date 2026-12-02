"""Packaged editor entry point. No package installation at application startup."""
import multiprocessing
import os
from pathlib import Path
import sys


def main():
    multiprocessing.freeze_support()
    args = sys.argv[1:]
    if args[:1] == ['--smoke-test']:
        if len(args) != 2:
            raise SystemExit('Use --smoke-test REPORT.json')
        from rc_smoke import smoke
        smoke(Path(args[1]).resolve())
        return 0
    if args[:1] == ['--editor-child']:
        from diagnostics_boot import create_app
        from instance_guard import run_once
        run_once(create_app)
        return 0
    if args[:1] == ['--test-module']:
        import unittest
        from release_check import activate_test_suite, available_modules
        if len(args)!=2 or args[1] not in available_modules():
            raise SystemExit('Unknown regression module')
        activate_test_suite()
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName(args[1])).wasSuccessful() else 1
    if args[:1] == ['--verify-mod']:
        if len(args) not in (2,3):raise SystemExit('Use --verify-mod MOD.zip [REPORT.json]')
        from portable_release import verify_report
        try:count=verify_report(args[1],args[2] if len(args)==3 else None)
        except Exception as exc:raise SystemExit('Archive verification failed: '+str(exc))
        print(f'Archive verified: {count} files. Runtime compatibility not certified.')
        return 0
    if args[:1] == ['--baseline']:
        from release_baseline import main as baseline
        sys.argv = [sys.argv[0], *args[1:]]
        return baseline() or 0
    if args not in ([], ['--safe']):
        raise SystemExit('Usage: FTTModTool [--safe | --smoke-test REPORT.json | --verify-mod MOD.zip [REPORT.json]]')
    os.environ.pop('NVF_EXPERIMENTAL_NATIVE', None)
    if args == ['--safe']:
        os.environ['NVF_SOFTWARE'] = '1'
    else:
        os.environ.pop('NVF_SOFTWARE', None)
    sys.argv = [sys.argv[0]]
    from launcher_check import check
    error = check()
    if error:
        raise SystemExit(error)
    from diagnostic_launcher import main as launch
    return launch()


if __name__ == '__main__':
    sys.exit(main())
