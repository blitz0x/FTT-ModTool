"""Shared scene-height slider; numeric entry remains the exact source of truth."""
import math
import tkinter as tk
from tkinter import ttk


def finite(value, fallback=0.):
    try:
        value=float(value)
        return value if math.isfinite(value) else fallback
    except (ValueError, TypeError, OverflowError):
        return fallback


def height_range(objects, current, plane=0., terrain=None):
    """Work in the field's coordinate system (absolute or relative to plane)."""
    zs=[finite(o.get('offset',0))-plane for o in objects]
    if terrain:
        mesh, obj=terrain
        zs.extend(finite(z)+finite(obj.get('offset',0))-plane for z in mesh.bounds[2])
    # Leave headroom above reference origins for meshes whose roofs extend up.
    if not zs:zs=[0.,512.]
    return min([current,*zs])-256., max([current,*zs])+512.


class CutawaySlider(ttk.Scale):
    def __init__(self,parent,field,enabled,bounds,changed,*,length=112,plane=None):
        self.field=field;self.enabled=enabled;self.bounds=bounds;self.changed=changed
        self.position=tk.DoubleVar(parent,finite(field.get(),180.));self.syncing=False;self.plane=plane
        super().__init__(parent,orient='horizontal',length=length,variable=self.position,command=self.slide,from_=-256,to=1024)
        self.traces=[(field,field.trace_add('write',self.sync))]
        if plane is not None:self.traces.append((plane,plane.trace_add('write',self.refresh_range)))
        self.bind('<ButtonPress-1>',self.refresh_range,add='+')
        self.bind('<Destroy>',self.cleanup,add='+')
        self.refresh_range()

    def refresh_range(self,*_):
        current=finite(self.field.get(),180.)
        lo,hi=self.bounds(current)
        self.syncing=True
        try:
            self.configure(from_=lo,to=max(lo+1,hi));self.position.set(current)
        finally:self.syncing=False

    def sync(self,*_):
        if self.syncing:return
        try:value=float(self.field.get())
        except (ValueError,TypeError):return
        if not math.isfinite(value):return
        if not float(self.cget('from'))<=value<=float(self.cget('to')):self.refresh_range()
        else:self.position.set(value)

    def slide(self,value):
        if self.syncing:return
        self.syncing=True
        try:
            # One game unit increments; manually entered fractional Z remains valid.
            v=round(float(value))
            self.enabled.set(True)
            if self.field.get()!=str(v):self.field.set(str(v))
            self.position.set(v)
            self.changed()
        finally:self.syncing=False

    def cleanup(self,event):
        if event.widget is not self:return
        for var,token in self.traces:
            try:var.trace_remove('write',token)
            except tk.TclError:pass
        self.traces=[]
