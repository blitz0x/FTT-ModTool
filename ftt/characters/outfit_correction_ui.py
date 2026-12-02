"""Modeless outfit-only brush palette using the existing comparison camera."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from dataclasses import replace
from threading import Event
from copy import deepcopy
from processing import track_future
from ftt.characters.outfit_auto_fit import prepare,solve
from window_policy import EditorWindow
from sculpt import hit,drag_vector,LIMIT,Field
from ftt.characters.outfit_correction import validated,carried_paths,corrections


class OutfitCorrection(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.stroke=None;self.undo={};self.redo={};self.auto_future=None;self.auto_poll=None;self.auto_cancel=None;self.auto_state=None
        try:self.paths=carried_paths(owner.character)
        except ValueError:self.paths=set()
        self.title('Outfit correction brushes');self.geometry('530x400');self.minsize(450,350)
        self.tool=tk.StringVar(self,value='Orbit');self.radius=tk.DoubleVar(self,value=6);self.strength=tk.DoubleVar(self,value=65);self.mirror=tk.BooleanVar(self,value=False);self.status=tk.StringVar(self)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Outfit correction brushes',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Select a carried outfit. Left-drag on Edited to Grab; click to Push out or Pull in. Right-drag orbits, middle-drag pans. Edits apply on release.',wraplength=420).pack(fill='x',pady=5)
        bar=ttk.Frame(f);bar.pack(fill='x')
        for label,value in [('Orbit','Orbit'),('Grab','Grab'),('Push out','Inflate'),('Pull in','Deflate')]:
            ttk.Radiobutton(bar,text=label,value=value,variable=self.tool,command=self.mode).pack(side='left',padx=3)
        for label,var,lo,hi in [('Radius (% of outfit height)',self.radius,1,20),('Strength (%)',self.strength,5,100)]:
            row=ttk.Frame(f);row.pack(fill='x');ttk.Label(row,text=label).pack(side='left');number=ttk.Label(row,text=f'{var.get():.0f}');number.pack(side='right');scale=ttk.Scale(f,from_=lo,to=hi,variable=var,command=lambda x,n=number:n.configure(text=f'{float(x):.0f}'));scale.pack(fill='x')
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):scale.bind(event,lambda e:'break')
        ttk.Checkbutton(f,text='Symmetry',variable=self.mirror).pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=5)
        self.ub=ttk.Button(bar,text='Undo',command=lambda:self.history(False));self.ub.pack(side='left');self.rb=ttk.Button(bar,text='Redo',command=lambda:self.history(True));self.rb.pack(side='left',padx=4);self.cb=ttk.Button(bar,text='Clear outfit…',command=self.clear);self.cb.pack(side='left');ttk.Button(bar,text='Close',command=self.destroy).pack(side='right')
        self.auto_btn=ttk.Button(f,text='Auto-correct clipping',command=self.auto);self.auto_btn.pack(anchor='w',pady=3)
        ttk.Label(f,text='Automatic correction is conservative and checks visible reference-pose intersections only.',wraplength=480).pack(fill='x')
        ttk.Label(f,textvariable=self.status,wraplength=480,style='Hint.TLabel').pack(fill='x',pady=4)
        self.bind('<Destroy>',self.disposed,add='+');self.update_status()
    def target(self):
        o=self.owner
        if o.shared_body or o.character.templated:return None
        outfit=o.outfit_values.get(o.outfit.get())
        if not outfit or not outfit.flags&4 or o.model_future or o.head_only.get():return None
        if outfit.path not in self.paths:return None
        mesh=o.models[1].mesh
        if mesh is None or len(getattr(mesh,'outfit_reference_vertices',[]))!=len(mesh.vertices):return None
        if not any(kind=='garment' for _,kind,_,_ in getattr(mesh,'outfit_inspection_ranges',[])):return None
        if not any(p.outfit_path==outfit.path for p in o.pieces):return None
        return outfit.path
    def enabled(self):
        a=self.owner.animation
        return self.auto_future is None and self.tool.get()!='Orbit' and not a.running and not a.base and self.target() is not None
    def mode(self):
        self.cancel();self.owner.views.select(self.owner.compare_tab)
        if self.tool.get()!='Orbit':self.owner.animation.stop()
        self.update_status()
    def update_status(self):
        path=self.target();data=corrections(self.owner.character)
        if self.auto_future:return
        for button,enabled in ((self.ub,path and self.undo.get(path)),(self.rb,path and self.redo.get(path)),(self.cb,path and data.get(path))):button.state(['!disabled'] if enabled else ['disabled'])
        if path:self.status.set(f'{self.owner.outfit.get()} • {len(data.get(path,[]))}/{LIMIT} dabs. Save to project to publish a private fitted outfit. Stop animation before brushing.')
        else:self.status.set('Select a loaded, directly carried body outfit in the NPC workshop. Try-on, shared-body and head-only editing are not supported.')
    def cancel(self):
        self.cancel_auto()
        self.stroke=None
        try:self.owner.models[1].canvas.delete('outfit_cursor')
        except tk.TclError:pass
    def invalidate(self):
        self.cancel();self.update_status()
    def replace(self,path,strokes,record=True):
        c=self.owner.character;old=corrections(c);new=dict(old);new[path]=strokes
        try:new=validated(new)
        except ValueError as e:self.status.set(str(e));return False
        if new==old:return False
        if record:self.undo.setdefault(path,[]).append(old.get(path,[]));self.undo[path]=self.undo[path][-32:];self.redo[path]=[]
        c.outfit_corrections=new;self.owner.refresh_models();self.update_status();return True
    def auto(self):
        if self.auto_future:
            self.cancel_auto();self.status.set('Automatic correction canceled; no changes made.');return
        o=self.owner;o.shape_window.flush();path=self.target()
        if not path or o.animation.running or o.animation.base:
            self.status.set('Select a directly carried body outfit and stop animation before automatic correction.');return
        mesh=o.models[1].mesh
        try:data=prepare(mesh,path)
        except ValueError as e:self.status.set(str(e));return
        old=deepcopy(corrections(o.character));remaining=min(LIMIT-len(old.get(path,[])),2048-sum(map(len,old.values())))
        self.auto_cancel=Event();self.auto_state=(path,mesh,old);self.status.set('Testing local clothing corrections…');self.auto_btn.configure(text='Cancel automatic correction')
        for button in (self.ub,self.rb,self.cb):button.state(['disabled'])
        self.auto_future=track_future(self,'Checking automatic outfit corrections…',o.studio.app.mesh_executor.submit(solve,data,remaining,self.auto_cancel));self.auto_poll=self.after(50,self.finish_auto)
    def cancel_auto(self):
        if not self.auto_future:return
        self.auto_cancel.set();self.auto_future.cancel()
        if self.auto_poll is not None:
            try:self.after_cancel(self.auto_poll)
            except tk.TclError:pass
        self.auto_poll=None;self.auto_future=None;self.auto_state=None
        if self.winfo_exists():self.auto_btn.configure(text='Auto-correct clipping');self.update_status()
    def finish_auto(self):
        self.auto_poll=None
        if self.auto_future is None:return
        if not self.auto_future.done():self.auto_poll=self.after(50,self.finish_auto);return
        future=self.auto_future;path,mesh,old=self.auto_state;self.auto_future=None;self.auto_state=None;self.auto_btn.configure(text='Auto-correct clipping');self.update_status()
        o=self.owner
        if self.target()!=path or o.models[1].mesh is not mesh or corrections(o.character)!=old or o.animation.running or o.animation.base:
            self.status.set('Geometry changed; automatic correction discarded.');return
        try:result=future.result()
        except Exception as e:self.status.set('Automatic correction failed: '+str(e));return
        if result.dabs:
            if not self.replace(path,old.get(path,[])+result.dabs):return
            self.status.set(f'Crossing triangles: {result.before} → {result.after}. {len(result.dabs)} correction dabs added as one undo step. Save to project to publish.')
            inspector=getattr(o,'fit_inspector',None)
            if inspector is not None and inspector.winfo_exists():inspector.scan()
        else:self.status.set(result.reason)
    def history(self,redo):
        if self.auto_future:return
        path=self.target();src,dst=(self.redo,self.undo) if redo else (self.undo,self.redo)
        if not path or not src.get(path):return
        previous=corrections(self.owner.character).get(path,[]);next_=src[path][-1]
        if self.replace(path,next_,False):src[path].pop();dst.setdefault(path,[]).append(previous);self.update_status()
    def clear(self):
        if self.auto_future:return
        path=self.target()
        if path and messagebox.askyesno('Clear outfit corrections','Remove the correction brushes for this outfit only?',parent=self):self.replace(path,[])
    def start(self,e):
        if self.auto_future:return
        self.cancel();o=self.owner;o.shape_window.flush();path=self.target()
        if not path or not self.enabled():return
        view=o.models[1];mesh=view.mesh;reference=replace(mesh,vertices=mesh.outfit_reference_vertices)
        allowed={i for _,kind,start,count in mesh.outfit_inspection_ranges if kind=='garment' for i in range(start,start+count)}
        picked=hit(view.camera,mesh,reference,e.x,e.y,allowed)
        if picked is None:self.status.set('Click a visible clothing surface, not exposed skin.');return
        center,normal=picked;piece=next(p for p in o.pieces if p.outfit_path==path);height=piece.mesh.bounds[2][1]-piece.mesh.bounds[2][0];radius=max(.01,height*self.radius.get()/100)
        tool=self.tool.get();self.stroke=(path,mesh,replace(view.camera),(e.x,e.y),['Body',tool,center,radius,(0,0,0) if tool=='Grab' else normal,self.strength.get()/100,self.mirror.get()]);self.cursor(e)
    def cursor(self,e):
        if not self.stroke:return
        _,_,camera,_,dab=self.stroke;r=dab[3]*camera.scale;c=self.owner.models[1].canvas;c.delete('outfit_cursor');c.create_oval(e.x-r,e.y-r,e.x+r,e.y+r,outline='#83c6ec',width=2,tags='outfit_cursor')
    def drag(self,e):
        if not self.stroke:return
        path,mesh,camera,start,dab=self.stroke
        if self.target()!=path or self.owner.models[1].mesh is not mesh:self.cancel();return
        if dab[1]=='Grab':dab[4]=drag_vector(camera,e.x-start[0],e.y-start[1],dab[3])
        self.cursor(e)
    def finish(self,e):
        self.drag(e);stroke=self.stroke;self.cancel()
        if not stroke or not self.enabled():return
        path,_,_,_,dab=stroke
        if dab[1]=='Grab' and not any(dab[4]):return
        piece=next(p for p in self.owner.pieces if p.outfit_path==path)
        field=Field([dab],'Body',sum(piece.mesh.bounds[0])/2)
        if not any(field.apply(v,v,1.)!=v for v in piece.mesh.vertices):
            self.status.set('Brush did not reach a vertex. Increase radius for this mesh.');return
        self.replace(path,corrections(self.owner.character).get(path,[])+[dab])
    def disposed(self,event):
        if event.widget is self:self.cancel();self.owner.outfit_brushes=None


def open_corrections(owner):
    d=getattr(owner,'outfit_brushes',None)
    if d is not None and d.winfo_exists():d.lift();return d
    owner.outfit_brushes=OutfitCorrection(owner);return owner.outfit_brushes
