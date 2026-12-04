"""Optional, isolated local diffusion runtime. No network during texture editing."""
import hashlib, json, os, shutil, signal, subprocess, sys, tempfile, time, threading
from pathlib import Path
from PIL import Image, ImageChops
from preferences import settings_path
from ai_upscale import check_cancel
from creative_models import DEFAULT, family, source_for
from ai_runtime import exclusive, ensure_venv
from rc_runtime import external_popen

MODEL='stable-diffusion-v1-5/stable-diffusion-v1-5'
MODEL_URL='https://huggingface.co/'+MODEL
BACKENDS=('NVIDIA CUDA 12.8','NVIDIA CUDA 11.8','CPU only')
PROFILES=('Auto','Very low VRAM','Low VRAM','Standard')
ROOT=settings_path().parent/'CreativeAI'/'v1'
WORKER=Path(__file__).with_name('creative_worker.py').resolve()
LOCK=threading.Lock()


def runtime(backend):
    if backend not in BACKENDS:raise ValueError('Unknown creative runtime')
    return ROOT/dict(zip(BACKENDS,('cuda128','cuda118','cpu')))[backend]


def python_for(backend):
    return runtime(backend)/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def model_source(path='',model_family=DEFAULT):
    return source_for(path,model_family)


def runtime_ready(backend):
    return python_for(backend).is_file() and (runtime(backend)/'ready.json').is_file()


def model_marker(backend,source,model_family=DEFAULT):
    key=hashlib.sha256((source if model_family==DEFAULT else model_family+'|'+source).encode('utf-8')).hexdigest()
    return runtime(backend)/('model-'+key+'.json')


def ready(backend,path='',model_family=DEFAULT):
    if not runtime_ready(backend):return False
    try:source=model_source(path,model_family)
    except (ValueError,OSError):return False
    if model_marker(backend,source,model_family).is_file():return True
    # Existing v0.7.52 installations stored default model readiness here.
    try:return model_family==DEFAULT and not path and json.loads((runtime(backend)/'ready.json').read_text(encoding='utf-8')).get('model')==MODEL
    except (OSError,ValueError):return False


def reusable_local(backend,path='',model_family=DEFAULT):
    """A local checkpoint can use support cached by another prepared checkpoint.

    Legacy markers identify the family by the same hash used for their filename.
    This is an eligibility check, not a guarantee the new weights will load.
    """
    if not path or not runtime_ready(backend):return False
    try:
        source=Path(model_source(path,model_family))
        if not source.is_file() or not family(model_family).checkpoint:return False
        for marker in runtime(backend).glob('model-*.json'):
            try:
                prior=json.loads(marker.read_text(encoding='utf-8')).get('model')
                if not isinstance(prior,str) or not prior.lower().endswith('.safetensors'):continue
                if marker==model_marker(backend,prior,model_family):return True
            except (OSError,ValueError,AttributeError):continue
    except (OSError,ValueError):pass
    return False


def setup_reason(backend,path='',model_family=DEFAULT):
    if family(model_family).flux and backend=='CPU only':return 'Choose an NVIDIA backend for FLUX.'
    try:model_source(path,model_family)
    except (ValueError,OSError) as exc:return 'Model path or format invalid: '+str(exc)
    if not runtime_ready(backend):return 'Creative runtime not installed.'
    return 'Selected model needs preparation.'


def run(args,cancel,progress=None,offline=False,token=None):
    check_cancel(cancel)
    from rc_runtime import external_environment
    env=dict(external_environment(),HF_HOME=str(ROOT/'models'),HF_HUB_CACHE=str(ROOT/'models'/'hub'),HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1',PYTHONUNBUFFERED='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
    if token:env['HF_TOKEN']=token
    if offline:env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    else:
        env.pop('HF_HUB_OFFLINE',None);env.pop('TRANSFORMERS_OFFLINE',None)
    with tempfile.TemporaryDirectory(prefix='nvf-ai-log-') as temp, open(Path(temp)/'worker.log','w+b') as log, open(Path(temp)/'worker.log','rb') as reader:
        proc=external_popen([str(a) for a in args],stdout=log,stderr=subprocess.STDOUT,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
        tail=''
        try:
            while True:
                check_cancel(cancel)
                data=reader.read(65536)
                if data:
                    tail=(tail+data.decode('utf-8','replace'))[-6000:]
                    lines=tail.replace('\r','\n').splitlines()
                    if progress and lines:progress((lines[-1].replace(token,'[redacted]') if token else lines[-1])[:200])
                if proc.poll() is not None:break
                time.sleep(.2)
            reader.seek(max(0,os.fstat(log.fileno()).st_size-6000));tail=reader.read().decode('utf-8','replace')
            if token:tail=tail.replace(token,'[redacted]')
            if proc.returncode:raise RuntimeError('Creative AI operation failed:\n'+tail[-3500:])
        finally:
            if proc.poll() is None:
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                else:os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
    check_cancel(cancel)
    return tail


@exclusive
def install(backend,cancel=None,progress=None,model_path='',model_family=DEFAULT,token=None,repair=False):
    spec=family(model_family);source=model_source(model_path,model_family)
    if spec.flux and backend=='CPU only':raise ValueError('FLUX requires a compatible NVIDIA GPU in this release. Use SD 1.5 or SDXL for CPU mode.')
    with LOCK:
        check_cancel(cancel);folder=runtime(backend);folder.mkdir(parents=True,exist_ok=True)
        if not repair and ready(backend,model_path,model_family):return 'Selected creative model already prepared.'
        # Existing model weights are not copied or downloaded again. Allow space
        # for the isolated dependencies and, for checkpoints, support components.
        needed=spec.disk_gib if not model_path else 6 if not runtime_ready(backend) else 2
        if shutil.disk_usage(folder).free<needed*1024**3:raise ValueError(f'Allow at least {needed} GiB free space for setup.')
        py=python_for(backend)
        def stage(message,args):
            if progress:progress(message)
            return run(args,cancel,progress,token=token) if token and WORKER in args else run(args,cancel,progress)
        if repair or not runtime_ready(backend):
            if repair:
                from ai_management import safe_remove
                safe_remove(folder);folder.mkdir(parents=True,exist_ok=True)
            (folder/'ready.json').unlink(missing_ok=True)
            ensure_venv(folder,lambda args:stage('Creating isolated Python environment…',args),cancel,progress)
            index='https://download.pytorch.org/whl/'+dict(zip(BACKENDS,('cu128','cu118','cpu')))[backend]
            stage('Downloading PyTorch runtime…',[py,'-m','pip','install','--no-cache-dir','torch==2.7.1','torchvision==0.22.1','--index-url',index])
            stage('Installing image generation libraries…',[py,'-m','pip','install','--no-cache-dir','diffusers==0.35.2','transformers==4.55.4','accelerate==1.10.1','huggingface-hub==0.34.4','safetensors>=0.5.3,<1','Pillow>=10,<13','numpy<2.3'])
            stage('Checking image runtime…',[py,'-c','import torch, torchvision, diffusers, transformers; print(torch.__version__)'+('; assert torch.cuda.is_available(), "CUDA unavailable; select CPU mode or check NVIDIA driver"; torch.ones(1,device="cuda").cpu()' if backend!='CPU only' else '; assert torch.version.cuda is None')])
            (folder/'ready.json').write_text(json.dumps({'backend':backend}),encoding='utf-8')
        if spec.flux and not (folder/'flux-deps.json').is_file():
            stage('Installing FLUX tokenizer support…',[py,'-m','pip','install','--no-cache-dir','sentencepiece>=0.2,<1','protobuf>=4,<7'])
            (folder/'flux-deps.json').write_text('{}',encoding='utf-8')
        extra=[] if model_family==DEFAULT else [model_family]
        if model_path:stage('Checking local model and retrieving required support components…',[py,WORKER,'prepare',source,backend,*extra])
        else:stage(f'Downloading {model_family} model…',[py,WORKER,'download',*extra])
        check_cancel(cancel)
        model_marker(backend,source,model_family).write_text(json.dumps({'model':source,'backend':backend}),encoding='utf-8')
        return 'Selected creative model ready for local generation.'


@exclusive
def generate(image,settings,cancel=None,progress=None,mask_image=None):
    backend=settings.creative_backend;model_family=settings.creative_family;spec=family(model_family)
    prepared=ready(backend,settings.creative_model,model_family)
    if not prepared and not reusable_local(backend,settings.creative_model,model_family):raise ValueError('Install the optional creative model in Texture Remaster Studio first.')
    if settings.creative_profile not in PROFILES:raise ValueError('Unknown creative performance profile')
    with LOCK,tempfile.TemporaryDirectory(prefix='nvf-creative-') as folder:
        check_cancel(cancel);folder=Path(folder);src=folder/'input.png';dst=folder/'output.png';cfg=folder/'job.json'
        # Never write the full 8K source to the generator; retain original layout via normalized coordinates.
        scale=min(1,spec.edges[-1]/max(image.size)) if mask_image is None else min(spec.edges[-1],max(spec.edges[0],max(image.size)))/max(image.size);source=image.resize(tuple(max(1,round(n*scale)) for n in image.size),Image.Resampling.LANCZOS);source.save(src)
        config=dict(model=model_source(settings.creative_model,model_family),family=model_family,backend=backend,profile=settings.creative_profile,prompt=settings.prompt[:600],preset=settings.preset,creativity=settings.creativity,full=settings.mode=='Full Retexture',seed=settings.seed)
        if mask_image is not None:
            if mask_image.size!=image.size:raise ValueError('AI mask dimensions must match source.')
            # Hard inference mask; exact soft coverage is reapplied to the output layer by the editor.
            mask_image.convert('L').resize(source.size,Image.Resampling.BILINEAR).point(lambda x:255 if x else 0).save(folder/'mask.png')
            config['masked']=True
        cfg.write_text(json.dumps(config),encoding='utf-8')
        if progress:progress('Generating local texture…')
        try:info=run([python_for(backend),WORKER,'generate',src,dst,cfg],cancel,progress,offline=True)
        except RuntimeError as exc:
            if 'out of memory' in str(exc).lower():raise RuntimeError('Not enough GPU/system memory. Select Very low VRAM, close other GPU applications, or install CPU mode. Source unchanged.') from exc
            if not prepared:raise RuntimeError('New checkpoint could not use cached support. Click Prepare creative AI to verify it and retrieve missing support files. If preparation fails, check model family compatibility.\n'+str(exc)) from exc
            raise
        if progress and info.strip():progress(info.strip().splitlines()[-1][:200])
        with Image.open(dst) as out:
            if not 0<out.width<=spec.edges[-1] or not 0<out.height<=spec.edges[-1]:raise ValueError('Invalid generated image dimensions')
            result=out.convert('RGB')
        if not prepared:
            try:model_marker(backend,config['model'],model_family).write_text(json.dumps({'model':config['model'],'backend':backend}),encoding='utf-8')
            except OSError:pass # generation succeeded; a marker failure must not lose it
        return result


def composite(source,generated,preserve,cancel=None):
    """Transfer the generated low-res color delta, retaining source high frequencies.
    Stripe compositing bounds temporary high-resolution memory use."""
    if preserve==100:return source
    small=source.resize(generated.size,Image.Resampling.LANCZOS)
    # Signed delta encoded around 128. Clipping is bounded; no global random noise.
    delta=ImageChops.subtract(generated,small,offset=128)
    w,h=source.size;result=Image.new('RGB',(w,h))
    for y in range(0,h,256):
        check_cancel(cancel);end=min(h,y+256)
        patch=delta.resize((w,end-y),Image.Resampling.BILINEAR,box=(0,y*delta.height/h,delta.width,end*delta.height/h))
        original=source.crop((0,y,w,end));changed=ImageChops.add(original,patch,offset=-128)
        result.paste(Image.blend(changed,original,preserve/100),(0,y))
    return result
