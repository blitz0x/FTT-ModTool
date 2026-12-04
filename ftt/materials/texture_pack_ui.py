"""Project-specific texture pack list. Original packs never edited in place."""
import tkinter as tk
from tkinter import ttk, filedialog
from dark_dialogs import messagebox
from window_policy import EditorWindow
from background_publish import run_job, PublishCancelled
import texture_packs as packs


def open_packs(app):
    existing=getattr(app,'texture_pack_window',None)
    if existing and existing.winfo_exists():existing.lift();return existing
    d=EditorWindow(app);app.texture_pack_window=d;d.title('Texture Packs | Project sources');d.geometry('830x540');d.minsize(700,440)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Texture Packs',style='Title.TLabel').pack(anchor='w')
    ttk.Label(f,text='Install loose DDS textures from a ZIP or extracted folder into your local library. Add packs to this project, then paint or replace their textures. Only your edits are published with the project.',wraplength=760,style='Hint.TLabel').pack(anchor='w',pady=(4,8))
    bar=ttk.Frame(f);bar.pack(fill='x',pady=3)
    pane=ttk.Panedwindow(f,orient='horizontal');pane.pack(fill='both',expand=True)
    a=ttk.Frame(pane,padding=5);b=ttk.Frame(pane,padding=5);pane.add(a,weight=1);pane.add(b,weight=1)
    ttk.Label(a,text='Installed texture library',style='Section.TLabel').pack(anchor='w')
    ttk.Label(b,text='Project priority • last wins',style='Section.TLabel').pack(anchor='w')
    def tree(parent):
        x=ttk.Frame(parent);x.pack(fill='both',expand=True);t=ttk.Treeview(x,columns=('count',),show='tree headings',selectmode='browse');t.heading('#0',text='Texture pack');t.heading('count',text='DDS files');t.column('#0',width=220);t.column('count',width=72,stretch=False);sb=ttk.Scrollbar(x,command=t.yview);t.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');t.pack(fill='both',expand=True);return t
    lib=tree(a);active=tree(b);status=tk.StringVar(d)
    ttk.Label(b,text='↓ Your project overrides all packs',style='Hint.TLabel').pack(anchor='w',pady=4)
    world=app.world
    def ready():
        if app.world is not world:raise ValueError('Project or location changed. Close and reopen Texture Packs.')
        if getattr(app,'_publish_busy',False):raise ValueError('Finish publishing before changing texture sources.')
    def refresh(select=None):
        lib.delete(*lib.get_children());active.delete(*active.get_children());root=packs.library_root();entries={}
        if root.is_dir():
            for p in sorted(root.iterdir()):
                if not p.is_dir() or not p.name.startswith(packs.PREFIX):continue
                try:meta=packs.manifest(p);entries[p.name]=meta;lib.insert('','end',iid=p.name,text=meta['label'],values=(sum(k.endswith('.dds') for k in meta['files']),))
                except (ValueError,OSError):continue
        for n in app.world.texture_packs:
            meta=entries.get(n);active.insert('','end',iid=n,text=meta['label'] if meta else n+' (missing)',values=(sum(k.endswith('.dds') for k in meta['files']) if meta else 'Missing',))
        if select and active.exists(select):active.selection_set(select)
        status.set(f'{len(app.world.texture_packs)} packs selected • installed with the project on build or normal installation')
    def change(ids,select=None):
        ready();packs.validate_ids(ids)
        if ids==app.world.texture_packs:return
        app.snapshot_fields('Change texture packs',shared=('texture_packs',));app.world.texture_packs=ids;app.finish_edit();app.ensure_mesh_library();app.request_redraw();app.workflows.refresh();refresh(select)
    def guard(fn):
        try:fn()
        except PublishCancelled:status.set('Cancelled.')
        except Exception as exc:messagebox.showerror('Texture packs',str(exc),parent=d)
    def install(folder=False):
        ready();source=filedialog.askdirectory(parent=d,title='Select extracted pack or textures folder') if folder else filedialog.askopenfilename(parent=d,title='Select texture pack ZIP',filetypes=[('ZIP archive','*.zip')])
        if not source:return
        if not messagebox.askyesno('Import loose textures','Import only DDS textures and PBR material TOML files? Plugins, meshes, installers and other files will not be installed. For archives with options, extract and choose the desired variant first.',parent=d):return
        name=run_job(d,app,'Importing texture pack…',lambda c:packs.import_pack(source,control=c));change([*app.world.texture_packs,name],name)
    def add():
        sel=lib.selection()
        if sel and sel[0] not in app.world.texture_packs:change([*app.world.texture_packs,sel[0]],sel[0])
    def remove():
        sel=active.selection()
        if sel:change([n for n in app.world.texture_packs if n!=sel[0]])
    def move(delta):
        sel=active.selection()
        if not sel:return
        ids=list(app.world.texture_packs);i=ids.index(sel[0]);j=i+delta
        if 0<=j<len(ids):ids[i],ids[j]=ids[j],ids[i];change(ids,sel[0])
    def edit():
        ready()
        from ftt.materials.global_texture_ui import open_editor
        open_editor(app,pack_only=True)
    for label,cmd in [('Install ZIP…',lambda:install()),('Install folder…',lambda:install(True)),('Add selected to project →',add)]:ttk.Button(bar,text=label,command=lambda fn=cmd:guard(fn)).pack(side='left',padx=(0,5))
    tools=ttk.Frame(b);tools.pack(fill='x')
    for label,cmd in [('Move up',lambda:move(-1)),('Move down',lambda:move(1)),('Remove',remove)]:ttk.Button(tools,text=label,command=lambda fn=cmd:guard(fn)).pack(side='left',padx=(0,3))
    bottom=ttk.Frame(f);bottom.pack(fill='x',pady=(8,0));ttk.Button(bottom,text='Edit pack textures…',style='Accent.TButton',command=lambda:guard(edit)).pack(side='left');ttk.Button(bottom,text='Close',command=d.destroy).pack(side='right')
    ttk.Label(f,textvariable=status,style='Hint.TLabel',wraplength=760).pack(anchor='w');lib.bind('<Double-Button-1>',lambda e:guard(add));refresh();return d
