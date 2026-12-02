"""Explicit local model and texture selection; commit one undoable project edit."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from dark_dialogs import filedialog,messagebox
from window_policy import EditorWindow
from model_import import read_model,find_texture,suggest_name,create_import,variant_row

def open_import(studio):
    app=studio.app
    if not app.require_master():return
    if getattr(app,"_publish_busy",False):studio.err("Wait for the current operation to finish.");return
    path=filedialog.askopenfilename(parent=studio,title='Import 3D model',filetypes=[('3D models','*.nif *.obj'),('Fallout New Vegas NIF','*.nif'),('Wavefront OBJ','*.obj')])
    if not path:return
    try:model=read_model(path)
    except Exception as exc:studio.err(exc);return
    win=EditorWindow(studio);win.title('Import 3D model | Asset Studio');win.geometry('820x560');win.minsize(650,450)
    f=ttk.Frame(win,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Import static model',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text=f'{Path(path).name} • '+('Experimental OBJ conversion (triangulated, UV-mapped, Z up)' if Path(path).suffix.lower()=='.obj' else 'Native NIF (existing collision retained)')+'\nAll textures will be embedded in the project. Collision is optional; existing native collision is preserved.',wraplength=740).pack(anchor='w',pady=5)
    bar=ttk.Frame(f);bar.pack(fill='x');name=tk.StringVar(win,value=suggest_name(path));ttk.Label(bar,text='Editor ID').pack(side='left');ttk.Entry(bar,textvariable=name).pack(side='left',fill='x',expand=True,padx=8)
    obj=Path(path).suffix.lower()=='.obj';scale=tk.StringVar(win,value='1.0')
    if obj:
        sizebar=ttk.Frame(f);sizebar.pack(fill='x',pady=4);ttk.Label(sizebar,text='Import Scale (game units per OBJ unit)').pack(side='left');ttk.Entry(sizebar,textvariable=scale,width=12).pack(side='left',padx=8)
    box_collision=tk.BooleanVar(win,value=False)
    if obj:ttk.Checkbutton(f,text='Generate experimental static box collider (solid props only)',variable=box_collision).pack(anchor='w',pady=4)
    root=tk.StringVar(win,value=str(Path(path).parent));paths=dict(getattr(model,'texture_hints',{}));slots={str(i):(s,p) for i,(s,p) in enumerate(model.slots()) if p}
    tree=ttk.Treeview(f,columns=('slot','source','file'),show='headings',selectmode='browse');tree.heading('slot',text='Slot');tree.heading('source',text='Model texture reference');tree.heading('file',text='Local texture file');tree.column('slot',width=75,stretch=False);tree.column('source',width=280);tree.column('file',width=280);tree.pack(fill='both',expand=True,pady=8)
    status=tk.StringVar(win)
    def refresh():
        sel=tree.selection();tree.delete(*tree.get_children())
        for i,(slot,src) in slots.items():tree.insert('','end',iid=i,values=(f'{slot[0]} / {slot[1]}',src,str(paths.get(slot,'Missing — choose file'))))
        if sel and tree.exists(sel[0]):tree.selection_set(sel[0])
        status.set(f'{len(paths)} / {len(slots)} texture slots resolved')
        commit.configure(state='normal' if len(paths)==len(slots) else 'disabled')
    def scan():
        for slot,src in slots.values():
            if slot not in paths:
                found=find_texture(root.get(),src)
                if found:paths[slot]=found
        refresh()
    def choose_root():
        value=filedialog.askdirectory(parent=win,title='Choose texture folder',initialdir=root.get())
        if value:root.set(value);scan()
    def choose():
        sel=tree.selection()
        if not sel:return
        slot,src=slots[sel[0]];value=filedialog.askopenfilename(parent=win,title='Choose texture for '+src,initialdir=root.get(),filetypes=[('Textures','*.dds *.png *.jpg *.jpeg'),('DDS','*.dds'),('PNG','*.png'),('JPEG','*.jpg *.jpeg')])
        if value:paths[slot]=Path(value);refresh()
    controls=ttk.Frame(f);controls.pack(fill='x');ttk.Button(controls,text='Locate textures folder…',command=choose_root).pack(side='left');ttk.Button(controls,text='Choose selected texture…',command=choose).pack(side='left',padx=5);tree.bind('<Double-Button-1>',lambda e:choose())
    ttk.Label(f,textvariable=status).pack(anchor='w',pady=6)
    def apply():
        try:
            from background_publish import run_job
            from edit_history import clone_world
            from core import World
            from asset_workshop_ui import AssetWorkshop
            app.finish_edit();app.settings();expected=app.world;revision=app.workspace_revision;master=app.game_master
            detached=World(**clone_world(expected.__dict__));edid=name.get().strip();files=dict(paths);factor=float(scale.get()) if obj else 1.0
            if obj and factor!=1.0:
                converted=read_model(path,factor)
                if list(converted.slots())!=list(model.slots()):raise ValueError('OBJ material slots changed; reopen the import dialog.')
            else:converted=model
            if box_collision.get():
                from collision import generate
                converted=generate(converted)
            candidate,base=run_job(win,app,'Importing model…',lambda c:(c.stage('Embedding model and textures…'),create_import(detached,master,converted,files,edid))[1])
            if app.world is not expected or app.workspace_revision!=revision or app.game_master is not master:raise ValueError('Project changed during import; retry.')
            app.commit_scoped_world('Import custom 3D model',candidate);app.sync();app.kind.set('Custom objects');app.query.set('');app.refresh_assets();app.queue_project_autosave()
            row=variant_row(studio.index,candidate.custom_records[str(base)],base)
            win.destroy();return AssetWorkshop(studio,row,base)
        except Exception as exc:messagebox.showerror('Import 3D model',str(exc),parent=win if win.winfo_exists() else studio)
    footer=ttk.Frame(f);footer.pack(fill='x',side='bottom');ttk.Button(footer,text='Cancel',command=win.destroy).pack(side='right');commit=ttk.Button(footer,text='Import into project & edit',style='Accent.TButton',command=apply);commit.pack(side='right',padx=6);scan();return win
