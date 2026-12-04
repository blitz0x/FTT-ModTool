"""FTT-owned voice installation with independently resumable model download."""
from pathlib import Path
import json
import shutil
from ai_runtime import exclusive, ensure_venv, select_voice_backend, cuda_hardware, VOICE_TORCH_VERSION
from ai_management import safe_remove
from ai_upscale import check_cancel
from preferences import settings_path
from ftt.narrative import voice_clone as clone
from creative_ai import run

DISK_GIB=10

def model_cache():return settings_path().parent/'VoiceAI'/'models'

# Download to a regular local directory rather than Hub snapshot/blob links.
# Explicit setup is online; inference remains offline. No privilege changes.
MODEL_DOWNLOAD_CODE="""import os, sys, json
from pathlib import Path
os.environ.pop('HF_HUB_OFFLINE',None)
os.environ.pop('TRANSFORMERS_OFFLINE',None)
from huggingface_hub import snapshot_download
p=Path(snapshot_download(repo_id=sys.argv[1],local_dir=sys.argv[2],local_files_only=False))
for config in (p/'config.json',p/'speech_tokenizer'/'config.json'):
    with config.open(encoding='utf-8') as f: json.load(f)
assert any(f.is_file() and f.stat().st_size>0 for f in p.glob('*.safetensors')) and any(f.is_file() and f.stat().st_size>0 for f in (p/'speech_tokenizer').glob('*.safetensors')), 'Incomplete model weights'
print('FTT_MODEL='+str(p.resolve()),flush=True)
"""

@exclusive
def install_voice(cancel,notify,model=clone.MODEL,cpu=False):
    if model!=clone.MODEL:raise ValueError('Only the managed Qwen3-TTS Base model is installed.')
    check_cancel(cancel)
    if cpu:
        backend='cpu';notify('STATUS:Preparing explicit CPU-only voice support…')
    else:
        notify('STATUS:Checking NVIDIA GPU and driver compatibility…')
        hardware=cuda_hardware();backend=select_voice_backend(hardware)
        if backend not in ('cu130','cu128','cu126'):
            raise RuntimeError('No compatible NVIDIA runtime; no CPU runtime was installed.')
        notify('STATUS:Detected '+hardware['name']+' — selecting compatible GPU support automatically.')
    folder=clone.engine_path().parent.parent
    marker=clone.ready_marker()
    constraint=folder/'ftt-torch-constraints.txt'
    # A failed download must not throw away a previously verified GPU environment.
    # A completed installation still supports an explicit clean reinstall.
    resume=not marker.exists() and clone.engine_path().is_file() and constraint.is_file()
    def stage(label,args):
        check_cancel(cancel);notify('STATUS:'+label)
        try:return run(args,cancel,notify)
        except RuntimeError as exc:
            # Preserve the package-manager error and the failed installation step.
            raise RuntimeError(label+'\n'+str(exc).replace('Creative AI operation failed:','Package or runtime operation failed:',1)) from exc
    # Isolate pip from user configuration and inherited pip environment variables.
    def pip(*args):return [py,'-I','-m','pip','--isolated','--disable-pip-version-check',*args]
    py=clone.engine_path()
    verify_wheel="""import sys, torch, torchaudio
from pathlib import Path
expected=sys.argv[1]
actual='cpu' if torch.version.cuda is None else 'cu'+torch.version.cuda.replace('.','')
assert actual==expected, f'Expected {expected} PyTorch, got {torch.__version__} ({actual})'
assert torch.__version__.split('+')[-1]==expected and torchaudio.__version__.split('+')[-1]==expected, 'Torch/audio wheel variants do not match the selected backend'
Path(sys.argv[2]).write_text('torch=='+torch.__version__+'\\n'+'torchaudio=='+torchaudio.__version__+'\\n',encoding='utf-8')
print('Verified '+torch.__version__+' / '+torchaudio.__version__,flush=True)
"""
    def validate_runtime():
        stage('Checking dependencies…',pip('check'))
        stage('Verifying installed PyTorch wheel…',[py,'-I','-c',verify_wheel,backend,str(constraint)])
        if backend!='cpu':
            notify('STATUS:Running CUDA allocation and kernel test…')
            report=clone.diagnose(str(py),cancel,notify);clone.save_diagnostic(report)
            if not report.get('ok') or 'cu'+str(report.get('cuda_build','')).replace('.','')!=backend:
                raise RuntimeError(clone.diagnostic_text(report)+'\nExpected '+backend+'; voice support was not activated. The GPU runtime failed verification. CPU was not installed.')
        else:
            stage('Checking CPU voice dependencies…',[py,'-I','-c','import torch, torchaudio, qwen_tts, librosa, soundfile; assert torch.version.cuda is None'])
    try:
        if resume:
            notify('STATUS:Checking the existing unfinished voice installation…')
            try:validate_runtime()
            except InterruptedError:raise
            except (RuntimeError,OSError,ValueError) as exc:
                notify('STATUS:Existing dependencies failed validation; creating a clean environment. '+str(exc).splitlines()[0]);resume=False
        if not resume:
            # Only remove FTT-managed dependency folders, never model files or recordings.
            for old in (settings_path().parent/'tts-env',folder):
                check_cancel(cancel)
                if old.exists():
                    notify('STATUS:Removing previous managed voice dependencies…');safe_remove(old)
            folder.mkdir(parents=True,exist_ok=True)
            if shutil.disk_usage(folder).free<DISK_GIB*1024**3:raise ValueError(f'Allow at least {DISK_GIB} GiB of free space for voice support.')
            py=ensure_venv(folder,lambda args:stage('Creating a clean voice environment…',args),cancel,notify)
            stage('Updating pip…',pip('install','--upgrade','--index-url','https://pypi.org/simple','pip'))
            index='https://download.pytorch.org/whl/'+backend
            stage('Installing '+backend+' PyTorch and torchaudio from the official wheel index…',pip('install','--upgrade','--no-cache-dir','--index-url',index,'torch=='+VOICE_TORCH_VERSION,'torchaudio=='+VOICE_TORCH_VERSION))
            stage('Checking installed PyTorch wheel and locking versions…',[py,'-I','-c',verify_wheel,backend,str(constraint)])
            stage('Installing Qwen3-TTS and audio libraries…',pip('install','--upgrade','--no-cache-dir','--index-url','https://pypi.org/simple','--constraint',str(constraint),'qwen-tts','huggingface-hub>=0.34','librosa','soundfile'))
            validate_runtime()
        else:
            notify('STATUS:Existing runtime validated. Continuing with model download; no dependency reinstall needed.')
        cache=model_cache();cache.mkdir(parents=True,exist_ok=True)
        result=stage('Downloading Qwen3-TTS Base model (ordinary files; resumes partial downloads)…',[py,'-I','-c',MODEL_DOWNLOAD_CODE,clone.MODEL,str(cache/'Qwen3-TTS-12Hz-0.6B-Base')])
        paths=[line.split('FTT_MODEL=',1)[1].strip() for line in result.splitlines() if line.startswith('FTT_MODEL=')]
        if not paths or not Path(paths[-1]).is_dir():raise RuntimeError('Model download did not return a usable local path.')
        check_cancel(cancel)
        marker.write_text(json.dumps({'schema':2,'backend':backend,'model':paths[-1]}),encoding='utf-8')
        return str(py),paths[-1]
    except Exception as exc:
        marker.unlink(missing_ok=True)
        try:
            log=settings_path().parent/'VoiceAI'/'last-install-error.txt';log.parent.mkdir(parents=True,exist_ok=True)
            log.write_text(str(exc),encoding='utf-8')
        except OSError:pass
        raise
    except BaseException:
        marker.unlink(missing_ok=True)
        raise
