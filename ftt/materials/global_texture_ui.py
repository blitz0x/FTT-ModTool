"""Small project-global texture editor. No game asset records or PBR required."""
import io
import tkinter as tk
from tkinter import ttk, filedialog
from dark_dialogs import messagebox
from PIL import Image, ImageTk
from window_policy import EditorWindow
from ftt.materials.global_textures import GROUPS, TITLE, category, catalog, decode, commit
from ftt.materials.texture_import import import_texture
from ftt.materials.global_material_paint import saved_material, commit_pbr, reset_pbr, open_painter
from background_publish import run_job, PublishCancelled


def open_editor(app,group=None,path=None,pack_only=False):
    group=group or ("Texture packs" if pack_only else category(path))
    app.ensure_mesh_library()
    library=app.mesh_library
    if not library and not app.world.global_textures and not app.world.pbr_materials:
        messagebox.showinfo('Global textures','Load game data first to find the original textures.',parent=app);return None
    if pack_only:
        from ftt.materials.global_textures import target
        from ftt.materials.reflection_tools import pack_diffuses
        sources=getattr(library,'texture_sources',{})
        paths=[]
        for key in sorted(set(sources)|{'textures/'+p+'.dds' for p in pack_diffuses(sources)}):
            try:paths.append(target(key))
            except ValueError:pass
    else:
        try:
            paths=run_job(app,app,'Finding shared game textures…',lambda c:catalog(library,group,tuple(app.world.global_textures)+tuple(e["diffuse"] for e in app.world.pbr_materials.values()),c))
        except PublishCancelled:return None
        except Exception as exc:messagebox.showerror('Global textures',str(exc),parent=app);return None
    if not paths:
        messagebox.showinfo('Global textures','No matching DDS textures were found in the loaded Data folder or archives. Check the game data source.',parent=app);return None
    return GlobalTextureEditor(app,library,group,paths,path)


class GlobalTextureEditor(EditorWindow):
    def __init__(self,app,library,group,paths,path=None):
        super().__init__(app);self.app=app;self.library=library;self.paths=paths;self.expected=app.world.global_textures;self.expected_pbr=app.world.pbr_materials;self.expected_packs=app.world.texture_packs;self.photo=None;self.raw=None;self.path=None;self.painter=None
        self.title(group+' | Globals');self.geometry('1180x740');self.minsize(860,500)
        f=ttk.Frame(self,padding=10);f.pack(fill='both',expand=True)
        ttk.Label(f,text=group,style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Shared texture replacement • affects every matching game path • original files remain untouched',style='Hint.TLabel').pack(anchor='w',pady=(2,8))
        pane=ttk.Panedwindow(f,orient='horizontal');pane.pack(fill='both',expand=True)
        left=ttk.Frame(pane,padding=4);right=ttk.Frame(pane,padding=4);pane.add(left,weight=2);pane.add(right,weight=3)
        self.query=tk.StringVar(self);ttk.Label(left,text='Find texture').pack(anchor='w');ttk.Entry(left,textvariable=self.query).pack(fill='x',pady=3)
        listframe=ttk.Frame(left);listframe.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(listframe,columns=('state',),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Texture path');self.tree.heading('state',text='Status');self.tree.column('#0',width=330);self.tree.column('state',width=82,stretch=False)
        scroll=ttk.Scrollbar(listframe,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.select);self.tree.bind('<Double-Button-1>',lambda e:self.paint_material() if self.path and saved_material(self.expected_pbr,self.path) else self.paint());self.query.trace_add('write',lambda *_:self.populate())
        self.detail=tk.StringVar(self);ttk.Label(right,textvariable=self.detail,wraplength=440).pack(anchor='w',fill='x',pady=3)
        self.canvas=tk.Canvas(right,bg='#10151b',highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.draw())
        bar=ttk.Frame(right);bar.pack(fill='x',pady=(6,2));bar2=ttk.Frame(right);bar2.pack(fill='x',pady=(0,6))
        self.buttons=[]
        for label,action in [('Paint texture…',self.paint),('Material brush…',self.paint_material),('Import replacement…',self.import_image),('Export PNG…',self.export_image),('Reset to source',self.reset)]:
            b=ttk.Button(bar if len(self.buttons)<2 else bar2,text=label,command=action);b.pack(side='left',padx=(0,3));self.buttons.append(b)
        self.status=tk.StringVar(self);ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=900).pack(fill='x',pady=4)
        self.populate(path or (TITLE if group==GROUPS[1] else paths[0]));self.protocol('WM_DELETE_WINDOW',self.close)
    def populate(self,selected=None):
        selected=selected or self.path;self.tree.delete(*self.tree.get_children());query=self.query.get().lower();matches=[p for p in self.paths if query in p];shown=matches[:2000]
        if selected in matches and selected not in shown:shown.append(selected)
        for p in shown:self.tree.insert('','end',iid=p,text=p.removeprefix('textures/'),values=('PBR' if saved_material(self.expected_pbr,p) else 'Modified' if p in self.expected else 'Pack' if p in getattr(self.library,'texture_sources',{}) else 'Original',))
        if shown:
            p=selected if selected in shown else shown[0];self.tree.selection_set(p);self.tree.see(p);self.select()
        else:self.path=None;self.raw=None;self.detail.set('No matching textures');self.draw();self.update_buttons()
        self.status.set(f'{len(matches):,} matching textures'+(' • showing first 2,000; search to narrow' if len(matches)>2000 else '')+' • edits included in full mod publishing')
    def select(self,event=None):
        selected=self.tree.selection()
        if not selected:return
        path=selected[0];self.path=path;self.raw=None
        try:
            entry=saved_material(self.expected_pbr,path)
            self.raw=decode(entry['albedo']) if entry and 'albedo' in entry else decode(self.expected[path]) if path in self.expected else self.library.read_asset(path) if self.library else None
            if not self.raw:raise ValueError('Original texture unavailable; load game data.')
            with Image.open(io.BytesIO(self.raw)) as im:self.detail.set(f'{path}\n{im.width} × {im.height} • '+('Project PBR material' if entry else 'Project replacement' if path in self.expected else 'Texture pack: '+self.library.texture_sources[path].name if path in getattr(self.library,'texture_sources',{}) else 'Original game texture'))
        except Exception as exc:self.raw=None;self.detail.set(path+'\n'+str(exc))
        self.draw();self.update_buttons()
    def draw(self):
        c=self.canvas;c.delete('all');self.photo=None
        if not self.raw:return
        try:
            with Image.open(io.BytesIO(self.raw)) as im:
                im=im.convert('RGBA');im.thumbnail((max(1,c.winfo_width()-12),max(1,c.winfo_height()-12)),Image.Resampling.LANCZOS)
                # Checkerboard shows transparent regions on logo and interface textures.
                from PIL import ImageDraw
                bg=Image.new('RGBA',im.size,'#424952');d=ImageDraw.Draw(bg)
                for y in range(0,im.height,16):
                    for x in range(0,im.width,16):
                        if (x//16+y//16)%2:d.rectangle((x,y,x+15,y+15),fill='#252c34')
                bg.alpha_composite(im);self.photo=ImageTk.PhotoImage(bg,master=self)
            c.create_image(c.winfo_width()//2,c.winfo_height()//2,image=self.photo)
        except Exception as exc:c.create_text(10,10,text=str(exc),anchor='nw',fill='white')
    def update_buttons(self):
        entry=saved_material(self.expected_pbr,self.path) if self.path else None
        for i,b in enumerate(self.buttons):
            enabled=(bool(self.raw) and not entry) if i in (0,2) else bool(self.raw) if i in (1,3) else self.path in self.expected or bool(entry)
            b.state(['!disabled'] if enabled else ['disabled'])
    def save(self,path,raw,expected):
        if self.app.world.texture_packs is not self.expected_packs:raise ValueError("Texture sources changed. Reopen the texture editor.")
        self.expected=commit(self.app,path,raw,expected);self.library=self.app.mesh_library;self.populate(path);self.status.set('Saved to project. Publish the full mod to install this shared texture replacement.')
    def paint(self):
        if not self.raw or saved_material(self.expected_pbr,self.path):return
        if self.painter is not None and self.painter.winfo_exists():self.painter.lift();return self.painter
        from ftt.materials.texture_paint_ui import TexturePaintStudio
        path=self.path;expected=self.expected
        def apply(raw):
            nonlocal expected
            self.save(path,raw,expected);expected=self.expected
        self.painter=TexturePaintStudio(self,self.raw,apply,title='Global texture paint — '+path.rsplit('/',1)[-1]);return self.painter
    def paint_material(self):
        if not self.raw:return
        if self.painter is not None and self.painter.winfo_exists():self.painter.lift();return self.painter
        path=self.path;expected=self.expected;expected_pbr=self.expected_pbr
        def save_color(raw):
            nonlocal expected
            self.save(path,raw,expected);expected=self.expected
        def save_pbr(entry):
            nonlocal expected,expected_pbr
            if self.app.world.texture_packs is not self.expected_packs:raise ValueError("Texture sources changed. Reopen the texture editor.")
            self.expected,self.expected_pbr=commit_pbr(self.app,path,entry,expected,expected_pbr)
            expected,expected_pbr=self.expected,self.expected_pbr;self.library=self.app.mesh_library;self.populate(path);self.status.set('Saved global material and editable layers to project.')
        try:
            if self.app.world.global_textures is not expected or self.app.world.pbr_materials is not expected_pbr:raise ValueError('Project textures changed. Reopen this editor.')
            self.painter=open_painter(self,path,self.raw,self.library,saved_material(expected_pbr,path),save_color,save_pbr);return self.painter
        except PublishCancelled:return None
        except Exception as exc:messagebox.showerror('Material brush',str(exc),parent=self)
    def import_image(self):
        if not self.raw or saved_material(self.expected_pbr,self.path):return
        filename=filedialog.askopenfilename(parent=self,title='Import replacement image',filetypes=[('Texture images','*.dds *.png *.jpg *.jpeg')]);path=self.path
        if not filename:return
        try:self.save(path,import_texture(filename),self.expected)
        except Exception as exc:messagebox.showerror('Global textures',str(exc),parent=self)
    def export_image(self):
        if not self.raw:return
        filename=filedialog.asksaveasfilename(parent=self,defaultextension='.png',filetypes=[('PNG image','*.png')],initialfile=self.path.rsplit('/',1)[-1][:-4]+'.png')
        if filename:
            try:
                with Image.open(io.BytesIO(self.raw)) as im:im.convert('RGBA').save(filename)
            except Exception as exc:messagebox.showerror('Global textures',str(exc),parent=self)
    def reset(self):
        if self.path not in self.expected and not saved_material(self.expected_pbr,self.path):return
        if not messagebox.askyesno('Reset global texture','Remove the project replacement? The active source texture returns after republishing. Undo is available.',parent=self):return
        try:
            if saved_material(self.expected_pbr,self.path):
                self.expected,self.expected_pbr=reset_pbr(self.app,self.path,self.expected,self.expected_pbr);self.library=self.app.mesh_library;self.populate(self.path)
            else:self.save(self.path,None,self.expected)
        except Exception as exc:messagebox.showerror('Global textures',str(exc),parent=self)
    def close(self):
        if self.painter is not None and self.painter.winfo_exists() and not self.painter.close():return
        self.destroy()
