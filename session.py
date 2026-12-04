"""Crash-safe, version-independent session and project persistence."""
from pathlib import Path
import json, os, tempfile, time, math

AUTOSAVE_INTERVAL = 60


def atomic_text(path, text):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            # Bound each UTF-8 encoding/write call so a background save does not
            # hold the GIL while encoding one enormous embedded-asset string.
            for offset in range(0,len(text),1024*1024):f.write(text[offset:offset+1024*1024])
            f.flush(); os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)


def encode(data):
    return json.dumps(data,ensure_ascii=True,separators=(',',':'),allow_nan=False)


def encode_session(data, world_text=None):
    """Reuse an already serialized world instead of traversing large assets twice."""
    if world_text is None:return encode(data)
    metadata={k:v for k,v in data.items() if k!='world'}
    return '{"world":'+world_text+','+encode(metadata)[1:]


def stamp(path):
    try:
        s=Path(path).stat(); return [s.st_mtime_ns,s.st_size]
    except FileNotFoundError: return None


def load_session(path):
    return read_session(path)[0]


def read_session(path,*,paged_terrain=False):
    """Return parsed recovery without retaining a second serialized copy."""
    from project_store import is_container,read
    if is_container(path):data=read(path,'session',paged_terrain=paged_terrain);text=None
    else:
        data=json.loads(Path(path).read_text(encoding='utf-8'));text=None
    if not isinstance(data,dict) or data.get('version')!=1: raise ValueError('Unsupported recovery session')
    return data,text


class DeferredSave:
    """Coalesce independent studio saves without serializing on each UI edit.

    The callback returns False on failure; retries are also rate limited.
    Explicit flushes (close/export) are handled by the studio itself.
    """
    def __init__(self, owner, callback, clock=time.monotonic):
        self.owner=owner;self.callback=callback;self.clock=clock
        self.due=clock()+AUTOSAVE_INTERVAL;self.job=None

    def request(self):
        if self.job is None:
            self.job=self.owner.after(max(1,math.ceil((self.due-self.clock())*1000)),self.tick)

    def tick(self):
        self.job=None
        if self.clock()<self.due:
            self.request();return
        try:ok=self.callback()
        finally:self.due=self.clock()+AUTOSAVE_INTERVAL
        if ok is False:self.request()

    def flushed(self):
        self.cancel();self.due=self.clock()+AUTOSAVE_INTERVAL

    def cancel(self):
        if self.job is not None:self.owner.after_cancel(self.job);self.job=None


def write_project(path, data, previous=None, *, expected, previous_content=None):
    from project_store import write,is_container
    if Path(path).suffix.lower()=='.ftt' or is_container(path):
        return write(path,data,previous=previous,expected=expected,previous_content=previous_content)
    # Legacy API remains available for explicit JSON compatibility exports.
    if stamp(path)!=expected:raise OSError('Project changed on disk')
    atomic_text(path,encode(data))

def write_recovery(path,data,previous=None,*,expected=...):
    from project_store import write
    if expected is ...:return write(path,data,'session',previous=previous)
    # A deleted recovery file can be rebuilt from the live detached snapshot.
    # Never reuse its old incremental baseline or overwrite a replacement.
    if expected is not None and stamp(path) is None:
        expected=None;previous=None
    return write(path,data,'session',previous=previous,expected=expected)

def backup_recovery(path,target):
    import shutil
    path=Path(path);target=Path(target);temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
            temp=Path(f.name)
            with path.open('rb') as source:shutil.copyfileobj(source,f,1024*1024)
            f.flush();os.fsync(f.fileno())
        os.replace(temp,target)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
