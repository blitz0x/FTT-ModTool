"""Optional modeless preview playback; never modifies project or source assets."""
import time
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from pathlib import Path
from processing import track_future
from meshes import MeshLibrary
from native_animation import load_rig, comparison_pose, UnsafePose, bind_comparison

def advance_clock(elapsed,delta,duration,loop):
    """Return sample time, completed cycles and one-shot completion."""
    total=elapsed+max(0.,delta)
    if loop:
        cycles=int(total//duration)
        return total%duration,cycles,False
    return min(total,duration),0,total>=duration



class AnimationPreview:
    def __init__(self,owner,frame,compact=False):
        self.owner=owner;self.future=None;self.job=None;self.timer=None;self.rig=None;self.path=None;self.asset_path=None;self.browser=None;self.base=[];self.weights=[];self.elapsed=0.;self.last=None;self.running=False;self.ending=False;self.ended=False;self.cycles=0;self.rejected=0;self.bad_span=0.;self.bad_frames=0;self.sample_delta=0.
        self.status=tk.StringVar(owner,value='Reference pose')
        self.speed=tk.StringVar(owner,value='1×');self.fps=tk.StringVar(owner,value='15');self.loop=tk.BooleanVar(owner,value=True);self.in_place=tk.BooleanVar(owner,value=True)
        bar=self.bar=ttk.Frame(frame);bar.pack(fill='x',pady=(3,0));ttk.Label(bar,text='Motion',style='Section.TLabel',width=7).pack(side='left')
        self.play_btn=ttk.Button(bar,text='Play idle',width=10,command=self.toggle);self.play_btn.pack(side='left')
        self.stop_btn=ttk.Button(bar,text='Reset pose',width=10,command=self.stop);self.stop_btn.pack(side='left',padx=3)
        self.browse_btn=ttk.Button(bar,text='Load file…',width=10,command=self.browse);self.browse_btn.pack(side='left')
        self.library_btn=ttk.Button(bar,text='Animations…',width=11,command=self.open_library);self.library_btn.pack(side='left',padx=3)
        self.idle_btn=ttk.Button(bar,text='Default idle',width=10,command=self.default_idle);self.idle_btn.pack(side='left',padx=3)
        options=self.options=ttk.Frame(frame);
        if not compact:options.pack(fill='x')
        ttk.Label(options,text='Playback',style='Section.TLabel',width=7).pack(side='left')
        for label,var,values,width in (('Speed',self.speed,('0.25×','0.5×','1×','1.5×','2×'),5),('FPS',self.fps,('5','10','15','30'),4)):
            ttk.Label(options,text=label).pack(side='left',padx=(5,1));c=ttk.Combobox(options,textvariable=var,values=values,width=width,state='readonly');c.pack(side='left')
            for e in ('<MouseWheel>','<Button-4>','<Button-5>'):c.bind(e,lambda e:'break')
        ttk.Checkbutton(options,text='Loop',variable=self.loop,command=self.loop_changed).pack(side='left',padx=4)
        ttk.Checkbutton(options,text='In place',variable=self.in_place).pack(side='left')
        self.visible_status=tk.StringVar(owner,value='Reference pose');self.status.trace_add('write',self.update_visible_status)
        label=self.status_label=ttk.Label(frame,textvariable=self.visible_status,style='Hint.TLabel',wraplength=650);label.pack(fill='x')
        tips=getattr(owner.studio.app,'tooltips',None)
        if tips:
            for widget,description in ((self.stop_btn,'Stop the animation and restore the static reference pose.'),(self.browse_btn,'Load a compatible third-person animation (.kf) from your computer.'),(self.library_btn,'Choose an animation from the installed game assets.'),(self.idle_btn,'Return to the default standing animation.')):tips.attach(widget,description)
    def show_options(self,visible):
        if visible:self.options.pack(fill='x',before=self.status_label)
        else:self.options.pack_forget()
    def update_visible_status(self,*_):
        raw=self.status.get()
        if 'matched tracks' in raw:
            summary=raw.split(' • ',1)[0]+' — preview playing'
            if 'unsafe frames skipped' in raw:summary+=' (some poses skipped)'
        else:summary=raw.replace('Loading native skeleton and selected KF…','Loading animation…')
        self.visible_status.set(summary)
    def loop_changed(self):
        if self.loop.get():
            self.ending=False
            if self.ended:self.toggle()
    def browse(self):
        if self.owner.model_future:return
        path=filedialog.askopenfilename(parent=self.owner,title='Select a compatible third-person KF animation',filetypes=[('Gamebryo animation','*.kf')])
        if not path:return
        self.stop();self.path=Path(path);self.asset_path=None;self.rig=None;self.toggle()
    def default_idle(self):
        self.path=None;self.asset_path=None;self.stop();self.toggle()
    def open_library(self):
        from animation_library import open_library
        open_library(self)
    def select_asset(self,path):
        if self.owner.model_future:return False
        self.stop();self.path=None;self.asset_path=path;self.toggle();return True
    def toggle(self):
        if self.owner.model_future:return
        if self.running:
            self.running=False;self.last=None;self.play_btn.configure(text='Resume');self.status.set('Animation paused');return
        if self.future:return
        if any(getattr(v,'region_points',[]) or getattr(v,'mask_points',[]) for v in self.owner.models):
            self.status.set('Hide shape influence / mask overlays before playing.');return
        if hasattr(self.owner,'invalidate_fit'):self.owner.invalidate_fit('Animation active — use Stop / reference and scan again.')
        if self.rig and self.base:
            if self.ended:self.elapsed=0.;self.ended=False;self.cycles=0;self.rejected=0;self.bad_span=0.;self.bad_frames=0
            self.running=True;self.last=None;self.play_btn.configure(text='Pause');self.schedule();return
        self.stop();self.base=[v.mesh for v in self.owner.models];self.running=True;self.play_btn.configure(text='Pause')
        self.status.set('Loading native skeleton and selected KF…')
        root=self.owner.character.library.root;female=self.owner.character.female;path=self.path;asset_path=self.asset_path
        # Snapshot only plain data, never read Tk in the worker.
        bases=tuple(self.base);in_place=self.in_place.get();ground=not self.owner.head_only.get()
        def load_snapshot():
            lib=MeshLibrary(root);rig,label,skel=load_rig(lib,female,path=asset_path,external=path)
            weights=bind_comparison(rig,bases)
            # Check the first native pose before the UI swaps either model.
            from diagnostics import log
            log.info('Animation bind: %s | %s | %s matched tracks | bind-frame matches %s',label,skel,rig.matched,weights[0].bind_matches)
            try:
                comparison_pose(rig,bases,weights,0,in_place,ground)
            except UnsafePose as exc:
                # A bad first sample need not invalidate the entire clip.
                log.warning('Animation initial sample rejected (%s): %s',label,exc)
            return rig,label,skel,weights
        self.future=track_future(self.owner,'Loading skeletal animation…',self.owner.studio.app.mesh_executor.submit(load_snapshot));self.schedule()
    def schedule(self):
        if self.timer is None and self.owner.winfo_exists():self.timer=self.owner.after(30 if self.future or self.job or self.visible() else 250,self.tick)
    def visible(self):
        return self.owner.state() not in ('iconic','withdrawn') and self.owner.views.select()==str(self.owner.compare_tab) and all(v.canvas.winfo_ismapped() for v in (self.owner.models if not hasattr(self.owner,'compare_enabled') or self.owner.compare_enabled.get() else self.owner.models[1:]))
    def tick(self):
        self.timer=None
        if self.future:
            if not self.future.done():self.schedule();return
            f=self.future;self.future=None
            try:self.rig,label,skel,self.weights=f.result();self.label=label
            except Exception as exc:
                from diagnostics import log
                log.warning('Animation load rejected: %s',exc);self.stop();self.status.set('Animation unavailable: '+str(exc));return
            self.playback_status=f'{self.label} • {self.rig.matched} matched tracks • {self.weights[0].bind_matches} bind-frame matches • experimental CPU skinning'+(f' • {len(self.rig.clip.skipped)} unsupported tracks' if self.rig.clip.skipped else '')
            self.status.set(self.playback_status)
        if self.job:
            if not self.job.done():self.schedule();return
            f=self.job;self.job=None
            try:frames=f.result()
            except UnsafePose as exc:
                from diagnostics import log
                self.rejected+=1;self.bad_frames+=1;self.bad_span+=self.sample_delta
                if self.rejected==1 or self.bad_frames==8:
                    log.warning('Animation sample skipped (%s, %.3fs): %s',self.label,self.elapsed,exc)
                if self.bad_frames>=8 and self.bad_span>=max(1.,2*self.rig.clip.duration):
                    rejected=self.rejected;self.stop();self.status.set(f'Animation unavailable: {rejected} rejected samples; no safe pose for two cycles. {exc}; reference restored');return
                frames=None
                self.status.set(f'{self.playback_status} • loop {self.cycles+1} • {self.rejected} unsafe frames skipped')
            except Exception as exc:
                from diagnostics import log
                log.warning('Animation frame rejected (%s, %.3fs): %s',self.label,self.elapsed,exc);self.stop();self.status.set('Animation stopped: '+str(exc));return
            if frames is not None:self.bad_span=0.;self.bad_frames=0
            if frames is not None and self.running and self.visible():
                for v,m in zip(self.owner.models,frames):
                    if v.renderer and v.mesh is not None:v.renderer.forget_mesh(v.mesh)
                    v.mesh=m;v.draw()
            if self.ending and not self.loop.get():
                self.ending=False;self.ended=True;self.running=False;self.play_btn.configure(text='Replay');self.status.set('Animation ended'+(f' • {self.rejected} unsafe frames skipped' if self.rejected else ''));return
        if not self.running:return
        if not self.visible():self.last=None;self.schedule();return
        now=time.monotonic()
        if self.last is None:self.last=now
        dt=now-self.last
        if dt<1/int(self.fps.get()):self.schedule();return
        self.last=now;duration=self.rig.clip.duration
        self.sample_delta=min(dt,.25)*float(self.speed.get()[:-1])
        self.elapsed,cycles,self.ending=advance_clock(self.elapsed,self.sample_delta,duration,self.loop.get())
        if cycles:
            self.cycles+=cycles;self.status.set(f'{self.playback_status} • loop {self.cycles+1}'+(f' • {self.rejected} unsafe frames skipped' if self.rejected else ''))
        rig=self.rig;weights=self.weights;bases=tuple(self.base);elapsed=self.elapsed;in_place=self.in_place.get();ground=not self.owner.head_only.get()
        def deform():
            return comparison_pose(rig,bases,weights,elapsed,in_place,ground)
        self.job=self.owner.studio.app.mesh_executor.submit(deform);self.schedule()
    def stop(self,restore=True):
        self.running=False;self.last=None;self.elapsed=0.;self.rig=None;self.ending=False;self.ended=False;self.cycles=0;self.rejected=0;self.bad_span=0.;self.bad_frames=0;self.sample_delta=0.
        if self.timer is not None:
            try:self.owner.after_cancel(self.timer)
            except tk.TclError:pass
            self.timer=None
        for f in (self.future,self.job):
            if f:f.cancel()
        self.future=self.job=None
        inspector=getattr(self.owner,'fit_inspector',None)
        if restore and inspector is not None and getattr(inspector,'posed',None) is not None:
            inspector.pose_stopped()
        if restore and self.base:
            for v,m in zip(self.owner.models,self.base):
                if v.mesh is not m:
                    if v.renderer and v.mesh is not None:v.renderer.forget_mesh(v.mesh)
                    v.mesh=m;v.draw()
        self.base=[];self.weights=[]
        if restore:self.play_btn.configure(text='Play clip' if self.path or self.asset_path else 'Play idle');self.status.set('Reference pose')
