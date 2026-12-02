"""Modeless, on-demand outfit diagnostics. No save or bake side effects."""
import tkinter as tk
from tkinter import ttk
from threading import Event
from queue import SimpleQueue, Empty
from window_policy import EditorWindow
from processing import track_future
from ftt.characters.outfit_inspection import snapshot,compare


class OutfitInspection(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.future=None;self.poll=None;self.cancel=None;self.meshes=None;self.report=None;self.clip_report=None;self.posed=None;self.progress=SimpleQueue();self.mode="static"
        self.title('Outfit fit inspection');self.geometry('800x540');self.minsize(650,420)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Outfit fit inspection',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Scan the reference pose or sample the selected animation. Orange marks crossings; magenta marks clothing triangles with edges stretched over 2×. X-ray markers may appear through clothing.',wraplength=600).pack(fill='x',pady=5)
        self.status=tk.StringVar(self,value='Select a body outfit and run a scan.');ttk.Label(f,textvariable=self.status,wraplength=600,style='Hint.TLabel').pack(fill='x',pady=5)
        table=ttk.Frame(f);table.pack(fill='both',expand=True);self.summary=ttk.Treeview(table,columns=('original','edited'),show='tree headings',height=5);self.summary.heading('#0',text='Fit check');self.summary.heading('original',text='Original');self.summary.heading('edited',text='Edited');self.summary.column('#0',width=260);self.summary.column('original',width=110,anchor='center');self.summary.column('edited',width=110,anchor='center');self.summary.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(table,orient='vertical',command=self.summary.yview);scroll.pack(side='right',fill='y');self.summary.configure(yscrollcommand=scroll.set)
        ttk.Label(f,text='Approximate diagnostic, not a guarantee of fit. Hidden body surfaces, coplanar overlaps, fully enclosed skin and unrecognized materials are not tested. Animation samples may miss issues between frames. Normal clothing seams can be flagged.',wraplength=600,style='Hint.TLabel').pack(fill='x',pady=6)
        bar=ttk.Frame(f);bar.pack(fill='x');self.show=tk.BooleanVar(self,value=True);ttk.Checkbutton(bar,text='Show markers',variable=self.show,command=self.overlay).pack(side='left');self.scan_btn=ttk.Button(bar,text='Scan fit',command=self.scan);self.scan_btn.pack(side='left',padx=6);ttk.Button(bar,text='Auto-correct…',command=self.auto).pack(side='left');ttk.Button(bar,text='Close',command=self.destroy).pack(side='right');self.bind('<Destroy>',self.disposed,add='+')
        bar2=ttk.Frame(f);bar2.pack(fill='x',pady=(5,0))
        self.samples=tk.StringVar(self,value='12');ttk.Label(bar2,text='Animation samples').pack(side='left');cb=ttk.Combobox(bar2,textvariable=self.samples,values=('6','12','24'),width=4,state='readonly');cb.pack(side='left',padx=4)
        for e in ('<MouseWheel>','<Button-4>','<Button-5>'):cb.bind(e,lambda e:'break')
        self.anim_btn=ttk.Button(bar2,text='Scan selected animation',command=self.scan_animation);self.anim_btn.pack(side='left',padx=4)
        bar3=ttk.Frame(f);bar3.pack(fill='x',pady=(4,0))
        self.worst_btn=ttk.Button(bar3,text='Show worst edited pose',command=self.show_worst,state='disabled');self.worst_btn.pack(side='left',padx=4)
        self.ref_btn=ttk.Button(bar3,text='Reference pose',command=self.restore_pose,state='disabled');self.ref_btn.pack(side='left')
        self.cancel_btn=ttk.Button(bar3,text='Cancel scan',command=lambda:self.invalidate('Inspection canceled.'),state='disabled');self.cancel_btn.pack(side='right')
        self.scan()
    def auto(self):
        if self.future:self.invalidate('Scan canceled before reference correction.')
        self.restore_pose()
        if getattr(self.owner,'shared_body',False):self.status.set('Automatic correction is NPC-only.');return
        from ftt.characters.outfit_correction_ui import open_corrections
        d=open_corrections(self.owner)
        if d.auto_future is None:d.auto()
    def clear_overlay(self,redraw=True):
        for v in self.owner.models:
            v.fit_points=[]
            if redraw and v.canvas.winfo_exists():v.draw()
    def invalidate(self,reason='Geometry changed — scan again.',redraw=True):
        if self.cancel:self.cancel.set()
        if self.future:self.future.cancel()
        if self.poll is not None:
            try:self.after_cancel(self.poll)
            except tk.TclError:pass
        self.restore_pose(False);self.poll=None;self.future=None;self.report=None;self.clip_report=None;self.meshes=None;self.progress=SimpleQueue()
        self.anim_btn.state(['!disabled']);self.cancel_btn.state(['disabled']);self.worst_btn.state(['disabled']);self.ref_btn.state(['disabled'])
        self.clear_overlay(redraw);self.summary.delete(*self.summary.get_children());self.status.set(reason);self.scan_btn.state(['!disabled'])
    def scan(self):
        self.invalidate('Preparing inspection…');self.mode='static'
        o=self.owner
        if o.model_future or o.head_only.get():self.status.set('Wait for loading to finish and turn Head only off.');return
        if o.animation.running or o.animation.base:self.status.set('Use Stop / reference before scanning.');return
        try:
            self.meshes=tuple(v.mesh for v in o.models);a,b=map(snapshot,self.meshes)
        except ValueError as e:self.status.set(str(e));return
        self.cancel=Event();self.set_busy(True);self.status.set('Scanning '+b.outfit.removeprefix('Inventory outfit: ')+'…')
        self.future=track_future(self,'Inspecting outfit geometry…',o.studio.app.mesh_executor.submit(compare,a,b,self.cancel));self.poll=self.after(50,self.finish)
    def set_busy(self,busy):
        for button in (self.scan_btn,self.anim_btn):button.state(['disabled' if busy else '!disabled'])
        self.cancel_btn.state(['!disabled' if busy else 'disabled'])
    def scan_animation(self):
        self.invalidate('Preparing animation inspection…');self.mode='animation';o=self.owner;a=o.animation
        if o.model_future or o.head_only.get():self.status.set('Wait for loading and turn Head only off.');return
        if getattr(a,'future',None):self.status.set('Wait for the selected animation to finish loading.');return
        # Stop playback and capture the same immutable reference meshes used by playback.
        a.stop()
        brush=getattr(o,'outfit_brushes',None)
        if brush is not None and brush.winfo_exists():brush.cancel()
        try:
            self.meshes=tuple(v.mesh for v in o.models);tuple(map(snapshot,self.meshes))
            count=int(self.samples.get());root=o.character.library.root;female=o.character.female
        except (ValueError,AttributeError) as e:self.status.set(str(e));return
        from ftt.characters.outfit_animation_inspection import load_scan
        self.cancel=Event();self.set_busy(True);self.status.set('Loading selected animation (default idle if none selected)…')
        self.future=track_future(self,'Inspecting animated outfit…',o.studio.app.mesh_executor.submit(load_scan,self.meshes,root,female,a.path,a.asset_path,count,a.in_place.get(),self.cancel,self.progress.put));self.poll=self.after(50,self.finish)
    def show_worst(self):
        if not self.clip_report or not self.valid() or self.clip_report.worst is None:return
        brush=getattr(self.owner,'outfit_brushes',None)
        if brush is not None and brush.winfo_exists():brush.cancel()
        self.restore_pose(False);a=self.owner.animation;self.posed=self.clip_report.worst_meshes
        # Register the inspection pose as a stopped preview, so normal Stop,
        # editing, and playback restore the original geometry before operating.
        a.base=list(self.meshes)
        for v,m in zip(self.owner.models,self.posed):
            if v.renderer and v.mesh is not None:v.renderer.forget_mesh(v.mesh)
            v.mesh=m;v.draw()
        sample=self.clip_report.samples[self.clip_report.worst];a.status.set(f'Outfit inspection pose • {sample.time:.3f}s • Stop / reference to restore');self.ref_btn.state(['!disabled']);self.overlay()
    def pose_stopped(self):
        self.posed=None;self.clear_overlay(False)
        try:self.ref_btn.state(['disabled'])
        except tk.TclError:pass
    def restore_pose(self,redraw=True):
        if self.posed is None:return
        a=self.owner.animation
        if self.meshes is not None and all(v.mesh is m for v,m in zip(self.owner.models,self.posed)) and len(a.base)==len(self.meshes) and all(x is y for x,y in zip(a.base,self.meshes)):
            a.stop()
        self.pose_stopped();self.clear_overlay(redraw)
    def finish(self):
        self.poll=None
        if self.future is None:return
        if not self.future.done():
            try:
                while True:
                    i,n=self.progress.get_nowait();self.status.set(f'Inspecting animation sample {i}/{n}…')
            except Empty:pass
            self.poll=self.after(50,self.finish);return
        future=self.future;self.future=None;self.set_busy(False)
        if not self.valid():self.invalidate();return
        try:result=future.result()
        except Exception as e:self.status.set('Inspection failed: '+str(e));return
        if self.mode=='animation':self.finish_animation(result);return
        a,b=result;self.report=(a,b)
        for label,x,y in [('Clothing triangles',a.garment_count,b.garment_count),('Recognized skin triangles',a.skin_count,b.skin_count),('Crossing clothing triangles',a.crossed if a.complete else f'{a.crossed} (partial)',b.crossed if b.complete else f'{b.crossed} (partial)'),('Stretched clothing triangles','Reference',b.stretched if b.strain_checked else 'Not comparable')]:self.summary.insert('', 'end',text=label,values=(x,y))
        self.status.set('Scan complete. Crossings are candidates, not confirmed clipping.' if a.complete and b.complete else 'Partial scan: missing recognized skin or scan budget exceeded. Do not interpret zero as a clean fit.')
        self.overlay()
    def finish_animation(self,result):
        self.clip_report=result;good=0;partial=0;rejected=0
        for i,sample in enumerate(result.samples):
            label=f'{sample.time:.3f}s'+(' • worst edited' if i==result.worst else '')
            if not sample.reports:
                rejected+=1;self.summary.insert('', 'end',text=label,values=('Unsafe pose','Unsafe pose'));continue
            a,b=sample.reports;good+=1;partial+=int(not a.complete or not b.complete or not a.strain_checked or not b.strain_checked)
            def fmt(r):return f'{r.crossed} / {r.stretched if r.strain_checked else "?"}'+(' *' if not r.complete else '')
            self.summary.insert('', 'end',text=label,values=(fmt(a),fmt(b)))
        self.status.set(f'{result.label} • {result.duration:.2f}s • {good}/{len(result.samples)} valid poses • {rejected} unsafe • {partial} partial • {result.unsupported} unsupported tracks. Columns: crossings / stretched triangles vs each reference. * partial; ? strain unavailable.'+(' No safe pose to review.' if result.worst is None else ' Review the worst measured edited pose.'))
        if result.worst is not None:self.worst_btn.state(['!disabled'])
    def valid(self):
        if self.meshes is None or self.owner.model_future:return False
        a=self.owner.animation
        if not a.base:return all(v.mesh is m for v,m in zip(self.owner.models,self.meshes))
        return self.posed is not None and not a.running and all(v.mesh is m for v,m in zip(self.owner.models,self.posed)) and len(a.base)==len(self.meshes) and all(x is y for x,y in zip(a.base,self.meshes))
    def overlay(self):
        self.clear_overlay(False)
        reports=self.report
        if self.clip_report and self.posed and all(v.mesh is m for v,m in zip(self.owner.models,self.posed)):reports=self.clip_report.samples[self.clip_report.worst].reports
        if reports and self.valid() and self.show.get():
            for view,r in zip(self.owner.models,reports):view.fit_points=[(p,'#ff9c42') for p in r.points]+[(p,'#e47be7') for p in (r.stretch_points or [])]
        for v in self.owner.models:v.draw()
    def disposed(self,event):
        if event.widget is not self:return
        if self.cancel:self.cancel.set()
        if self.future:self.future.cancel()
        if self.poll is not None:
            try:self.after_cancel(self.poll)
            except tk.TclError:pass
        try:
            self.restore_pose();self.clear_overlay()
        except tk.TclError:pass
        if getattr(self.owner,'fit_inspector',None) is self:self.owner.fit_inspector=None


def open_inspection(owner):
    d=getattr(owner,'fit_inspector',None)
    if d is not None and d.winfo_exists():d.lift();return d
    owner.fit_inspector=OutfitInspection(owner);return owner.fit_inspector
