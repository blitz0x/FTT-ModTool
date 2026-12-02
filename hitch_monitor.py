"""Low-overhead wall-clock timings for intermittent UI/render stalls."""
from collections import deque
from functools import wraps
from time import perf_counter
from diagnostics import log

class HitchMonitor:
    def __init__(self, clock=perf_counter):
        self.clock=clock; self.recent=deque(maxlen=32); self.count=0; self.last_logged={}; self.worst=0.

    def record(self, name, seconds, threshold=.050, detail=''):
        if seconds < threshold:return
        now=self.clock(); ms=seconds*1000; self.count+=1; self.worst=max(self.worst,ms)
        self.recent.append((now,name,ms,detail))
        # A persistently slow renderer must not flood disk logs on every frame.
        if now-self.last_logged.get(name,-float('inf'))>=1.:
            self.last_logged[name]=now
            log.info('HITCH | %s | %.1f ms | %s',name,ms,detail)

    def summary(self):
        now=self.clock()
        return [f'Hitch samples: {self.count:,} | worst {self.worst:.1f} ms', *[
            f'{max(0,now-t):.1f}s ago: {name} — {ms:.1f} ms'+(f' ({detail})' if detail else '')
            for t,name,ms,detail in list(self.recent)[-8:][::-1]]]

monitor=HitchMonitor()

def timed(name, detail=None):
    def decorate(fn):
        @wraps(fn)
        def wrapped(self,*args,**kwargs):
            start=perf_counter()
            try:return fn(self,*args,**kwargs)
            finally:
                elapsed=perf_counter()-start
                if elapsed>=.050:
                    try: info=detail(self) if detail else ''
                    except Exception:info=''
                    monitor.record(name,elapsed,detail=info)
        return wrapped
    return decorate

class LoopProbe:
    """Measure dispatch lateness rather than treating idle time as a dropped frame."""
    def __init__(self, root, recorder=monitor, interval=100):
        self.root=root;self.recorder=recorder;self.interval=interval;self.job=None;self.due=0.;self.schedule()
    def schedule(self):
        self.due=self.recorder.clock()+self.interval/1000
        self.job=self.root.after(self.interval,self.tick)
    def tick(self):
        self.job=None
        self.recorder.record('UI dispatch late',self.recorder.clock()-self.due,threshold=.075)
        self.schedule()
    def close(self):
        if self.job is not None:self.root.after_cancel(self.job);self.job=None


def interacting(app):
    if any(getattr(app,k,None) for k in ('stroke','camera_drag','transform_drag','group_drag','geck_gesture','inline_drag')):return True
    if getattr(getattr(app,'camera_keys',None),'keys',None):return True
    locations=getattr(app,'locations',None)
    if locations is not None and locations.visible_original() and locations.busy():return True
    for key in ('interior_window','game_preview_window'):
        w=getattr(app,key,None)
        if w is None or not w.winfo_exists():continue
        if any(getattr(w,k,None) for k in ('drag','look_pos','keys')) or getattr(getattr(w,'camera_keys',None),'keys',None):return True
    return False


def mark_editor_priority(app, seconds=.22):
    """Let the primary editor settle before optional UI-thread work resumes."""
    app._editor_priority_until=perf_counter()+seconds


def editor_priority(app):
    return perf_counter()<getattr(app,'_editor_priority_until',0.)
