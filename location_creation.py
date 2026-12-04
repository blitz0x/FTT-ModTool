"""Shared project location creation dialog. No editor is opened until confirmed."""
from world_capacity import MAX_WORLD_SIZE
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow, center_dialog
from multiworld import worlds
from design_ui import BG

def ground_materials(master):
    """Available official landscape records, preferring resolved texture paths."""
    if master is None:return [],None
    entries=[e for e in master.entries.values() if e.typ=='LTEX' and e.id]
    paths=getattr(master,'landscape_paths',{}) or {}
    if any(paths.get(e.id) for e in entries):entries=[e for e in entries if paths.get(e.id)]
    entries.sort(key=lambda e:(not bool(paths.get(e.id)),(e.name or e.edid).casefold(),e.id))
    preferred=next((e for e in entries if e.id==getattr(master,'terrain_texture',None) and (paths.get(e.id) or not any(paths.get(x.id) for x in entries))),None)
    if preferred is None:
        available=[e for e in entries if paths.get(e.id)] or entries
        preferred=next((e for e in available if any(word in (e.edid+' '+e.name).lower() for word in ('dirt','wasteland','sand','ground','soil'))),None)
        if preferred is None and available:preferred=available[0]
    return entries,preferred

class NewLocation(EditorWindow):
    def __init__(self, workspace, default='Interior', on_created=None,guided=False, *, exterior_only=False):
        app=workspace.app
        super().__init__(app);self.workspace=workspace;self.on_created=on_created;self.guided=guided;self.exterior_only=exterior_only;self.advanced=tk.BooleanVar(self,value=not guided)
        self.title('Create an outdoor area' if exterior_only else 'New project location');self.configure(bg=BG);self.resizable(False,False)
        self.transient(app);self.protocol('WM_DELETE_WINDOW',self.destroy)
        f=ttk.Frame(self,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Create an outdoor area' if exterior_only else 'Create a location',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Add a new outdoor area to the current project.' if exterior_only else 'Add to the current project. Both location types publish together.',style='Hint.TLabel',wraplength=390).pack(anchor='w',pady=(3,10))
        ttk.Label(f,text='Project: '+(app.project.stem if app.project else 'Untitled (unsaved project)'),style='Hint.TLabel').pack(anchor='w',pady=(0,6))
        self.kind=tk.StringVar(self,value='Exterior' if exterior_only else default);self.name=tk.StringVar(self);self.edid=tk.StringVar(self);self.size=tk.StringVar(self,value='4');self.seed=tk.StringVar(self,value='42');self.relief=tk.StringVar(self,value='1000')
        self.types=ttk.Frame(f)
        if not exterior_only:
            self.types.pack(fill='x')
            for kind in ('Interior','Exterior'):ttk.Radiobutton(self.types,text=kind,variable=self.kind,value=kind,command=self.change_kind).pack(side='left',padx=(0,18))
        self.description=ttk.Label(f,style='Hint.TLabel',wraplength=390);self.description.pack(anchor='w',pady=(5,8))
        ttk.Label(f,text='Name shown in the game' if exterior_only else 'Display name').pack(anchor='w');self.name_entry=ttk.Entry(f,textvariable=self.name,width=42);self.name_entry.pack(fill='x',pady=(2,8))
        self.extra=ttk.Frame(f);self.parent_label=ttk.Label(f,style='Hint.TLabel',wraplength=390)
        for i,(label,var) in enumerate(zip(('Editor ID','Size (width x height, 1–64)','Terrain seed','Relief (0–3000 units)'),(self.edid,self.size,self.seed,self.relief))):
            ttk.Label(self.extra,text=label).grid(row=i,column=0,sticky='w',pady=4);ttk.Entry(self.extra,textvariable=var,width=20).grid(row=i,column=1,sticky='ew',padx=(8,0))
        self.extra.columnconfigure(1,weight=1)
        self.advanced_btn=ttk.Checkbutton(f,text='Advanced terrain and technical options',variable=self.advanced,command=self.toggle_advanced)
        self.simple_size=ttk.Frame(f);ttk.Label(self.simple_size,text='Outdoor area size').pack(anchor='w');self.sizes={'Small (1 × 1 cell)':'1','Medium (4 × 4 cells)':'4','Large (8 × 8 cells)':'8','Very large (16 × 16 cells)':'16','Expansive (32 × 32 cells)':'32','Regional (64 × 64 cells)':'64'};self.simple_choice=tk.StringVar(self,value='Medium (4 × 4 cells)');self.size_combo=ttk.Combobox(self.simple_size,state='readonly',textvariable=self.simple_choice,values=list(self.sizes));self.size_combo.pack(fill='x');self.size_combo.bind('<<ComboboxSelected>>',self.choose_size)
        self.cell_info=ttk.Frame(f)
        ttk.Label(self.cell_info,text='What is a cell?',style='Hint.TLabel').pack(anchor='w',pady=(7,2))
        ttk.Label(self.cell_info,text='A cell is one square section of the outdoor map. The game loads nearby sections as the player travels. You can build across their borders without noticing them.',style='Hint.TLabel',wraplength=390).pack(anchor='w')
        self.size_hint=tk.StringVar(self)
        ttk.Label(self.cell_info,textvariable=self.size_hint,style='Hint.TLabel',wraplength=390).pack(anchor='w',pady=(5,0))
        self.size.trace_add('write',self.update_size_hint);self.update_size_hint()
        self.ground_frame=ttk.Frame(f);ttk.Label(self.ground_frame,text='Base ground texture').pack(anchor='w',pady=(7,0))
        self.ground_choice=tk.StringVar(self);self.ground_hint=tk.StringVar(self);self.ground_entries={}
        from ftt.materials.texture_selector import TextureSwatch
        gr=ttk.Frame(self.ground_frame);gr.pack(fill='x',pady=(2,3));self.ground_swatch=TextureSwatch(gr,app,lambda:self.ground_entries.get(self.ground_choice.get()));self.ground_swatch.pack(side='left',padx=(0,8));controls=ttk.Frame(gr);controls.pack(side='left',fill='x',expand=True);ttk.Label(controls,textvariable=self.ground_choice,wraplength=275).pack(anchor='w');self.ground_combo=ttk.Button(controls,text='Browse ground textures…',command=self.choose_ground);self.ground_combo.pack(fill='x',pady=(3,0))
        self.ground_choice.trace_add('write',lambda *_:self.describe_ground())
        ttk.Label(self.ground_frame,textvariable=self.ground_hint,style='Hint.TLabel',wraplength=390).pack(anchor='w')
        self.error_text=tk.StringVar(self);ttk.Label(f,textvariable=self.error_text,foreground='#e5a3a3',wraplength=390).pack(anchor='w',pady=(5,0))
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(10,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.create_button=ttk.Button(bar,text='Create',style='Accent.TButton',command=self.submit);self.create_button.pack(side='right',padx=5)
        self.error_label=bar;self.change_kind();self.bind('<Escape>',lambda e:self.destroy());self.bind('<Return>',lambda e:self.submit());center_dialog(self,app);self.grab_set();self.name_entry.focus_set();self.name_entry.selection_range(0,'end')
    def change_kind(self):
        if self.exterior_only:self.kind.set('Exterior')
        w=self.workspace.app.world;slot=w.next_world_slot
        self.cell_info.pack_forget();self.extra.pack_forget();self.parent_label.pack_forget();self.advanced_btn.pack_forget();self.simple_size.pack_forget();self.ground_frame.pack_forget();self.error_text.set('')
        if self.kind.get()=='Exterior':
            self.description.configure(text='Build a camp, settlement or new landscape. Shape the terrain and place buildings and objects in World Builder.' if self.exterior_only else 'An outdoor worldspace with editable terrain and placed objects.');self.name.set(f'Exterior {slot+1}');self.edid.set(f'{worlds(w)[0].edid[:38]}_World{slot+1}');self.advanced_btn.pack(anchor='w',before=self.error_label);self.toggle_advanced();self.refresh_ground()
        else:
            self.description.configure(text='An indoor cell for rooms, buildings, vaults and other enclosed spaces.');self.name.set('');self.parent_label.configure(text='Added directly to your project.' if w.draft_anchor else 'Organized under: '+w.name);self.parent_label.pack(anchor='w',before=self.error_label)
        self.create_button.configure(text='Create outdoor area' if self.exterior_only else 'Create '+self.kind.get().lower());self.name_entry.focus_set();self.name_entry.selection_range(0,'end')
    def toggle_advanced(self):
        self.extra.pack_forget();self.simple_size.pack_forget();self.cell_info.pack_forget();self.ground_frame.pack_forget()
        if self.kind.get()=='Exterior':
            (self.extra if self.advanced.get() else self.simple_size).pack(fill='x',before=self.error_label)
            self.cell_info.pack(fill='x',before=self.error_label)
            self.ground_frame.pack(fill='x',before=self.error_label)
    def choose_size(self,event=None):
        value=self.sizes.get(self.simple_choice.get())
        if value is not None:self.size.set(value)
    def update_size_hint(self,*_):
        value=self.size.get()
        choice=next((label for label,n in self.sizes.items() if n==value),None)
        self.simple_choice.set(choice or f'Custom ({value} cells)')
        from world_capacity import parse_dimensions
        try:n,m=parse_dimensions(value)
        except ValueError:
            self.size_hint.set('Choose between 1 and 64 cells along each side.');return
        example='Good for a small camp.' if n*m==1 else 'Good for a settlement or several buildings.' if max(n,m)<=4 else 'Good for a larger landscape or several connected areas.'
        self.size_hint.set(f'{n} × {m} = {n*m} {"cell" if n*m==1 else "cells"} in total. {example} Larger areas take longer to generate and edit.')
    def refresh_ground(self):
        entries,preferred=ground_materials(self.workspace.app.game_master)
        previous=self.ground_entries.get(self.ground_choice.get())
        self.ground_entries={}
        for e in entries:
            label=e.name or e.edid or 'Ground material'
            if label in self.ground_entries:label=f'{label} — {e.edid or e.source}'
            if label in self.ground_entries:label=f'{label} ({e.id:08X})'
            self.ground_entries[label]=e.id
        self.ground_combo.configure(state='normal' if entries else 'disabled')
        chosen=previous if previous in self.ground_entries.values() else (preferred.id if preferred else None)
        self.ground_choice.set(next((label for label,t in self.ground_entries.items() if t==chosen),''));self.describe_ground()
    def choose_ground(self):
        from ftt.materials.texture_selector import choose_texture
        return choose_texture(self,self.workspace.app,self.ground_entries.values(),self.ground_entries.get(self.ground_choice.get()),lambda e:self.ground_choice.set(next(k for k,v in self.ground_entries.items() if v==e.id)))
    def describe_ground(self):
        self.ground_hint.set('This covers the whole terrain. Paint other materials over it later.' if self.ground_choice.get() else 'No ground materials available. Complete Game & NVForever Setup and wait for game data to finish loading.')
    def submit(self):
        if self.exterior_only:self.kind.set('Exterior')
        name=self.name.get().strip()
        if not name:self.error_text.set('Enter a location name.');return
        texture=None
        if self.kind.get()=='Exterior':
            if not self.ground_entries:self.refresh_ground()
            texture=self.ground_entries.get(self.ground_choice.get())
            if not texture:self.error_text.set('Select a base ground texture before creating an exterior.');return
        self.create_button.state(['disabled']);self.error_text.set('Creating location…');self.update_idletasks()
        a=self.workspace.app;before=a.world;before_slot=before.world_slot;before_next=before.next_world_slot;before_interior_count=len(before.interiors)
        try:
            if self.kind.get()=='Exterior':
                from world_capacity import parse_dimensions
                width,height=parse_dimensions(self.size.get())
                ok=self.workspace.create_exterior(name,self.edid.get().strip(),width,int(self.seed.get()),int(self.relief.get()),texture=texture,**({'size_y':height} if width!=height else {}))
            else:ok=self.workspace.create_interior(name)
        except Exception as exc:
            from diagnostics import log
            log.exception('Location creation failed: %s (%s)',name,self.kind.get())
            # A viewport or UI failure can happen after the model was committed.
            # Never invite a second Create click if the location already exists.
            committed=(a.world.world_slot!=before_slot or a.world.next_world_slot!=before_next or len(a.world.interiors)!=before_interior_count)
            if committed:
                a.dirty=True;a.queue_project_autosave();a.status.set('Location was added, but opening it failed. Open it from Locations. '+str(exc));self.destroy();return
            message=str(exc).strip() or type(exc).__name__
            self.error_text.set(message if isinstance(exc,ValueError) else f'Could not create location: {message} ({type(exc).__name__}). Details are in Diagnostics.');return
        finally:
            if self.winfo_exists():self.create_button.state(['!disabled'])
        if not ok:self.error_text.set('Creation could not proceed. Check the editor status and try again.');return
        callback=self.on_created;self.destroy()
        if callback:callback()
