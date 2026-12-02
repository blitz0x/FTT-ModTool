"""Bounded original landscape editing with an explicit native-export warning."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from window_policy import EditorWindow
from dark_dialogs import messagebox
from original_landscape import source,fresh,brush,edit_parts
from original_scenery import commit_area

class LandscapeDialog(EditorWindow):
    def __init__(self,scene):
        self.scene=scene;self.app=scene.app;self.cid=scene.cell_id;self.game_source=self.app.game_master;self.world=self.app.world;self.r=source(self.game_source,self.cid)
        super().__init__(self.app);self.title('Original landscape');self.geometry('680x620');self.minsize(550,570)
        self.before=deepcopy(scene.area().get('landscape',{}));self.draft=deepcopy(self.before or fresh(self.r))
        frame=ttk.Frame(self,padding=12);frame.pack(fill='both',expand=True);ttk.Label(frame,text='Original Mojave landscape',style='Section.TLabel').pack(anchor='w');ttk.Label(frame,text='Height brush uses a 33 × 33 vertex grid (128 game units per step). Cell edges stay unchanged. Existing navmesh, object elevations and distant LOD are NOT regenerated. Test in-game before publishing terrain changes.',wraplength=580,style='Hint.TLabel').pack(anchor='w',pady=8)
        grid=ttk.LabelFrame(frame,text='Raise / lower terrain',padding=8);grid.pack(fill='x');self.inputs={}
        for i,(label,default) in enumerate((('Center X',16),('Center Y',16),('Radius (vertices)',6),('Height steps (8 units each)',8))):
            ttk.Label(grid,text=label).grid(row=i,column=0,sticky='w',pady=2);var=tk.StringVar(self,value=str(default));self.inputs[label]=var;ttk.Entry(grid,textvariable=var,width=12).grid(row=i,column=1,sticky='w',padx=8)
        ttk.Button(grid,text='Apply brush to draft',command=self.apply_brush).grid(row=4,column=0,columnspan=2,sticky='ew',pady=5)
        tex=ttk.LabelFrame(frame,text='Replace base texture (existing overlays preserved)',padding=8);tex.pack(fill='x',pady=6)
        self.q=tk.StringVar(self,value='0 · Bottom left');ttk.Combobox(tex,textvariable=self.q,values=['0 · Bottom left','1 · Bottom right','2 · Top left','3 · Top right'],state='readonly').pack(fill='x');self.textures={f'{e.edid or e.name or "Texture"} [{n:08X}]':n for n,e in self.game_source.entries.items() if e.typ=='LTEX' and n>>24==0};self.t=tk.StringVar(self);self.texture_row=ttk.Frame(tex);self.texture_row.pack(fill='x',pady=4)
        from ftt.materials.texture_selector import TextureSwatch
        self.swatch=TextureSwatch(self.texture_row,self.app,lambda:self.textures.get(self.t.get()));self.swatch.pack(side='left',padx=(0,8));right=ttk.Frame(self.texture_row);right.pack(side='left',fill='x',expand=True);ttk.Label(right,textvariable=self.t,wraplength=430).pack(anchor='w');ttk.Button(right,text='Browse textures…',command=self.choose_texture).pack(anchor='w');ttk.Button(tex,text='Set base texture in draft',command=self.apply_texture).pack(side='left');ttk.Button(tex,text='Restore quadrant',command=self.restore_texture).pack(side='left',padx=4)
        self.status=tk.StringVar(self);ttk.Label(frame,textvariable=self.status,wraplength=580).pack(anchor='w',pady=6);bar=ttk.Frame(frame);bar.pack(fill='x',side='bottom');ttk.Button(bar,text='Reset all draft edits',command=self.reset).pack(side='left');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(bar,text='Save to project',command=self.commit).pack(side='right',padx=5);self.refresh()
    def choose_texture(self):
        from ftt.materials.texture_selector import choose_texture
        return choose_texture(self,self.app,self.textures.values(),self.textures.get(self.t.get()),lambda e:self.t.set(next(k for k,v in self.textures.items() if v==e.id)))
    def refresh(self):self.status.set(f"{len(self.draft['vertices'])} changed height vertices · {len(self.draft['textures'])} changed base textures. Save applies the draft to the scene.")
    def apply_brush(self):
        try:self.draft=brush(self.r,self.draft,self.game_source,*(int(v.get()) for v in self.inputs.values()));self.refresh()
        except ValueError as e:self.status.set(str(e))
    def apply_texture(self):
        if self.t.get() not in self.textures:self.status.set('Select a landscape texture first.');return
        d=deepcopy(self.draft);d['textures'][self.q.get()[0]]=self.textures[self.t.get()]
        try:edit_parts(self.r,d,self.game_source);self.draft=d;self.refresh()
        except ValueError as e:self.status.set(str(e))
    def restore_texture(self):self.draft['textures'].pop(self.q.get()[0],None);self.refresh()
    def reset(self):self.draft=fresh(self.r);self.refresh()
    def commit(self):
        try:
            if self.app.world is not self.world or self.app.game_master is not self.game_source or getattr(self.app,'_publish_busy',False) or self.scene.area().get('landscape',{})!=self.before:raise ValueError('Project or location changed. Reopen the editor.')
            d=self.draft if self.draft['vertices'] or self.draft['textures'] else {}
            if d:edit_parts(source(self.game_source,self.cid),d,self.game_source)
            commit_area(self.app,self.cid,'Edit original landscape',landscape=d);self.scene.sync_from_project();self.scene.schedule();self.destroy()
        except ValueError as e:self.status.set(str(e))

def open_editor(scene):
    if scene.busy():return
    win=getattr(scene.app,'original_landscape_window',None)
    if win and win.winfo_exists():win.lift();return win
    try:win=LandscapeDialog(scene);scene.app.original_landscape_window=win;return win
    except ValueError as e:messagebox.showerror('Original landscape',str(e),parent=scene)
