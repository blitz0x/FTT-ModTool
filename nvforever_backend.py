"""Optional external NVForever CLI. No engine code, shell, or startup probes."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import subprocess
import threading
import time
import codecs

CATALOG = json.loads((Path(__file__).parent / 'nvforever_reference' / 'command_catalog.json').read_text(encoding='utf-8'))['commands']
COMMANDS = {' '.join(c['args']): c for c in CATALOG}
OUTPUT_LIMIT = 4 * 1024 * 1024

@dataclass
class Result:
    code: int
    stdout: str
    stderr: str
    stopped: str = ''
    truncated: bool = False


def fingerprint(path):
    p = Path(path).expanduser().resolve(strict=True)
    if not p.is_file():
        raise ValueError('Select a CLI executable file, not a directory.')
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return str(p), h.hexdigest()


def run_process(argv, cancel, emit, timeout=120):
    """Capture both pipes concurrently; bound memory, time, and output."""
    if cancel.is_set():
        return Result(-1, '', '', 'Cancelled')
    argv = [str(a) for a in argv]
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    p = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, creationflags=flags)
    buffers = {'stdout': [], 'stderr': []}
    clipped = threading.Event()
    def read(pipe, name):
        decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        remaining = OUTPUT_LIMIT
        try:
            while True:
                chunk = pipe.read1(8192)
                if not chunk: break
                part = chunk[:remaining]; remaining -= len(part)
                if part:
                    s = decoder.decode(part); buffers[name].append(s); emit(name,s)
                if len(part) < len(chunk): clipped.set()
            s = decoder.decode(b'', final=True)
            if s: buffers[name].append(s); emit(name,s)
        finally: pipe.close()
    readers = [threading.Thread(target=read,args=(getattr(p,n),n),daemon=True) for n in buffers]
    for t in readers:t.start()
    started = time.monotonic(); stopped = ''
    try:
        while p.poll() is None:
            if cancel.is_set(): stopped='Cancelled'
            elif time.monotonic()-started >= timeout: stopped='Timed out'
            elif clipped.is_set(): stopped='Output limit reached'
            if stopped:
                try:p.terminate()
                except ProcessLookupError:pass
                try:p.wait(timeout=1)
                except subprocess.TimeoutExpired:p.kill()
                break
            time.sleep(.035)
    finally:
        if p.poll() is None:p.kill()
        p.wait()
        for t in readers:t.join(timeout=2)
    return Result(p.returncode, ''.join(buffers['stdout']), ''.join(buffers['stderr']), stopped, clipped.is_set())


def parse_result(result, expected):
    """Accept known schema only; never discard nonzero-exit validation output."""
    if result.stopped or result.truncated:return None, 'Incomplete output; no structured result accepted.'
    if not expected:return None, 'No verified schema for this command; raw output only.'
    try:
        data, end = json.JSONDecoder().raw_decode(result.stdout.lstrip('\ufeff \t\r\n'))
    except ValueError:return None, 'No readable JSON object at start of stdout; raw output retained.'
    if not isinstance(data,dict) or data.get('schema') != expected:
        return None, f'Unrecognized or missing schema (expected {expected}); raw output retained.'
    return data, f'Validated schema identifier: {expected}. Exit code {result.code}; inspect findings, not just exit status.'


class Backend:
    """Single-worker caller owns this object. Cache help only, never inspection results."""
    def __init__(self):self.key=None;self.help={}
    def identify(self, path):
        key=fingerprint(path)
        if key!=self.key:self.key=key;self.help.clear()
        return key
    def probe(self,path,command,cancel,emit,force=False):
        key=self.identify(path)
        if command not in COMMANDS and command!='':raise ValueError('Unknown command')
        if not force and command in self.help:return self.help[command]
        self.help.pop(command,None)
        args=[key[0],*command.split(),'--help']
        emit('info',f'Arguments: {json.dumps(args,ensure_ascii=False)}\n')
        r=run_process(args,cancel,emit,timeout=15)
        if r.code==0 and not r.stopped and not r.truncated and (r.stdout.strip() or r.stderr.strip()):self.help[command]=r
        return r
    def execute(self,path,command,args,cancel,emit,timeout=120):
        if command not in COMMANDS:raise ValueError('Select a documented inspection command.')
        key=self.identify(path)
        if command not in self.help:raise ValueError('Read this command’s local help first. The executable may have changed.')
        argv=[key[0],*COMMANDS[command]['args'],*args]
        emit('info',f'Arguments: {json.dumps(argv,ensure_ascii=False)}\n')
        r=run_process(argv,cancel,emit,timeout)
        data,note=parse_result(r,COMMANDS[command]['schema']);emit('info',note+'\n')
        return r
