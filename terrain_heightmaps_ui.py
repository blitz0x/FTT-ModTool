"""Contextual terrain generation/heightmap controls, owned by World Builder."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from window_policy import EditorWindow, center_dialog
from processing import processing
from terrain_heightmaps import PRESETS, image_info, import_heightmap, export_heightmap, generate, replacement


def open_tools(app):
    if app.world.draft_anchor:
        app.status.set('Create an outdoor area first.'); return
    old = getattr(app, 'heightmap_window', None)
    if old is not None and old.winfo_exists():
        if old.world is app.world: old.lift(); return old
        old.destroy()
    dialog = HeightmapTools(app); app.heightmap_window = dialog; return dialog


class HeightmapTools(EditorWindow):
    def __init__(self, app):
        super().__init__(app); self.app = app; self.world = app.world
        self.title('World Builder — Terrain generation & heightmaps'); self.transient(app)
        self.resizable(False, False)
        f = ttk.Frame(self, padding=14); f.pack(fill='both', expand=True)
        ttk.Label(f, text=f'{self.world.name} · {self.world.size} × {self.world.height_cells} cells', style='Title.TLabel').pack(anchor='w')
        ttk.Label(f, text=f'{self.world.n} × {self.world.ny} terrain vertices. Changes use the existing World Builder viewport and Undo.', style='Hint.TLabel', wraplength=440).pack(anchor='w', pady=(3,8))
        self.mode = tk.StringVar(self, value=PRESETS[0]); self.seed = tk.StringVar(self,value=str(self.world.seed)); self.low = tk.StringVar(self,value='512'); self.high = tk.StringVar(self,value=str(512+self.world.relief)); self.freq = tk.StringVar(self,value='4'); self.detail = tk.StringVar(self,value='4'); self.rough = tk.StringVar(self,value='0.5'); self.pad = tk.BooleanVar(self,value=True); self.flip = tk.BooleanVar(self,value=False); self.path = tk.StringVar(self); self.note = tk.StringVar(self)
        def field(parent, row, label, var, values=None):
            ttk.Label(parent,text=label).grid(row=row,column=0,sticky='w',pady=3)
            widget=ttk.Combobox(parent,textvariable=var,values=values,state='readonly',width=24) if values else ttk.Entry(parent,textvariable=var,width=26)
            widget.grid(row=row,column=1,sticky='ew',padx=(8,0),pady=3)
        bounds=ttk.LabelFrame(f,text='Elevation range (game units)',padding=8);bounds.pack(fill='x',pady=4)
        field(bounds,0,'Minimum',self.low);field(bounds,1,'Maximum',self.high)
        tabs=ttk.Notebook(f);tabs.pack(fill='both',expand=True,pady=4)
        proc=ttk.Frame(tabs,padding=8);tabs.add(proc,text='Procedural generation')
        field(proc,0,'Terrain type',self.mode,PRESETS);field(proc,1,'Seed',self.seed);field(proc,2,'Feature frequency (1–24)',self.freq);field(proc,3,'Detail layers (1–6)',self.detail);field(proc,4,'Roughness (0–1)',self.rough)
        ttk.Checkbutton(proc,text='Flatten initial arrival pad (cell 0,0)',variable=self.pad).grid(row=5,column=0,columnspan=2,sticky='w',pady=4)
        ttk.Button(proc,text='Generate terrain',style='Accent.TButton',command=self.generate).grid(row=6,column=0,columnspan=2,sticky='ew',pady=5)
        im=ttk.Frame(tabs,padding=8);tabs.add(im,text='Heightmaps')
        ttk.Label(im,text='Import grayscale PNG/TIFF or another supported image. Black = minimum, white = maximum; image top = north.',wraplength=420).pack(anchor='w')
        ttk.Button(im,text='Choose heightmap…',command=self.choose).pack(fill='x',pady=5);ttk.Label(im,textvariable=self.path,wraplength=420).pack(anchor='w');ttk.Checkbutton(im,text='Flip north/south',variable=self.flip).pack(anchor='w')
        ttk.Button(im,text='Import into current terrain',style='Accent.TButton',command=self.load).pack(fill='x',pady=4);ttk.Button(im,text='Export current terrain as 16-bit PNG…',command=self.export).pack(fill='x',pady=4)
        ttk.Label(f,text='Objects, paint, water and door identities are retained. Replacing heights discards saved road patches and exterior navigation drafts; check objects and landings afterwards.',style='Hint.TLabel',wraplength=440).pack(anchor='w',pady=4)
        ttk.Label(f,textvariable=self.note,wraplength=440).pack(anchor='w',pady=3);ttk.Button(f,text='Close',command=self.destroy).pack(anchor='e');center_dialog(self,app)
    def current(self):
        if self.app.world is not self.world or self.app.locations.visible_interior() or self.app.locations.visible_original(): raise ValueError('The active exterior changed. Reopen the terrain tools.')
        if self.app.locations.busy(): raise ValueError('Finish the current editing gesture first.')
        return self.world
    def choose(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[('Heightmap images','*.png *.tif *.tiff *.bmp *.jpg *.jpeg'),('All files','*.*')])
        if not path:return
        try:
            dims,bounds=image_info(path);self.path.set(path)
            if bounds:self.low.set(str(bounds[0]));self.high.set(str(bounds[1]))
            self.note.set(f'Image: {dims[0]} × {dims[1]} pixels. Resampled to the current world dimensions.' + (' Original elevation range restored.' if bounds else ' Set the desired minimum and maximum elevation.'))
        except Exception as exc:self.note.set(str(exc))
    def apply(self, label, make_rows):
        a=self.app
        try:
            w=self.current()
            if getattr(a,'road_window',None) is not None:raise ValueError('Close the active road editor before replacing terrain.')
            if not messagebox.askyesno(label,'Replace the entire current height surface? Objects and their coordinates, landscape paint, water and travel links remain. Saved road definitions and exterior navigation drafts are cleared. You can undo this change.',parent=self):return False
            with processing(self,label+'…'):
                candidate=replacement(w,make_rows(w));a.end_stroke();a.finish_edit();a.snapshot_fields(label,('heights','roads','navigation'));w.heights=candidate.heights;w.roads=candidate.roads;w.navigation=candidate.navigation;a.view.invalidate_terrain();a.finish_edit();a.sync();a.status.set(label+' complete. Check object heights and regenerate navigation.')
            self.note.set('Terrain updated. You can undo this change in World Builder.');return True
        except Exception as exc:
            self.note.set(str(exc));return False
    def generate(self):
        return self.apply('Generate landscape',lambda w:generate(w.n,w.ny,self.mode.get(),int(self.seed.get()),float(self.low.get()),float(self.high.get()),int(self.freq.get()),int(self.detail.get()),float(self.rough.get()),arrival_pad=self.pad.get()))
    def load(self):
        if not self.path.get():self.note.set('Choose a heightmap image first.');return False
        return self.apply('Import heightmap',lambda w:import_heightmap(self.path.get(),w.n,w.ny,float(self.low.get()),float(self.high.get()),flip_y=self.flip.get()))
    def export(self):
        try:
            w=self.current();path=filedialog.asksaveasfilename(parent=self,defaultextension='.png',filetypes=[('16-bit PNG','*.png')],initialfile=w.edid+'_heightmap.png')
            if path:
                with processing(self,'Exporting heightmap…'):lo,hi=export_heightmap(w,path)
                self.note.set(f'Exported {w.n} × {w.ny} PNG; elevation {lo:,} to {hi:,} units. Range stored in PNG metadata.')
        except Exception as exc:self.note.set(str(exc))
