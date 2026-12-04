"""Read-only optional AI discovery. Never installs packages or imports torch."""
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from preferences import read_settings, settings_path
from creative_models import DEFAULT, FAMILIES
from creative_ai import BACKENDS, runtime_ready, ready, reusable_local
from ai_upscale import default_engine, verify_engine

NOTICE = 'AI is optional. Normal modding, material painting and conventional remastering do not need AI downloads. Local AI may be unavailable or slow on some computers.'
UPSCALE_NOTE = 'Real-ESRGAN requires a compatible Vulkan GPU and driver. A detected driver or installed executable does not guarantee successful inference.'
CREATIVE_NOTE = 'Creative AI requires a separate runtime and model weights. NVIDIA CUDA is the supported GPU generation backend; SD 1.5 and SDXL also offer a potentially very slow CPU mode. FLUX/Krea require a compatible NVIDIA GPU with BF16 support and substantial RAM/VRAM.'

def _command(name,args):
    exe=shutil.which(name)
    if not exe:return None
    try:
        result=subprocess.run([exe,*args],capture_output=True,text=True,errors='replace',timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return result.stdout.strip() if result.returncode==0 else None
    except (OSError,subprocess.TimeoutExpired):return None

def hardware_report(path=None):
    path=Path(path or settings_path()).parent
    lines=[f'{platform.system()} / {platform.machine()} • Python {platform.python_version()} ({64 if sys.maxsize>2**32 else 32}-bit)']
    lines.append('Optional AI setup provisions compatible 64-bit Python 3.12 if needed; the editor does not need system Python.')
    gpu=_command('nvidia-smi',['--query-gpu=name,memory.total,driver_version,compute_cap','--format=csv,noheader'])
    if not gpu:gpu=_command('nvidia-smi',['--query-gpu=name,memory.total,driver_version','--format=csv,noheader'])
    lines.append('NVIDIA driver report (VRAM MiB, driver, compute capability if available):\n'+gpu[:1800] if gpu else 'NVIDIA CUDA hardware not verified (nvidia-smi unavailable or failed). This is not proof that a GPU is absent.')
    vulkan=_command('vulkaninfo',['--summary'])
    if vulkan:
        devices=[line.strip() for line in vulkan.splitlines() if 'deviceName' in line or 'deviceType' in line]
        lines.append('Vulkan report: '+('; '.join(devices)[:1400] if devices else 'loader responded; device compatibility unknown.'))
    else:lines.append('Vulkan hardware not verified (vulkaninfo unavailable or failed).')
    while not path.exists() and path!=path.parent:path=path.parent
    try:lines.append(f'Free space on AI storage volume: {shutil.disk_usage(path).free/1024**3:.1f} GiB.')
    except OSError:lines.append('Free space could not be checked.')
    lines.append('Detection only — no inference was run. Driver, model, RAM and VRAM compatibility must still be tested.')
    return '\n\n'.join(lines)

def installation_report(path=None):
    prefs=read_settings(Path(path or settings_path()))
    try:verify_engine(prefs.get('ai_upscale_engine') or default_engine(),prefs.get('upscale_model_path',''));up='Executable and model files found (hardware untested).'
    except (ValueError,OSError,TypeError):up='Not configured or required files missing. Conventional upscale is available.'
    backend=prefs.get('creative_backend',BACKENDS[0]);backend=backend if backend in BACKENDS else BACKENDS[0]
    fam=prefs.get('creative_family',DEFAULT);fam=fam if fam in FAMILIES else DEFAULT
    paths=prefs.get('creative_family_paths',{});paths=paths if isinstance(paths,dict) else {}
    model=paths.get(fam,prefs.get('creative_model_path','') if fam==DEFAULT else '') or ''
    try:prepared=ready(backend,model,fam) or reusable_local(backend,model,fam)
    except (ValueError,OSError,TypeError):prepared=False
    state='Model preparation recorded (inference untested).' if prepared else 'Model not prepared.'
    runtimes=', '.join(b for b in BACKENDS if runtime_ready(b)) or 'None found'
    from ai_management import components
    managed='\n'.join(f'{name}: '+('Files present' if folder.exists() else 'Not installed') for name,folder in components().items())
    return f'Managed components (files only):\n{managed}\n\nReal-ESRGAN: {up}\n\nCreative runtimes found: {runtimes}\nSelected: {fam} / {backend}. {state}'
