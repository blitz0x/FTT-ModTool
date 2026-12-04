"""Isolated Qwen3-TTS worker.
One model and one reusable clone prompt per character; independent game WAVs.
No FTT or Tk imports in this optional environment.
"""
import json
import os
from pathlib import Path
import sys


def cuda_report(torch):
    """Report the actual interpreter's CUDA wheel, driver/init and kernel status."""
    report={'python':sys.executable,'torch':str(torch.__version__),'cuda_build':torch.version.cuda,'ok':False}
    if not torch.version.cuda:
        report['reason']='CPU-only PyTorch is installed (torch.version.cuda is None). Open Voice engine setup and install NVIDIA voice support.'
        return report
    try:
        torch.cuda.init()
        report['gpu']=torch.cuda.get_device_name(0)
        report['capability']='.'.join(map(str,torch.cuda.get_device_capability(0)))
        report['architectures']=torch.cuda.get_arch_list()
        # is_available alone does not detect missing sm_120 kernels.
        value=(torch.ones(4,device='cuda:0')+1).sum().item()
        torch.cuda.synchronize()
        if value!=8:raise RuntimeError('Unexpected CUDA test result')
        report['ok']=True;report['reason']='CUDA allocation and kernel execution passed.'
    except Exception as exc:
        report['reason']=f'CUDA initialization/kernel failed: {type(exc).__name__}: {exc}'
    return report


def diagnostics():
    import traceback
    report={'python':sys.executable,'ok':False}
    try:
        import torch
        report=cuda_report(torch)
        try:
            import torchaudio, qwen_tts, librosa, soundfile
            report['dependencies']='OK'
        except Exception as exc:
            report['ok']=False;report['dependencies']=f'{type(exc).__name__}: {exc}'
    except Exception as exc:
        report['reason']=f'PyTorch import failed: {type(exc).__name__}: {exc}'
        report['traceback']=traceback.format_exc()
    print('DIAGNOSTIC:'+json.dumps(report),flush=True)


def render(request):
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    try:import torch
    except Exception as exc:
        report={'python':sys.executable,'ok':False,'reason':f'PyTorch import failed: {type(exc).__name__}: {exc}'}
        print('DIAGNOSTIC:'+json.dumps(report),flush=True)
        raise RuntimeError('FTT_CUDA_FAILED: '+report['reason']) from exc
    def status(message): print('STATUS:'+message,flush=True)
    report=cuda_report(torch)
    print('DIAGNOSTIC:'+json.dumps(report),flush=True)
    if not report['ok'] and not request.get('allow_cpu',False):
        raise RuntimeError('FTT_CUDA_FAILED: '+report['reason']+'\nPython: '+report['python']+'\nPyTorch: '+report['torch']+' | CUDA build: '+str(report['cuda_build'])+'\nOpen Voice engine setup → Install voice support. CPU mode is opt-in.')
    import numpy as np
    import soundfile as sf
    import librosa
    from qwen_tts import Qwen3TTSModel
    device='cuda:0' if report['ok'] else 'cpu'
    device_name=report.get('gpu','CUDA')+' (CUDA '+str(report['cuda_build'])+')' if report['ok'] else 'CPU (explicitly enabled): '+report['reason']
    print('DEVICE:'+device_name,flush=True)
    status('Loading Qwen3-TTS on '+device_name+'…')
    model=Qwen3TTSModel.from_pretrained(request['model'],device_map=device,
        dtype=(torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16) if device!='cpu' else torch.float32,
        attn_implementation='sdpa',local_files_only=True)
    transcript=request['transcript'].strip()
    status('Encoding the reference voice once…')
    prompt=model.create_voice_clone_prompt(ref_audio=request['reference'],
        ref_text=transcript or None,x_vector_only_mode=not bool(transcript))[0]
    jobs=request['jobs']; total=len(jobs); completed=set(request.get('completed',[])); jobs=[j for j in jobs if j['index'] not in completed]; out=Path(request['output']); out.mkdir(exist_ok=True)
    batch_size=max(1,min(4,int(request.get('batch_size',4)))) if device!='cpu' else 1
    for start in range(0,len(jobs),batch_size):
        batch=jobs[start:start+batch_size]
        indices=', '.join(str(j['index']+1) for j in batch)
        status(f'Generating line(s) {indices} of {total}: '+batch[0]['text'][:100])
        # 12 Hz codec; allow ample headroom for normal speech but bound runaway output.
        token_limit=min(2048,max(160,max(len(j['text']) for j in batch)*5+100))
        wavs,sr=model.generate_voice_clone(text=[j['text'] for j in batch],
            language=['English']*len(batch),voice_clone_prompt=[prompt]*len(batch),max_new_tokens=token_limit)
        if len(wavs)!=len(batch) or not sr:raise RuntimeError('Voice engine returned an incomplete batch')
        for job,wav in zip(batch,wavs):
            clip=np.asarray(wav,dtype=np.float32).reshape(-1)
            if not clip.size or not np.isfinite(clip).all():raise ValueError('Empty or invalid generated audio')
            if sr!=44100:clip=librosa.resample(clip,orig_sr=sr,target_sr=44100)
            peak=float(np.max(np.abs(clip)))
            if peak<1e-6:raise ValueError('Generated audio is silent')
            if peak>.98:clip=clip*(.98/peak)
            if len(clip)*2+44>12*1024*1024:raise ValueError('Generated line exceeds the game audio size limit')
            if len(clip)>=44100*(token_limit/12):raise ValueError('Generated speech reached its safety duration limit; retry this line.')
            target=out/(str(job['index'])+'.wav');partial=out/(str(job['index'])+'.part.wav')
            sf.write(str(partial),clip,44100,subtype='PCM_16');os.replace(partial,target)
            completed.add(job['index']);print(f'PROGRESS:{len(completed)}/{total}',flush=True)
    status('Generated all requested lines.')


if __name__=='__main__':
    try:
        if sys.argv[1]=='--diagnose':diagnostics()
        else:render(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except Exception as exc:
        print('ERROR:'+str(exc),flush=True)
        raise
