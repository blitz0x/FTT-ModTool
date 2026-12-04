"""Reusable local clone library and transactional Sound Studio generation."""
from copy import deepcopy
import json
import hashlib
import time
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import wave
from preferences import settings_path,read_settings,update_settings
from rc_runtime import external_environment, external_popen
from ai_runtime import exclusive
from ftt.narrative.dialogue_voice import attach,wav_info

MODEL='Qwen/Qwen3-TTS-12Hz-0.6B-Base'
KEY='voice_clone_library'


def root():return settings_path().parent/'voices'

RUNTIME_NAME='tts-env-v2'

def engine_path():
    return root().parent/RUNTIME_NAME/('Scripts/python.exe' if os.name=='nt' else 'bin/python')

def ready_marker():return engine_path().parent.parent/'ftt-voice-ready.json'

def installed():
    try:
        marker=json.loads(ready_marker().read_text(encoding='utf-8'))
        return (marker.get('schema')==2 and marker.get('backend') in ('cu130','cu128','cu126','cu118','cpu')
                and engine_path().is_file() and Path(marker['model']).is_dir())
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False

def configuration():
    # Only the FTT-managed interpreter and model are selected. Ignore legacy settings.
    model=MODEL
    if installed():model=json.loads(ready_marker().read_text(encoding='utf-8'))['model']
    return str(engine_path()),str(model)

def diagnose(python,cancel,notify=lambda _:None):
    lines=[]
    def receive(line):
        if line.startswith('DIAGNOSTIC:'):lines.append(json.loads(line.split(':',1)[1]))
        else:notify(line)
    try:run_command(worker_command(python,'--diagnose'),cancel,receive,startup_timeout=90)
    except InterruptedError:raise
    except Exception as exc:return {'python':str(python),'ok':False,'reason':str(exc)}
    return lines[-1] if lines else {'python':str(python),'ok':False,'reason':'No diagnostic result returned.'}


def diagnostic_text(report):
    return '\n'.join(f'{label}: {report[key]}' for key,label in [('python','Python'),('torch','PyTorch'),('cuda_build','CUDA wheel'),('gpu','GPU'),('capability','Compute capability'),('architectures','Supported architectures'),('reason','Result'),('dependencies','Dependencies')] if key in report)


def save_diagnostic(report):
    path=settings_path().parent/'VoiceAI'/'last-diagnostic.txt';path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(diagnostic_text(report),encoding='utf-8');return path


def library():
    entries=read_settings(settings_path()).get(KEY,{})
    return {k:v for k,v in entries.items() if valid_id(k) and isinstance(v,dict) and isinstance(v.get('name'),str) and isinstance(v.get('transcript'),str)} if isinstance(entries,dict) else {}

def valid_id(key):return isinstance(key,str) and bool(re.fullmatch(r'[0-9a-f]{32}',key))

def reference(key):
    if not valid_id(key):raise ValueError('Invalid cloned voice identity')
    return root()/(key+'.wav')

def register(name,source,transcript=''):
    name=name.strip();source=Path(source)
    if not name:raise ValueError('Enter a voice name.')
    if source.stat().st_size>32*1024*1024:raise ValueError('Reference WAV must be under 32 MiB.')
    try:
        with wave.open(str(source),'rb') as wav:
            seconds=wav.getnframes()/wav.getframerate()
            if not 1<=seconds<=60:raise ValueError('Use a clean speech sample between 1 and 60 seconds (5–15 recommended).')
            if len(wav.readframes(wav.getnframes()))!=wav.getnframes()*wav.getnchannels()*wav.getsampwidth():raise ValueError('Reference WAV is truncated.')
    except (wave.Error,EOFError) as exc:raise ValueError('Choose a PCM WAV reference recording.') from exc
    entries=library();key=uuid.uuid4().hex;dest=reference(key);dest.parent.mkdir(parents=True,exist_ok=True)
    try:
        shutil.copyfile(source,dest)
        entries[key]=dict(name=name,transcript=transcript.strip())
        update_settings(settings_path(),**{KEY:entries})
    except Exception:
        dest.unlink(missing_ok=True);raise
    return key


def validate_assignment(npc):
    if 'cloned_voice' in npc and not valid_id(npc['cloned_voice']):raise ValueError('Invalid cloned voice assignment')


def eligible(rows):
    """Only spoken responses with a supported text-to-speech output route."""
    return [r for r in rows if r.editable and r.topic['response'].strip() and
        not (r.source is not None and 'Saved take (outside current filter)' in r.context)]


def request_for(rows,key,model,out):
    entry=library().get(key);path=reference(key)
    if entry is None or not path.is_file():raise ValueError('The assigned voice reference is missing. Register or select a voice again.')
    return dict(model=model,reference=str(path.resolve()),transcript=entry['transcript'],output=str(out),
        jobs=[dict(index=i,text=r.topic['response']) for i,r in enumerate(rows)])


def apply_generated(snapshot,rows,folder):
    """No live project edits: all clips must pass validation before commit."""
    from ftt.narrative.inherited_voice import set_take
    draft=deepcopy(snapshot)
    # All jobs target one character; never permit duplicate INFO replacements.
    if len({r.npc_key for r in rows})>1 or len({r.key for r in rows})!=len(rows):raise ValueError('Voice batch must contain unique lines for one character')
    if len(eligible(rows))!=len(rows):raise ValueError('Voice batch contains a read-only or non-verbal line')
    private=[r for r in rows if r.key[0]=='private']
    if private:
        from ftt.narrative.private_voice import prepare
        takes=prepare(draft,private[0].npc_key,private)
    for i,row in enumerate(rows):
        path=Path(folder)/(str(i)+'.wav')
        if path.stat().st_size>12*1024*1024:raise ValueError('Generated WAV exceeds the game audio size limit')
        raw=path.read_bytes();topic=deepcopy(row.topic);attach(topic,raw)
        kind,a,b,*_=row.key
        if kind=='private':
            from ftt.narrative.private_voice import key as take_key
            k=take_key(row.source.id,row.number);takes[k]={t:deepcopy(topic[t]) for t in ('response','speaker','voice_audio')}
        elif kind=='inherited':
            saved=snapshot['npcs'][a].get('inherited_voice',{}).get(str(row.source.id))
            set_take(draft,a,row.source,row.number,row.original_text,saved,topic)
        elif kind=='role':draft['npcs'][a].setdefault('role_voice',{})[b]=topic['voice_audio']
        elif kind=='topic':draft['quests'][a]['topics'][b]['voice_audio']=topic['voice_audio']
        else:raise ValueError('Unknown voice line type')
    return draft


def worker_command(python,request):
    if not Path(python).is_file():raise ValueError('Voice engine not installed. Open Voice engine setup to install it.')
    return [python,'-I','-u',str(Path(__file__).with_name('clone_worker.py')),str(request)]


class VoiceTimeout(RuntimeError):pass


def run_command(command,cancel,notify,*,startup_timeout=600,chunk_timeout=300):
    """Watch meaningful worker progress, not arbitrary log traffic."""
    from queue import Queue,Empty
    from threading import Thread
    env=external_environment();env['PYTHONIOENCODING']='utf-8';env['PYTHONUNBUFFERED']='1'
    p=external_popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,
        text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    q=Queue()
    def read():
        for line in p.stdout:q.put(line.rstrip())
        q.put(None)
    Thread(target=read,daemon=True).start();tail=[];cuda_failure=None
    last=time.monotonic();limit=startup_timeout;stage="Starting voice engine"
    try:
        while True:
            if cancel.is_set():raise InterruptedError('Cancelled; completed batch recordings are retained for resume.')
            if time.monotonic()-last>limit:raise VoiceTimeout(f"No voice progress for {limit:g} seconds: {stage}")
            try:line=q.get(timeout=.1)
            except Empty:continue
            if line is None:break
            if line.startswith(("STATUS:","PROGRESS:")):
                last=time.monotonic();stage=line.split(":",1)[1]
                if line.startswith("STATUS:Generating") or line.startswith("PROGRESS:"):limit=chunk_timeout
            if line.startswith('DIAGNOSTIC:'):
                try:save_diagnostic(json.loads(line.split(':',1)[1]))
                except (OSError,ValueError):pass
            if 'FTT_CUDA_FAILED:' in line:cuda_failure=line
            tail.append(line);tail=tail[-20:];notify(line)
        if p.wait(timeout=15):raise RuntimeError(((cuda_failure+'\n') if cuda_failure else '')+('\n'.join(tail) or 'Voice engine failed.'))
        if cancel.is_set():raise InterruptedError('Cancelled; completed batch recordings are retained for resume.')
    finally:
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        p.stdout.close()


def checkpoint_path(rows,key,python,model):
    """Isolate incomplete batches by actor, exact dialogue, sample and model."""
    entry=library().get(key)
    if entry is None:raise ValueError('The assigned voice is missing.')
    identity=dict(version=1,voice=key,reference=hashlib.sha256(reference(key).read_bytes()).hexdigest(),
        transcript=entry['transcript'],python=str(python),model=str(model),
        lines=[(r.npc_key,r.key,r.topic['response'],r.topic['speaker']) for r in rows])
    token=hashlib.sha256(json.dumps(identity,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
    return root().parent/'VoiceAI'/'pending-batches'/token


def completed_indices(out,count):
    valid=[]
    for i in range(count):
        path=Path(out)/(str(i)+'.wav')
        if not path.exists():continue
        try:
            if path.stat().st_size>12*1024*1024:raise ValueError('Oversized WAV')
            wav_info(path.read_bytes());valid.append(i)
        except (OSError,ValueError):path.unlink(missing_ok=True)
    return valid


def finish_checkpoint(rows,key,python,model):
    try:shutil.rmtree(checkpoint_path(rows,key,python,model),ignore_errors=True)
    except (OSError,ValueError):pass


@exclusive
def generate(snapshot,rows,key,python,model,cancel,notify,preview=False):
    with tempfile.TemporaryDirectory(prefix='ftt-voice-') as folder:
        folder=Path(folder);out=folder/'wav' if preview else checkpoint_path(rows,key,python,model);request=folder/'request.json'
        out.mkdir(parents=True,exist_ok=True)
        payload=request_for(rows,key,model,out)
        payload['allow_cpu']=bool(installed() and json.loads(ready_marker().read_text(encoding='utf-8')).get('backend')=='cpu' and read_settings(settings_path()).get('voice_clone_allow_cpu',False))
        for attempt in range(2):
            if cancel.is_set():raise InterruptedError('Cancelled; completed batch recordings are retained for resume.')
            completed=completed_indices(out,len(rows))
            if completed:notify(f'PROGRESS:{len(completed)}/{len(rows)}');notify(f'STATUS:Resuming with {len(completed)} completed recordings…')
            if len(completed)==len(rows):break
            payload['completed']=completed
            if attempt:payload['batch_size']=1
            request.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
            try:
                run_command(worker_command(python,request),cancel,notify)
                break
            except VoiceTimeout:
                if attempt:raise VoiceTimeout('Voice engine stalled again. Completed recordings are retained; use Generate again to resume. Check the displayed device and repair the voice engine if needed.')
                notify('STATUS:Voice engine stalled; restarting with single-line generation…')
        if cancel.is_set():raise InterruptedError('Cancelled; completed batch recordings are retained for resume.')
        if preview:
            raw=(out/'0.wav').read_bytes();wav_info(raw);return raw
        notify('STATUS:Validating and attaching generated game WAVs…')
        return apply_generated(snapshot,rows,out)
