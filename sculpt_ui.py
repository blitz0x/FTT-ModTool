"""Inline sculpt toolbar for the synchronized character comparison."""
import math
from copy import copy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from sculpt import TOOLS,LIMIT,validate,hit,drag_vector

class SculptPanel(ttk.Frame):
    def __init__(self,parent,workshop):
        super().__init__(parent);self.w=workshop;self.tool=tk.StringVar(self,value='Orbit');self.radius=tk.DoubleVar(self,value=6);self.strength=tk.DoubleVar(self,value=65);self.mirror=tk.BooleanVar(self,value=True);self.show_mask=tk.BooleanVar(self,value=True);self.stroke=None;self.undo=[];self.redo=[];self.hint=tk.StringVar(self);self.scope=tk.StringVar(self,value='Body')
        ttk.Label(self,text='Sculpt mesh',style='Section.TLabel').pack(anchor='w')
        row=ttk.Frame(self);row.pack(fill='x');ttk.Radiobutton(row,text='Body',variable=self.scope,value='Body',command=self.change_scope).pack(side='left');ttk.Radiobutton(row,text='Face',variable=self.scope,value='Face',command=self.change_scope).pack(side='left')
        bar=ttk.Frame(self);bar.pack(fill='x',pady=3)
        for i,tool in enumerate(('Orbit',)+TOOLS):
            ttk.Radiobutton(bar,text=tool,variable=self.tool,value=tool,command=self.mode).grid(row=i//3,column=i%3,sticky='w',padx=2,pady=2)
        for name,var,lo,hi in [('Radius (% of height)',self.radius,1,20),('Strength (%)',self.strength,5,100)]:
            row=ttk.Frame(self);row.pack(fill='x');ttk.Label(row,text=name).pack(side='left');v=tk.Label(row,bg='#171b22',fg='#dce4ed',text=f'{var.get():.0f}');v.pack(side='right');scale=ttk.Scale(self,from_=lo,to=hi,variable=var,command=lambda x,l=v:l.configure(text=f'{float(x):.0f}'));scale.pack(fill='x');scale.bind('<MouseWheel>',lambda e:'break');scale.bind('<Button-4>',lambda e:'break');scale.bind('<Button-5>',lambda e:'break')
        row=ttk.Frame(self);row.pack(fill='x');ttk.Checkbutton(row,text='Symmetry',variable=self.mirror).pack(side='left');ttk.Checkbutton(row,text='Show mask',variable=self.show_mask,command=self.redraw).pack(side='left')
        row=ttk.Frame(self);row.pack(fill='x',pady=3);self.ub=ttk.Button(row,text='Undo',command=self.undo_stroke);self.ub.pack(side='left',fill='x',expand=True);self.rb=ttk.Button(row,text='Redo',command=self.redo_stroke);self.rb.pack(side='left',fill='x',expand=True);ttk.Button(row,text='Clear…',command=self.clear).pack(side='left')
        ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=285,justify='left').pack(fill='x',pady=2);self.update()
    def change_scope(self):
        face=self.scope.get()=='Face';(self.w.open_face if face else self.w.open_body)()
    def mode(self):
        if self.tool.get()!='Orbit' and self.w.outfit_values[self.w.outfit.get()] is not None:
            self.w.outfit.set('Reference body (no outfit)');self.w.load_model()
        self.w.views.select(self.w.compare_tab);self.update();self.w.refresh_models()
    def enabled(self):
        b=self.w.shape_window
        return self.tool.get()!='Orbit' and self.w.shape_active() and bool(self.w.head_only.get())==(self.scope.get()=='Face') and b.sculpt_visible and self.w.outfit_values[self.w.outfit.get()] is None and not self.w.model_future
    def update(self):
        n=len(getattr(self.w.character,'sculpt_strokes',[]));self.hint.set(f'{n}/{LIMIT} dabs • Left drag on Edited to sculpt. Right drag orbits; middle drag pans. Smooth relaxes toward the local surface plane. Masks protect sculpt edits only. Changes apply on release.');self.ub.state(['!disabled'] if self.undo else ['disabled']);self.rb.state(['!disabled'] if self.redo else ['disabled'])
    def redraw(self):self.w.refresh_models();self.update()
    def replace(self,new):
        c=self.w.character;new=validate(new);old=getattr(c,'sculpt_strokes',[])
        if new==old:return
        self.undo.append(old);self.undo=self.undo[-32:];self.redo=[];c.sculpt_strokes=new;self.redraw()
    def undo_stroke(self):
        if self.undo:self.redo.append(self.w.character.sculpt_strokes);self.w.character.sculpt_strokes=self.undo.pop();self.redraw()
    def redo_stroke(self):
        if self.redo:self.undo.append(self.w.character.sculpt_strokes);self.w.character.sculpt_strokes=self.redo.pop();self.redraw()
    def clear(self):
        if messagebox.askyesno('Clear sculpting','Remove all sculpt strokes and local masks? Shape sliders and textures will remain.',parent=self.w):self.replace([])
    def start(self,e):
        self.w.shape_window.flush();p=self.w.models[1];c=copy(self.w.character);c.shape_values={};c.sculpt_strokes=[]
        from ftt.characters.character_preview import combine
        reference,_,_=combine(c,self.w.pieces,True,self.w.head_only.get());mesh=p.mesh
        from ftt.characters.body_studio import shape_frames,shape_settings,is_body,sculptable
        from ftt.characters.character_preview import resolved_pieces
        pieces=resolved_pieces(c,self.w.pieces,True);allowed=set();nv=nf=0;face=bool(self.w.head_only.get())
        for piece in pieces:
            if face and is_body(piece):continue
            if nv+len(piece.mesh.vertices)>500000 or nf+len(piece.mesh.faces)>1000000:continue
            if is_body(piece)!=face and sculptable(piece):allowed.update(range(nf,nf+len(piece.mesh.faces)))
            nv+=len(piece.mesh.vertices);nf+=len(piece.mesh.faces)
        picked=hit(p.camera,mesh,reference,e.x,e.y,allowed)
        self.stroke=None
        if not picked:return
        scope='Face' if self.w.head_only.get() else 'Body';frame=shape_frames(resolved_pieces(c,self.w.pieces,True),*shape_settings(c))[scope=='Face']
        if not frame:return
        center,normal=picked;radius=max(.01,frame.height*self.radius.get()/100);tool=self.tool.get();self.stroke={'mesh':mesh,'ref':reference,'allowed':allowed,'camera':copy(p.camera),'start':(e.x,e.y),'last':(e.x,e.y),'radius':radius,'scope':scope,'tool':tool,'strength':self.strength.get()/100,'mirror':self.mirror.get(),'dabs':[[scope,tool,center,radius,(0,0,0) if tool=='Grab' else normal,self.strength.get()/100,self.mirror.get()]]};self.cursor(e)
    def cursor(self,e):
        p=self.w.models[1];p.canvas.delete('sculpt_cursor');s=self.stroke
        if s:r=s['radius']*s['camera'].scale;p.canvas.create_oval(e.x-r,e.y-r,e.x+r,e.y+r,outline='#e8c081',width=2,tags='sculpt_cursor')
    def drag(self,e):
        s=self.stroke
        if not s:return
        self.cursor(e)
        if s['tool']=='Grab':
            x,y=s['start'];s['dabs'][0][4]=drag_vector(s['camera'],e.x-x,e.y-y,s['radius']);return
        x,y=s['last'];spacing=max(6,s['radius']*s['camera'].scale*.45)
        if math.hypot(e.x-x,e.y-y)<spacing:return
        s['last']=(e.x,e.y)
        if len(self.w.character.sculpt_strokes)+len(s['dabs'])>=LIMIT:return
        picked=hit(s['camera'],s['mesh'],s['ref'],e.x,e.y,s['allowed'])
        if picked:
            center,normal=picked;s['dabs'].append([s['scope'],s['tool'],center,s['radius'],normal,s['strength'],s['mirror']])
    def finish(self,e):
        s=self.stroke
        if not s:return
        self.drag(e);self.stroke=None;self.w.models[1].canvas.delete('sculpt_cursor')
        old=self.w.character.sculpt_strokes;dabs=s['dabs']
        if s['tool']=='Grab' and not any(dabs[0][4]):return
        if len(old)+len(dabs)>LIMIT:self.w.status.set('Sculpt dab limit reached. Undo or clear some edits.');return
        self.replace(old+dabs)
    def mask_points(self):
        if not self.show_mask.get() or not self.enabled():return []
        from ftt.characters.body_studio import shape_frames,shape_settings,piece_vertices,is_body,sculptable
        from ftt.characters.character_preview import resolved_pieces
        c=self.w.character;pieces=resolved_pieces(c,self.w.pieces,True);frames=shape_frames(pieces,*shape_settings(c),c.sculpt_strokes);face=bool(self.w.head_only.get());frame=frames[face]
        if not frame:return []
        points=[]
        for p in pieces:
            if is_body(p)==face or not sculptable(p):continue
            for v,new in zip(p.mesh.vertices,piece_vertices(p,c.shape_values,frames)):
                m=frame.sculpt.mask(v)
                if m>.05:points.append((new,m))
        return points[::max(1,(len(points)+749)//750)]
