"""Build and smoke-test an x86-64 development or candidate build on its native OS. Run in a build venv."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'build-rc'
OUT = ROOT/'dist-rc'
sys.path.insert(0,str(ROOT))
from diagnostics import VERSION
STEM = f'FTT_ModTool_{VERSION}'
PACKAGED_TESTS = ('test_core', 'test_portable_release')
# Tests are imported dynamically by the regression runner, outside PyInstaller's
# analysis graph. Include their test-only dependencies explicitly.
TEST_HIDDEN_IMPORTS = ('unittest.mock',)


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args],cwd=ROOT,check=True,**kwargs)


def run_checked(log_name, *args, **kwargs):
    """Keep complete gate output even when the candidate binary is rejected."""
    logs = WORK/'gate-logs'
    logs.mkdir(parents=True, exist_ok=True)
    log = logs/(log_name+'.log')
    env = dict(kwargs.pop('env', os.environ), PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    print('Running gate:', log_name, flush=True)
    try:
        with log.open('wb') as stream:
            run(*args, env=env, stdout=stream, stderr=subprocess.STDOUT, **kwargs)
    finally:
        print(log.read_text(encoding='utf-8', errors='replace'), flush=True)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def assets():
    for p in ROOT.iterdir():
        if p.is_file() and (p.suffix in ('.py','.txt','.md') or p.name=='FTT_PBR_Example_Materials_v2.zip'):
            yield p, '.'
    for name in ('ftt','tests','examples','nvforever_reference'):
        for p in (ROOT/name).rglob('*'):
            if name=='tests' and p.suffix!='.py':continue
            if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ('.pyc','.pyo'):
                yield p, p.parent.relative_to(ROOT).as_posix()


def collect_notices():
    dest=WORK/'upstream-notices';dest.mkdir(exist_ok=True)
    for name in ('Pillow','numpy','scipy','PyInstaller','pyinstaller-hooks-contrib'):
        dist=metadata.distribution(name)
        for entry in dist.files or []:
            if ('.dist-info' in str(entry) and ('license' in str(entry).lower() or 'notice' in str(entry).lower())):
                p=Path(dist.locate_file(entry))
                if p.is_file():
                    target=dest/name/Path(entry).name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(p,target)
    for folder in (Path(sys.base_prefix),Path(sys.base_prefix)/'tcl',Path(sys.base_prefix)/'share'/'doc'):
        if folder.is_dir():
            for p in folder.glob('LICENSE*'):
                if p.is_file():shutil.copy2(p,dest/('Python-'+p.name))
    for p in (Path('/usr/share/doc/python3.12/copyright'),Path('/usr/share/doc/tcl8.6/copyright'),Path('/usr/share/doc/tk8.6/copyright')):
        if p.is_file():shutil.copy2(p,dest/(p.parent.name+'-copyright.txt'))
    for base in (Path(sys.base_prefix)/'tcl',Path(sys.base_prefix)/'lib'):
        if base.is_dir():
            for folder in (*base.glob('tcl8*'),*base.glob('tk8*')):
                for p in folder.glob('license*'):
                    if p.is_file():shutil.copy2(p,dest/(folder.name+'-'+p.name))
    return dest


def make_icon():
    from PIL import Image,ImageDraw
    im=Image.new('RGBA',(256,256),(22,29,37,255));d=ImageDraw.Draw(im)
    d.rounded_rectangle((12,12,244,244),radius=40,fill=(28,43,56),outline=(108,170,198),width=7)
    # Simple geometric FTT monogram, no external font or art dependencies.
    for x in (42,111,180):d.rectangle((x,73,x+43,89),fill='#d5e8f3')
    d.rectangle((42,73,58,183),fill='#d5e8f3');d.rectangle((42,122,80,137),fill='#d5e8f3')
    for x in (125,194):d.rectangle((x,73,x+15,183),fill='#d5e8f3')
    im.save(WORK/'ftt-modtool.png');im.save(WORK/'ftt-modtool.ico',sizes=[(16,16),(32,32),(48,48),(128,128),(256,256)])


def freeze(windows):
    import PyInstaller
    make_icon()
    # Explicit hidden imports cover dynamic project/editor module loading.
    modules=[p.stem for p in ROOT.glob('*.py') if p.stem not in ('rc_entry','creative_worker')]
    modules += ['.'.join(p.relative_to(ROOT).with_suffix('').parts[:-1] if p.name=='__init__.py' else p.relative_to(ROOT).with_suffix('').parts) for p in (ROOT/'ftt').rglob('*.py') if p.name!='clone_worker.py']
    cmd=[sys.executable,'-m','PyInstaller','--noconfirm','--clean','--noupx','--name','FTTModTool','--distpath',WORK/'frozen','--workpath',WORK/'pyinstaller','--specpath',WORK,'--paths',ROOT,'--onefile' if windows else '--onedir','--console']
    if windows:cmd += ['--icon',WORK/'ftt-modtool.ico']
    for module in sorted(set(modules).union(TEST_HIDDEN_IMPORTS)):
        cmd += ['--hidden-import',module]
    # Preserve source files for developer diagnostics and the separate AI worker.
    for p,dest in assets():cmd += ['--add-data',f'{p}:{dest}']
    notices=collect_notices();cmd += ['--add-data',f'{notices}:upstream-notices']
    for name in ('Pillow','numpy','scipy'):cmd += ['--copy-metadata',name]
    for name in ('torch','torchvision','diffusers','transformers','accelerate','huggingface_hub','safetensors','IPython','matplotlib','pytest'):
        cmd += ['--exclude-module',name]
    # A Windows command line has a 32767 character limit. Pass a generated spec
    # via PyInstaller's Python entrypoint in-process instead of spawning that line.
    from PyInstaller.__main__ import run as pyi_run
    pyi_run([str(x) for x in cmd[3:]]+[str(ROOT/'rc_entry.py')])
    return WORK/'frozen'/('FTTModTool.exe' if windows else 'FTTModTool')


def download(url,dest):
    if not dest.is_file():
        partial=dest.with_suffix('.partial')
        with urllib.request.urlopen(url,timeout=120) as source,partial.open('wb') as output:shutil.copyfileobj(source,output)
        partial.replace(dest)
    return dest


def appimage(frozen,tool=None,runtime=None):
    appdir=WORK/'FTTModTool.AppDir'
    if appdir.exists():shutil.rmtree(appdir)
    appdir.mkdir()
    shutil.copytree(frozen,appdir/'usr/lib/ftt')
    launch=appdir/'AppRun';launch.write_text('#!/bin/sh\nset -eu\nHERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nexec "$HERE/usr/lib/ftt/FTTModTool" "$@"\n',encoding='utf-8');launch.chmod(0o755)
    (appdir/'ftt-modtool.desktop').write_text('[Desktop Entry]\nType=Application\nName=FTT ModTool\nComment=Fallout New Vegas mod creation\nExec=FTTModTool\nIcon=ftt-modtool\nCategories=Game;Development;\nTerminal=false\n',encoding='utf-8')
    shutil.copy2(WORK/'ftt-modtool.png',appdir/'ftt-modtool.png')
    shutil.copy2(WORK/'ftt-modtool.png',appdir/'.DirIcon')
    tool=Path(tool).resolve() if tool else download('https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage',WORK/'appimagetool-x86_64.AppImage')
    runtime=Path(runtime).resolve() if runtime else download('https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64',WORK/'runtime-x86_64')
    tool.chmod(0o755)
    output=OUT/(STEM+'_Linux_x86_64.AppImage');output.unlink(missing_ok=True)
    run(tool,'--runtime-file',runtime,appdir,output,env=dict(os.environ,ARCH='x86_64',APPIMAGE_EXTRACT_AND_RUN='1'))
    output.chmod(0o755)
    with output.open('rb') as f:
        head=f.read(16)
    if head[:4]!=b'\x7fELF' or head[8:11]!=b'AI\x02':raise RuntimeError('Not an AppImage type 2')
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--appimagetool',type=Path);parser.add_argument('--appimage-runtime',type=Path)
    args=parser.parse_args()
    windows=sys.platform=='win32'
    if not windows and not sys.platform.startswith('linux'):raise SystemExit('Build on Windows or Linux, not macOS.')
    if platform.machine().lower() not in ('amd64','x86_64') or sys.maxsize<=2**32:raise SystemExit('64-bit x86-64 Python required.')
    if sys.version_info[:2]!=(3,12):raise SystemExit('Use Python 3.12 for the native build.')
    if not windows and not os.environ.get('DISPLAY'):raise SystemExit('Run in a desktop session or xvfb-run -a to enable the required GUI smoke test.')
    WORK.mkdir(exist_ok=True);OUT.mkdir(exist_ok=True)
    if (WORK/'gate-logs').is_dir(): shutil.rmtree(WORK/'gate-logs')
    expected=OUT/(STEM+('_Windows_x64.exe' if windows else '_Linux_x86_64.AppImage'))
    for stale in (expected, OUT/(expected.name+'.sha256'), OUT/(expected.stem+'-smoke.json'), OUT/(expected.stem+'-build.json')):
        stale.unlink(missing_ok=True)
    # Smoke in a child process: do not contaminate the build environment with test settings.
    run_checked('source-smoke',sys.executable,ROOT/'rc_entry.py','--smoke-test',WORK/'source-smoke.json',timeout=120)
    for module in PACKAGED_TESTS:
        run_checked('source-'+module,sys.executable,ROOT/'rc_entry.py','--test-module',module,timeout=240)
    frozen=freeze(windows)
    if windows:
        binary=OUT/(STEM+'_Windows_x64.exe');shutil.copy2(frozen,binary)
        with binary.open('rb') as f:
            if f.read(2)!=b'MZ':raise RuntimeError('Not a Windows executable')
    else:binary=appimage(frozen,args.appimagetool,args.appimage_runtime)
    report=OUT/(binary.stem+'-smoke.json');report.unlink(missing_ok=True)
    env=dict(os.environ)
    if not windows:env['APPIMAGE_EXTRACT_AND_RUN']='1'
    try:
        run_checked('packaged-smoke',binary,'--smoke-test',report,env=env,timeout=240)
        evidence=json.loads(report.read_text(encoding='utf-8'))
        if evidence.get('status')!='passed' or not evidence.get('frozen') or evidence.get('version')!=VERSION:raise RuntimeError('Packaged smoke test failed')
        for module in PACKAGED_TESTS:
            run_checked('packaged-'+module,binary,'--test-module',module,env=env,timeout=240)
    except BaseException:
        binary.unlink(missing_ok=True)
        raise
    sha=digest(binary)
    (OUT/(binary.name+'.sha256')).write_text(f'{sha}  {binary.name}\n',encoding='ascii')
    evidence={'version':VERSION,'sha256':sha,'platform':platform.platform(),'python':sys.version,
              'source_commit':os.environ.get('GITHUB_SHA'), 'packaged_tests':list(PACKAGED_TESTS),
              'installed_dependencies':sorted(f'{d.metadata["Name"]}=={d.version}' for d in metadata.distributions() if d.metadata.get('Name'))}
    (OUT/(binary.stem+'-build.json')).write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print('Verified package:',binary)


if __name__=='__main__':main()
