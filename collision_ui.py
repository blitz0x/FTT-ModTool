"""Collision Studio: review an experimental static collision before committing it."""
import tkinter as tk
from tkinter import ttk, filedialog
from dark_dialogs import messagebox
from window_policy import EditorWindow
from collision import MATERIALS,SHAPES,bounds,root_info,commit_variant,hulls,hull_edges,SCALE
from meshes import parse_nif
from collision_surface import SHAPE, read_proxy, surface_hulls

def open_collision(workshop):
    if getattr(workshop,'collision_window',None) and workshop.collision_window.winfo_exists():
        workshop.collision_window.lift();return workshop.collision_window
    try:
        workshop.check_project();root_info(workshop.variant.model)
    except ValueError as e:messagebox.showerror('Collision Studio',str(e),parent=workshop);return
    win=EditorWindow(workshop);workshop.collision_window=win;win.title('Collision Studio');win.geometry('850x660');win.minsize(650,530)
    f=ttk.Frame(win,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Collision Studio • Static',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text='Experimental fixed collision. Box and Convex Hull fill concavities. Compound creates one hull per connected mesh island; connected openings can still be filled. Mesh Surface preserves openings using up to 64 thin triangle prisms; use a simplified proxy OBJ for complex models. Review the overlay. All instances share collision.',wraplength=780).pack(anchor='w',pady=5)
    from asset_workshop_ui import AssetModelView
    canvas=tk.Canvas(f,bg='#10151b',highlightthickness=0);canvas.pack(fill='both',expand=True,pady=6)
    view=AssetModelView(canvas,workshop.preview.renderer);view.set(workshop.mesh)
    ttk.Label(f,text='Drag to orbit · middle drag to pan · wheel to zoom · Home to frame. Orange lines = collider.',style='Hint.TLabel').pack(anchor='w')
    shape_row=ttk.Frame(f);shape_row.pack(fill='x');shape=tk.StringVar(win,value='Box');ttk.Label(shape_row,text='Collision Shape').pack(side='left');ttk.Combobox(shape_row,textvariable=shape,values=SHAPES,state='readonly',width=34).pack(side='left',padx=5)
    row=ttk.Frame(f);row.pack(fill='x',pady=5);material=tk.StringVar(win,value='Stone');padding=tk.StringVar(win,value='0');minimum=tk.StringVar(win,value='1')
    ttk.Label(row,text='Surface Material').pack(side='left');ttk.Combobox(row,textvariable=material,values=list(MATERIALS),state='readonly',width=18).pack(side='left',padx=5)
    for label,v in [('Padding',padding),('Min Thickness',minimum)]:
        ttk.Label(row,text=label).pack(side='left',padx=(8,2));entry=ttk.Entry(row,textvariable=v,width=7);entry.pack(side='left')
        if v is padding:padding_entry=entry
    proxy_path=tk.StringVar(win,value='');proxy_scale=tk.StringVar(win,value='1')
    proxy_row=ttk.Frame(f);proxy_row.pack(fill='x',pady=3)
    def choose_proxy():
        path=filedialog.askopenfilename(parent=win,title='Choose collision-only OBJ',filetypes=[('Wavefront OBJ','*.obj')])
        if path:proxy_path.set(path);shape.set(SHAPE)
    ttk.Button(proxy_row,text='Load collision proxy OBJ…',command=choose_proxy).pack(side='left')
    ttk.Button(proxy_row,text='Use model geometry',command=lambda:proxy_path.set('')).pack(side='left',padx=5)
    ttk.Label(proxy_row,text='Proxy Scale').pack(side='left');ttk.Entry(proxy_row,textvariable=proxy_scale,width=7).pack(side='left',padx=4)
    proxy_label=tk.StringVar(win,value='Source: visible model');ttk.Label(f,textvariable=proxy_label,wraplength=780).pack(anchor='w')
    status=tk.StringVar(win);ttk.Label(f,textvariable=status,wraplength=780).pack(anchor='w')
    mesh=parse_nif(workshop.variant.model.raw);reviewed_proxy=None
    def refresh(*_):
        nonlocal reviewed_proxy
        reviewed_proxy=None;view.collision_box=None;view.collision_edges=[]
        proxy_label.set('Source: '+(proxy_path.get() if proxy_path.get() and shape.get()==SHAPE else 'visible model'))
        try:
            if shape.get()=='Box':
                padding_entry.configure(state='normal');box=bounds(mesh,float(padding.get()),float(minimum.get()));view.collision_box=box
                status.set('Collider dimensions (game units): '+' × '.join(f'{b-a:.2f}' for a,b in box))
            else:
                padding_entry.configure(state='disabled')
                if shape.get()==SHAPE:
                    reviewed_proxy=read_proxy(proxy_path.get(),float(proxy_scale.get())) if proxy_path.get() else None
                    h=surface_hulls(reviewed_proxy if reviewed_proxy is not None else mesh,float(minimum.get()))
                else:h=hulls(mesh,shape.get(),float(minimum.get()))
                view.collision_edges=hull_edges([([tuple(x*SCALE for x in v) for v in vertices],planes) for vertices,planes,_ in h])
                status.set(f'{len(h)} '+('triangle prism(s)' if shape.get()==SHAPE else 'hull(s)')+f' • {sum(len(x[0]) for x in h)} vertices • {sum(len(x[1]) for x in h)} supporting planes. '+('Thickness is centered on each triangle; check alignment and openings.' if shape.get()==SHAPE else 'Min thickness applies to planar islands; box padding is ignored.'))
            button.configure(state='normal')
        except (ValueError,OSError) as e:status.set(str(e));button.configure(state='disabled')
        view.draw()
    pending=None
    def schedule(*_):
        nonlocal pending
        if pending is not None:win.after_cancel(pending)
        button.configure(state='disabled')
        def update():
            nonlocal pending
            pending=None;refresh()
        pending=win.after(150,update)
    def apply():
        try:
            workshop.check_project();app=workshop.studio.app
            if workshop.paint_window is not None and workshop.paint_window.winfo_exists():raise ValueError('Finish and close Texture Paint before changing collision.')
            result,model=commit_variant(app.world,workshop.project_variant,material.get(),float(padding.get()) if shape.get()=='Box' else 0.,float(minimum.get()),shape.get(),reviewed_proxy if shape.get()==SHAPE else None)
            app.snapshot_fields('Generate static collision',shared=('variant_assets',));app.world.variant_assets=result.variant_assets
            workshop.variant.model=model;workshop.variant_source=result.variant_assets
            # The variant's library must read the new project NIF, not a stale cache.
            from meshes import MeshLibrary
            workshop.variant.library=MeshLibrary(workshop.studio.root,result.variant_assets,app.world.pbr_materials)
            app.finish_edit();app.ensure_mesh_library();app.request_redraw();workshop.collision_show.set(True);workshop.refresh();workshop.status.set('Experimental static collision saved to project. Publish and test collision in game.');win.destroy()
        except Exception as e:messagebox.showerror('Collision Studio',str(e),parent=win)
    footer=ttk.Frame(f);footer.pack(fill='x',pady=5);ttk.Button(footer,text='Cancel',command=win.destroy).pack(side='right');button=ttk.Button(footer,text='Apply experimental collider',style='Accent.TButton',command=apply);button.pack(side='right',padx=6)
    for v in (padding,minimum,shape,proxy_path,proxy_scale):v.trace_add('write',schedule)
    refresh();return win
