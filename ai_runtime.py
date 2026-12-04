"""Private optional-AI Python provisioning. No downloads without an install action."""
import hashlib
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.request
from contextlib import contextmanager
from functools import wraps
from preferences import settings_path
from ai_upscale import check_cancel
from rc_runtime import external_environment, external_popen

VERSION='3.12.16'
TAG='20261201'
ARCHIVES={
    'win32':('x86_64-pc-windows-msvc','67d952ecde2c1e0b8d1ccc2912944e44399a7b6d67e5d23184d63c8ae6e8f4fa'),
    'linux':('x86_64-unknown-linux-gnu','ed82eead6b80ced86c75b6c7ecaa204e2dc4cb5b780eea0475f68414595afe55'),
}
LOCK=threading.RLock()

@contextmanager
def operation():
    if not LOCK.acquire(blocking=False):raise RuntimeError('Another optional AI operation is running. Finish or cancel it before starting another.')
    try:yield
    finally:LOCK.release()

def exclusive(func):
    @wraps(func)
    def wrapped(*args,**kwargs):
        with operation():return func(*args,**kwargs)
    return wrapped

def private_folder():return settings_path().parent/'AIRuntime'/('cpython-'+VERSION+'-'+TAG)
def interpreter(folder):return Path(folder)/('python.exe' if os.name=='nt' else 'bin/python3')

def probe(candidate):
    if not candidate or (os.name=='nt' and 'windowsapps' in str(candidate).lower()):return None
    try:
        p=external_popen([str(candidate),'-I','-c','import sys,venv,ensurepip; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32; print(sys.executable)'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=external_environment(),text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:out,_=p.communicate(timeout=12)
        except subprocess.TimeoutExpired:p.kill();p.communicate();return None
        path=Path(out.strip())
        if p.returncode==0 and path.is_file():return str(path.resolve())
    except (OSError,ValueError):pass
    return None

def existing_python():
    candidates=[interpreter(private_folder()),os.environ.get('FTT_EXTERNAL_PYTHON')]
    if not getattr(sys,'frozen',False):candidates.append(sys.executable)
    candidates.extend([shutil.which('python3.12'),shutil.which('python'),shutil.which('python3')])
    if os.name=='nt':
        launcher=shutil.which('py')
        if launcher:
            try:
                p=external_popen([launcher,'-3.12','-c','import sys;print(sys.executable)'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=external_environment(),text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                try:out,_=p.communicate(timeout=10)
                except subprocess.TimeoutExpired:p.kill();p.communicate();out=''
                if p.returncode==0:candidates.append(out.strip())
            except OSError:pass
    for candidate in candidates:
        if candidate and (not getattr(sys,'frozen',False) or Path(candidate).resolve()!=Path(sys.executable).resolve()):
            found=probe(candidate)
            if found:return found
    return None

def fetch(url,dest,expected,cancel=None,progress=None):
    digest=hashlib.sha256();size=0
    with urllib.request.urlopen(url,timeout=30) as response,Path(dest).open('wb') as out:
        total=int(response.headers.get('Content-Length') or 0)
        while True:
            check_cancel(cancel);chunk=response.read(1024*1024)
            if not chunk:break
            size+=len(chunk)
            if size>150*1024**2:raise ValueError('Unexpected Python archive size')
            digest.update(chunk);out.write(chunk)
            if progress:progress(f'Python download: {size/1024**2:.0f} MiB'+(f' / {total/1024**2:.0f} MiB' if total else ''))
    if digest.hexdigest()!=expected:raise ValueError('Python archive checksum mismatch; nothing was installed.')

def extract(archive,target,cancel=None):
    """Reject traversal, links, devices, and excessive extracted sizes."""
    target=Path(target);total=0
    with tarfile.open(archive,'r:gz') as tar:
        for member in tar:
            check_cancel(cancel)
            parts=member.name.replace('\\','/').rstrip('/').split('/')
            if parts[0]!='python' or any(x in ('..','') or ':' in x for x in parts):raise ValueError('Invalid Python archive path')
            dest=target.joinpath(*parts)
            if not dest.resolve().is_relative_to((target/'python').resolve()):raise ValueError('Unsafe Python archive member')
            if member.isdir():dest.mkdir(parents=True,exist_ok=True);continue
            # Linux standalone distributions can contain relative symlinks.
            if member.issym() and os.name!='nt':
                link=Path(member.linkname)
                if link.is_absolute() or not (dest.parent/link).resolve().is_relative_to((target/'python').resolve()):raise ValueError('Unsafe Python archive link')
                dest.parent.mkdir(parents=True,exist_ok=True);dest.symlink_to(link);continue
            if not member.isfile() or not dest.resolve().is_relative_to((target/'python').resolve()):raise ValueError('Unsafe Python archive member')
            total+=member.size
            if total>1024**3:raise ValueError('Unexpected extracted Python size')
            dest.parent.mkdir(parents=True,exist_ok=True)
            with tar.extractfile(member) as src,dest.open('xb') as dst:shutil.copyfileobj(src,dst)
            if os.name!='nt':dest.chmod(member.mode & 0o777)

@exclusive
def ensure_python(cancel=None,progress=None):
    check_cancel(cancel);found=existing_python()
    if found:
        if progress:progress('Using compatible Python 3.12: '+found)
        return found
    key='linux' if sys.platform.startswith('linux') else sys.platform
    if key not in ARCHIVES or platform.machine().lower() not in ('amd64','x86_64'):raise RuntimeError('Automatic AI setup supports x86-64 Windows and Linux. Select a compatible Python 3.12 on other systems.')
    target=private_folder();target.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(target.parent).free<1024**3:raise RuntimeError('Allow 1 GiB of free space for private Python.')
    triple,sha=ARCHIVES[key];name=f'cpython-{VERSION}+{TAG}-{triple}-install_only.tar.gz'
    url=f'https://github.com/astral-sh/python-build-standalone/releases/download/{TAG}/{name}'
    with tempfile.TemporaryDirectory(prefix='python-setup-',dir=target.parent) as temp:
        tmp=Path(temp);fetch(url,tmp/'python.tar.gz',sha,cancel,progress)
        if progress:progress('Verifying and extracting private Python…')
        extract(tmp/'python.tar.gz',tmp,cancel);check_cancel(cancel)
        if not probe(interpreter(tmp/'python')):raise RuntimeError('Downloaded Python did not pass its compatibility check.')
        if target.exists():
            if target.is_symlink():raise ValueError('Unexpected managed runtime link')
            # Do not delete an existing runtime that may have dependent venvs.
            raise RuntimeError('Private Python exists but is damaged. Remove or repair it after closing AI tasks.')
        (tmp/'python').rename(target)
    result=probe(interpreter(target))
    if not result:raise RuntimeError('Private Python failed after relocation.')
    return result

def ensure_venv(folder,run,cancel=None,progress=None):
    folder=Path(folder);py=folder/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if probe(py):return py
    # A broken managed venv can be rebuilt without touching its cache or other environments.
    if py.exists():
        from ai_management import safe_remove
        safe_remove(folder)
    base=ensure_python(cancel,progress)
    if progress:progress('Creating isolated AI environment…')
    run([base,'-m','venv',folder]);return py

def cuda_hardware():
    """Query the driver API directly, without PyTorch, CUDA Toolkit or nvidia-smi.

    Device zero matches the voice worker's cuda:0 on ordinary installations.
    No installer may interpret a failed driver query as permission to use CPU.
    """
    import ctypes as c
    try:
        if os.name=='nt':
            dll=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'nvcuda.dll'
            driver=c.WinDLL(str(dll))
        else:
            driver=c.CDLL('libcuda.so.1')
    except OSError as exc:
        raise RuntimeError('No accessible NVIDIA CUDA driver library. If this computer has an NVIDIA GPU, install its current driver and restart. Otherwise use the optional CPU-only mode. Details: '+str(exc)) from exc
    def call(name,*args):
        fn=getattr(driver,name)
        result=fn(*args)
        if result:
            error=c.c_char_p()
            try:driver.cuGetErrorName(result,c.byref(error))
            except (AttributeError,OSError):pass
            code=error.value.decode('ascii','replace') if error.value else str(result)
            raise RuntimeError(f'NVIDIA driver query {name} failed ({code}). If an NVIDIA GPU is installed, restart or update its driver. No voice dependencies were downloaded.')
    try:
        call('cuInit',0)
        version=c.c_int();call('cuDriverGetVersion',c.byref(version))
        count=c.c_int();call('cuDeviceGetCount',c.byref(count))
        if count.value<1:raise RuntimeError('The NVIDIA driver reports no CUDA-capable GPUs. CPU-only voice support is available separately.')
        device=c.c_int();call('cuDeviceGet',c.byref(device),0)
        name=c.create_string_buffer(256);call('cuDeviceGetName',name,len(name),device)
        major=c.c_int();minor=c.c_int()
        call('cuDeviceGetAttribute',c.byref(major),75,device)
        call('cuDeviceGetAttribute',c.byref(minor),76,device)
        return {'name':name.value.decode('utf-8','replace'),'driver':version.value,'capability':(major.value,minor.value)}
    except AttributeError as exc:
        raise RuntimeError('The installed NVIDIA driver does not expose the required CUDA API. Update the driver; no voice dependencies were downloaded.') from exc


VOICE_TORCH_VERSION='2.9.1'


def select_voice_backend(hardware):
    """Conservative PyTorch 2.9.1 Windows/Linux x86 wheel compatibility matrix.

    Require the driver's reported CUDA level to meet the wheel level rather
    than relying on minor-version compatibility. A real kernel test follows.
    """
    major,minor=hardware['capability'];version=hardware['driver']
    # Official 2.9 wheels: cu130 Turing+, cu128 Volta+, cu126 Maxwell through Hopper.
    # Unknown architectures are not advertised as compatible.
    if (major,minor) in ((7,5),(8,0),(8,6),(8,7),(8,9),(9,0),(10,0),(10,3),(12,0),(12,1)) and version>=13000:
        return 'cu130'
    if (major,minor) in ((7,0),(7,2),(7,5),(8,0),(8,6),(8,7),(8,9),(9,0),(10,0),(10,3),(12,0),(12,1)) and version>=12080:
        return 'cu128'
    if major in (5,6,7,8,9) and version>=12060:
        return 'cu126'
    cuda=f'{version//1000}.{version%1000//10}'
    raise RuntimeError(f"No supported voice GPU runtime for {hardware['name']} (compute capability {major}.{minor}, driver CUDA {cuda}). Update the NVIDIA driver if available; otherwise use optional CPU-only voice support. No incompatible GPU runtime was installed.")


def voice_backend():
    return select_voice_backend(cuda_hardware())


def creative_backend():
    """Creative AI still uses its own pinned 2.7.1 wheels and storage layout."""
    hardware=cuda_hardware();major,minor=hardware['capability'];version=hardware['driver']
    if major in (5,6,7,8,9,10,12) and version>=12080:return 'cu128'
    if major in (5,6,7,8,9) and version>=11080:return 'cu118'
    raise RuntimeError(f"No compatible creative GPU runtime for {hardware['name']}. Update the driver or explicitly select CPU-only mode.")
