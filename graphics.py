"""Application graphics policy and reusable GPU presentation for Tk viewports.
Native presentation is opt-in, per-canvas failure is latched until settings change.
The shared offscreen renderer remains authoritative for picking and readback.
"""
import os, sys, time, weakref
import tkinter as tk
from tkinter import ttk
from diagnostics import log


def native_supported():
    return sys.platform == 'win32' and os.environ.get('NVF_SOFTWARE') != '1'


class GraphicsPolicy:
    def __init__(self, app):
        self.app = app
        self.views = weakref.WeakSet()
        self.legacy = weakref.WeakSet()
    def changed(self):
        for view in list(self.views):
            view.reset()
            if view.canvas.winfo_exists() and view.canvas.winfo_ismapped():view.redraw()
        for view in list(self.legacy):
            if view.winfo_exists():view.sync_global_graphics()
    def close(self):
        for view in list(self.views):view.close()
        for view in list(self.legacy):view.close_native()
    def summary(self):
        return [f'{v.label}: {v.status}' + (f' · {v.ms:.1f} ms/frame (~{1000/v.ms:.0f} FPS render estimate)'  if v.ms else '') + (f' · {v.error}' if v.error else '') for v in list(self.views) if v.canvas.winfo_exists() and v.canvas.winfo_ismapped()] + [f'Original room / arrival: {v.backend.get()}' for v in list(self.legacy) if v.winfo_exists() and v.winfo_ismapped()]


class Presentation:
    def __init__(self, canvas, redraw, label='3D preview', compatible=True):
        self.canvas=canvas;self.redraw=redraw;self.label=label;self.compatible=compatible
        self.surface=None;self.renderer=None;self.error='';self.status='Not rendered';self.ms=0.;self.started=0.
        root=canvas._root();self.policy=getattr(root,'graphics_policy',None)
        if self.policy:self.policy.views.add(self)
        canvas.bind('<Destroy>',self.destroyed,add='+')
        canvas.bind('<Unmap>',self.unmapped,add='+')
        canvas.bind('<Map>',lambda e: self.redraw() if e.widget is canvas else None,add='+')
    def destroyed(self,event):
        if event.widget is self.canvas:
            self.close()
            if self.policy:self.policy.views.discard(self)
    def unmapped(self,event):
        if event.widget is self.canvas:self.close()
    def close(self):
        s=self.surface;self.surface=None
        if s:
            try:s.close()
            except Exception:log.exception('Closing native surface: %s',self.label)
    def reset(self):
        self.close();self.error='';self.status='Not rendered';self.ms=0.
    def effective_renderer(self, fallback):
        if self.policy:
            app=self.policy.app
            return app.renderer if app.use_gl.get() else None
        return fallback
    def start(self, renderer):
        self.started=time.perf_counter();self.renderer=renderer
        a=self.policy.app if self.policy else None
        wanted=bool(a and a.native_allowed and a.use_direct.get() and a.use_gl.get() and self.compatible and renderer and not self.error and self.canvas.winfo_ismapped())
        if not wanted:self.close()
        if wanted and not self.surface:
            try:
                from direct_view import DirectView
                self.surface=DirectView(self.canvas,renderer,self.redraw)
            except Exception as exc:self.failed(exc)
        self.status='Native' if self.surface else 'OpenGL / readback' if renderer else 'Software'
        if a and a.use_direct.get() and not self.compatible and renderer:self.status+=' (interactive overlay compatibility)'
        return bool(self.surface)
    def failed(self,exc):
        self.error=str(exc);log.exception('Native fallback: %s',self.label);self.close();self.status='OpenGL / readback'
    def finish(self,w,h,readback):
        """Called after all overlays are drawn; never re-enter Tk's event loop here."""
        if self.surface:
            try:self.surface.present(w,h)
            except Exception as exc:self.failed(exc);readback()
        self.ms=(time.perf_counter()-self.started)*1000
    def software(self):
        self.close();self.status='Software';self.ms=(time.perf_counter()-self.started)*1000


def settings_dialog(app):
    from window_policy import EditorWindow
    existing=getattr(app,'graphics_window',None)
    if existing and existing.winfo_exists():existing.lift();return existing
    w=EditorWindow(app);app.graphics_window=w;w.title('Graphics settings');w.geometry('620x490');w.minsize(550,420)
    f=ttk.Frame(w,padding=16);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Graphics settings',style='Title.TLabel').pack(anchor='w')
    ttk.Label(f,text='Application-wide preferences • independent of your project',style='Hint.TLabel').pack(anchor='w',pady=(2,14))
    gl=tk.BooleanVar(w,value=app.use_gl.get());native=tk.BooleanVar(w,value=app.use_direct.get());textures=tk.BooleanVar(w,value=app.use_textures.get())
    ttk.Label(f,text='Rendering backend',style='Section.TLabel').pack(anchor='w')
    safe=os.environ.get('NVF_SOFTWARE')=='1'
    ttk.Radiobutton(f,text='OpenGL (recommended)',variable=gl,value=True,state='disabled' if safe else 'normal').pack(anchor='w',pady=3)
    ttk.Radiobutton(f,text='Software shaded fallback',variable=gl,value=False).pack(anchor='w',pady=3)
    ttk.Label(f,text='Viewport presentation',style='Section.TLabel').pack(anchor='w',pady=(12,0))
    ttk.Radiobutton(f,text='Standard OpenGL readback (stable)',variable=native,value=False).pack(anchor='w',pady=3)
    ttk.Radiobutton(f,text='Native GPU presentation (experimental)',variable=native,value=True,state='normal' if app.native_allowed else 'disabled').pack(anchor='w',pady=3)
    ttk.Label(f,text='Native View avoids full-frame GPU readback in compatible 3D editors. Failed surfaces automatically return to readback. Face painting and 2D tools retain their existing presentation. Windows only; use Safe Mode if a driver crash occurs.',style='Hint.TLabel',wraplength=550,justify='left').pack(anchor='w',pady=(2,8))
    ttk.Label(f,text='Viewport quality',style='Section.TLabel').pack(anchor='w')
    ttk.Checkbutton(f,text='Show world and asset diffuse textures',variable=textures).pack(anchor='w',pady=3)
    ttk.Label(f,text='Character inspection retains diffuse maps. Game Preview requires OpenGL.',style='Hint.TLabel',wraplength=550).pack(anchor='w')
    footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(10,0))
    def apply():
        app.use_gl.set(gl.get() and not safe);app.use_direct.set(native.get() and app.native_allowed);app.use_textures.set(textures.get());app.switch_renderer();w.destroy()
    ttk.Button(footer,text='Apply',style='Accent.TButton',command=apply).pack(side='right')
    ttk.Button(footer,text='Cancel',command=w.destroy).pack(side='right',padx=5)
    ttk.Button(footer,text='Graphics diagnostics',command=app.graphics_details).pack(side='left')
    return w
