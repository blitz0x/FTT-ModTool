"""Optional local Real-ESRGAN Vulkan backend. Network only during explicit optional installation."""
import logging
import shutil, zipfile, urllib.request
from preferences import settings_path
import os, sys, platform
from pathlib import Path
import subprocess
import tempfile
import time
from concurrent.futures import CancelledError
from PIL import Image

MODEL='realesrgan-x4plus'
DOWNLOAD_BASE='https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-'

def download_url():
    if sys.platform=='win32':return DOWNLOAD_BASE+'windows.zip'
    if sys.platform.startswith('linux') and platform.machine().lower() in ('x86_64','amd64'):return DOWNLOAD_BASE+'ubuntu.zip'
    raise ValueError('Automatic upscaler installation supports Windows and x86-64 Linux. Locate a compatible executable manually.')

DOWNLOAD=DOWNLOAD_BASE+('ubuntu.zip' if sys.platform.startswith('linux') else 'windows.zip')

def managed_engine():
    name='realesrgan-ncnn-vulkan.exe' if os.name=='nt' else 'realesrgan-ncnn-vulkan'
    return settings_path().parent/'UpscaleAI'/'v1'/name

def default_engine():
    installed=managed_engine()
    if installed.is_file():return installed
    return Path(__file__).resolve().parent/'tools'/'realesrgan'/installed.name

def model_pair(model_path,exe=None):
    p=Path(model_path).expanduser().resolve() if model_path else Path(exe).parent/'models'/f'{MODEL}.param'
    if p.is_dir():p=p/f'{MODEL}.param'
    if p.suffix.lower() not in ('.param','.bin'):raise ValueError('Select the .param or .bin file of a compatible 4x NCNN model.')
    param=p.with_suffix('.param');weights=p.with_suffix('.bin')
    if not param.is_file() or not weights.is_file():raise ValueError('Missing Real-ESRGAN model files. A matching .param and .bin pair is required.')
    return param,weights

def verify_engine(path,model_path=''):
    if not path:raise ValueError('Choose or install the Real-ESRGAN executable first.')
    exe=Path(path).expanduser().resolve()
    if not exe.is_file():raise ValueError('Real-ESRGAN executable not found. Use Install upscaler or locate the executable.')
    model_pair(model_path,exe)
    return exe


def install_engine(model_path='',cancel=None,progress=None,repair=False):
    from ai_runtime import operation
    with operation():return _install_engine(model_path,cancel,progress,repair)

def _install_engine(model_path='',cancel=None,progress=None,repair=False):
    """Download official portable package into per-user storage.
    Never overwrite an external executable or selected external model."""
    if model_path:model_pair(model_path)
    exe=managed_engine();folder=exe.parent;folder.mkdir(parents=True,exist_ok=True)
    if not repair:
        try:verify_engine(exe,model_path);return str(exe)
        except ValueError:pass
    url=download_url()
    check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix='nvf-upscale-install-',dir=folder) as temp:
        tmp=Path(temp);archive=tmp/'runtime.zip'
        if progress:progress('Downloading official Real-ESRGAN portable package…')
        total=0
        with urllib.request.urlopen(url,timeout=30) as response,archive.open('wb') as out:
            while True:
                check_cancel(cancel);chunk=response.read(1024*1024)
                if not chunk:break
                total+=len(chunk)
                if progress:progress(f'Downloading Real-ESRGAN: {total/1024**2:.0f} MiB')
                if total>512*1024**2:raise ValueError('Unexpectedly large upscaler package')
                out.write(chunk)
        staged=tmp/'staged';staged.mkdir();seen=set();expanded=0
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                check_cancel(cancel)
                if item.is_dir():continue
                parts=Path(item.filename.replace('\\','/')).parts;name=parts[-1]
                if name==exe.name or name.lower().endswith('.dll'):dest=staged/name
                elif not model_path and name in (MODEL+'.param',MODEL+'.bin'):dest=staged/'models'/name
                else:continue
                if dest in seen:raise ValueError('Duplicate file in upscaler package')
                seen.add(dest);expanded+=item.file_size
                if expanded>512*1024**2:raise ValueError('Unexpectedly large extracted runtime')
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,dest.open('wb') as out:shutil.copyfileobj(src,out)
        if sys.platform.startswith('linux') and (staged/exe.name).is_file():
            (staged/exe.name).chmod(0o755)
        verify_engine(staged/exe.name,model_path)
        check_cancel(cancel)
        for f in staged.rglob('*'):
            if f.is_file():
                dest=folder/f.relative_to(staged);dest.parent.mkdir(parents=True,exist_ok=True);os.replace(f,dest)
    return str(verify_engine(exe,model_path))


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():raise CancelledError('Upscaling canceled')

def infer(image,exe,tile,cancel,model_path=''):
    from ai_runtime import operation
    with operation():return _infer(image,exe,tile,cancel,model_path)

def _infer(image,exe,tile,cancel,model_path=''):
    check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix='nvfmt-ai-') as tmp:
        inp=Path(tmp)/'input.png';out=Path(tmp)/'output.png';log=Path(tmp)/'engine.log'
        image.save(inp)
        model_dir=exe.parent/'models'
        cwd=exe.parent
        if model_path:
            # Some portable builds require a folder named models and use fixed
            # length path buffers. Stage a short alias without editing originals.
            model_dir=Path(tmp)/'models';model_dir.mkdir();cwd=Path(tmp)
            for source,ext in zip(model_pair(model_path),('param','bin')):
                destination=model_dir/f'{MODEL}.{ext}'
                try:os.link(source,destination)
                except OSError:shutil.copyfile(source,destination)
        cmd=[str(exe),'-i',str(inp),'-o',str(out),'-n',MODEL,'-m','models' if model_path else str(model_dir),'-s','4','-t',str(tile),'-f','png','-j','1:1:1']
        with log.open('wb') as f:
            from rc_runtime import external_popen, external_environment
            proc=external_popen(cmd,env=external_environment(),cwd=str(cwd),stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                while proc.poll() is None:
                    check_cancel(cancel);time.sleep(.1)
                check_cancel(cancel)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-6000));detail=f.read().decode(errors='replace')
        if proc.returncode or not out.is_file():
            logging.getLogger(__name__).error('Real-ESRGAN failed (%s): %s',proc.returncode,detail)
            raise RuntimeError(f'Real-ESRGAN failed (exit {proc.returncode}). Check the Vulkan driver and try a smaller GPU tile.\n{detail[-1200:]}')
        with Image.open(out) as im:
            if im.size!=(image.width*4,image.height*4):raise RuntimeError('Unexpected AI output dimensions; texture unchanged.')
            result=im.convert('RGB')
        if result.getbbox() is None and image.getbbox() is not None:raise RuntimeError('AI returned a black image; texture unchanged.')
        return result

def upscale(image,size,engine,tile=256,strength=75,cancel=None,progress=None,runner=None,model_path=''):
    """Bound intermediate memory with overlapping source chunks, exact target dimensions.
    A single 4x neural pass; any additional scale is conventional resampling.
    """
    if tile not in (64,128,256,512,0):raise ValueError('Invalid GPU tile size')
    if not 0<=strength<=100:raise ValueError('Invalid AI strength')
    check_cancel(cancel)
    if not strength:return image.resize(size,Image.Resampling.LANCZOS)
    exe=verify_engine(engine,model_path)
    run=runner or ((lambda im,ex,t,c:infer(im,ex,t,c,model_path)) if model_path else infer)
    image=image.convert('RGB');w,h=image.size;tw,th=size
    # Process at most 1024 + 2*48 input pixels per axis, never a giant 32K intermediate.
    step=1024;pad=48;total=((w+step-1)//step)*((h+step-1)//step);done=0
    result=Image.new('RGB',size)
    operation='AI enhancement (same size)' if image.size==size else 'AI upscaling'
    for y in range(0,h,step):
        for x in range(0,w,step):
            check_cancel(cancel)
            x1=min(w,x+step);y1=min(h,y+step);l=max(0,x-pad);t=max(0,y-pad);r=min(w,x1+pad);b=min(h,y1+pad)
            if progress:progress(f'{operation}: region {done+1}/{total}…')
            enhanced=run(image.crop((l,t,r,b)),exe,tile,cancel)
            if enhanced.size!=((r-l)*4,(b-t)*4):raise RuntimeError('Unexpected AI output dimensions')
            # Map each crop into the exact same normalized UV coordinates.
            dx0=round(x*tw/w);dx1=round(x1*tw/w);dy0=round(y*th/h);dy1=round(y1*th/h)
            box=((dx0*w/tw-l)*4,(dy0*h/th-t)*4,(dx1*w/tw-l)*4,(dy1*h/th-t)*4)
            result.paste(enhanced.resize((dx1-dx0,dy1-dy0),Image.Resampling.LANCZOS,box=box),(dx0,dy0));done+=1
    check_cancel(cancel)
    if strength<100:result=Image.blend(image.resize(size,Image.Resampling.LANCZOS),result,strength/100)
    return result
