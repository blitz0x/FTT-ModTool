"""Shared, elapsed-time camera translation for orthographic scene editors."""
import math
import time
import tkinter as tk
from hotkeys import shortcut_modified, SHIFT_MASK

DIRECTIONS = {'w':'forward','up':'forward','s':'back','down':'back',
              'a':'left','left':'left','d':'right','right':'right',
              'prior':'ascend','next':'descend','page_up':'ascend','page_down':'descend'}
SHIFT_KEYS = {'shift_l','shift_r'}
DEFAULT_SPEED_PERCENT = 100
MIN_SPEED_PERCENT = 5
MAX_SPEED_PERCENT = 500
SPEED_STEP = 5
DEFAULT_BOOST = 3.0
SMOOTHING = {'Off':0., 'Light':.035, 'Normal':.065, 'Strong':.12}
UPDATE_MS = 16


def speed_percent(value):
    try:
        n = float(value)
        if not math.isfinite(n):return DEFAULT_SPEED_PERCENT
        return max(MIN_SPEED_PERCENT, min(MAX_SPEED_PERCENT, round(n/SPEED_STEP)*SPEED_STEP))
    except (TypeError, ValueError, OverflowError):return DEFAULT_SPEED_PERCENT


def boost_value(value):
    try:
        n=float(value)
        if math.isfinite(n):return max(1.,min(8.,n))
    except (TypeError,ValueError,OverflowError):pass
    return DEFAULT_BOOST


def smoothing_value(value):
    return value if isinstance(value,str) and value in SMOOTHING else 'Normal'


def direction(keys):
    directions = {DIRECTIONS[k] for k in keys if k in DIRECTIONS}
    v = (int('right' in directions)-int('left' in directions),
         int('forward' in directions)-int('back' in directions),
         int('ascend' in directions)-int('descend' in directions))
    length=math.sqrt(sum(n*n for n in v))
    return tuple(n/length for n in v) if length else (0.,0.,0.)


def displacement(camera, delta):
    """Apply local camera-plane travel in screen units, adaptive to zoom."""
    r,f,z=(n/max(1e-9,camera.scale) for n in delta)
    if not (r or f or z):return False
    c,s,_,_=camera.axes()
    x=camera.x+r*c-f*s;y=camera.y+r*s+f*c
    h=camera.z+z/max(1e-9,camera.exaggeration)
    if not getattr(camera,'unbounded',False):
        x=max(-camera.extent,min(2*camera.extent,x));y=max(-camera.extent,min(2*camera.extent,y))
    changed=(x,y,h)!=(camera.x,camera.y,camera.z)
    camera.x,camera.y,camera.z=x,y,h
    return changed


def translate(camera, keys, dt, pixels_per_second=320):
    if dt<=0:return False
    return displacement(camera,tuple(n*pixels_per_second*dt for n in direction(keys)))


class Motion:
    """Exact exponential integration: acceleration remains consistent at different FPS."""
    def __init__(self):self.reset()
    def reset(self):self.velocity=(0.,0.,0.)
    @property
    def moving(self):return any(abs(v)>1 for v in self.velocity)
    def advance(self,target,dt,tau):
        if dt<=0:return (0.,0.,0.)
        if tau<=0:
            self.velocity=tuple(target);return tuple(v*dt for v in target)
        # Faster braking than acceleration keeps precise edits from feeling floaty.
        if not any(target):tau*=.30
        decay=math.exp(-dt/tau);integral=-math.expm1(-dt/tau)*tau
        delta=tuple(t*dt+(v-t)*integral for v,t in zip(self.velocity,target))
        self.velocity=tuple(t+(v-t)*decay for v,t in zip(self.velocity,target))
        if not any(target) and not self.moving:self.reset()
        return delta


class CameraMovement:
    def __init__(self, canvas, camera, enabled, busy, changed, speed=lambda:DEFAULT_SPEED_PERCENT,
                 boost=lambda:DEFAULT_BOOST,smoothing=lambda:'Normal'):
        self.canvas=canvas;self.camera=camera;self.enabled=enabled;self.busy=busy;self.changed=changed
        self.speed=speed;self.boost=boost;self.smoothing=smoothing;self.motion=Motion()
        self.keys=set();self.timer=None;self.last=0.;self.releases={};self.shift_keys=set();self.shift=False
        canvas.bind('<Destroy>',lambda e:self.stop(),add='+')
        canvas.bind('<FocusOut>',lambda e:self.stop(),add='+')
        # A coast must never move the camera under a newly started pointer edit.
        canvas.bind('<ButtonPress-1>',lambda e:self.cancel_coast(),add='+')

    def cancel_coast(self):
        self.motion.reset()
        if not self.keys:self.cancel_timer()

    def cancel_timer(self):
        if self.timer is not None:
            try:self.canvas.after_cancel(self.timer)
            except tk.TclError:pass
            self.timer=None

    def press(self,event):
        k=event.keysym.lower()
        if k in SHIFT_KEYS:
            self.shift_keys.add(k);self.shift=True
            # GECK also uses Shift alone for orbit. Do not consume it.
            return False
        if k not in DIRECTIONS or shortcut_modified(event.state,allow_shift=True) or not self.enabled():return False
        self.shift=bool(event.state&SHIFT_MASK or self.shift_keys)
        if k in self.releases:self.canvas.after_cancel(self.releases.pop(k))
        self.keys.add(k)
        if self.timer is None:
            self.last=time.monotonic();self.timer=self.canvas.after(UPDATE_MS,self.tick)
        return True

    def release(self,event):
        k=event.keysym.lower()
        if k in SHIFT_KEYS:
            self.shift_keys.discard(k);self.shift=bool(self.shift_keys)
            return False
        if k not in self.keys:return False
        # X11 repeat generates release/press pairs; defer to idle.
        if k not in self.releases:self.releases[k]=self.canvas.after_idle(lambda:self.finish_release(k))
        return True

    def finish_release(self,k):
        self.releases.pop(k,None);self.keys.discard(k)
        if not self.keys and (not self.motion.moving or self.busy() or not SMOOTHING[smoothing_value(self.smoothing())]):
            self.cancel_timer();self.motion.reset()

    def stop(self):
        for token in list(self.releases.values()):
            try:self.canvas.after_cancel(token)
            except tk.TclError:pass
        self.cancel_timer();self.keys.clear();self.releases.clear();self.shift_keys.clear();self.shift=False;self.motion.reset()

    def tick(self):
        self.timer=None
        if (not self.keys and not self.motion.moving) or not self.enabled():self.stop();return
        try:
            if self.canvas.focus_get()!=self.canvas:self.stop();return
        except tk.TclError:self.stop();return
        now=time.monotonic();dt=max(0,min(.10,now-self.last));self.last=now
        if self.busy():self.motion.reset()
        else:
            speed=320*speed_percent(self.speed())/100*(boost_value(self.boost()) if self.shift else 1.)
            target=tuple(n*speed for n in direction(self.keys))
            delta=self.motion.advance(target,dt,SMOOTHING[smoothing_value(self.smoothing())])
            if displacement(self.camera(),delta):self.changed()
        if self.keys or self.motion.moving:self.timer=self.canvas.after(UPDATE_MS,self.tick)
