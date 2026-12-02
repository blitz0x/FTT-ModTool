"""Project-wide authored materials. Map preview is inspection, not shader parity."""
import base64, io, tkinter as tk
from pathlib import Path
from tkinter import colorchooser
from pbr_library import Library,write_pack,project_copy,MAX_ITEMS
from ftt.materials.pbr_creator import PRESETS,make_maps,prepare,render,bake,read_pixels,LIGHTING,SHAPES,SHAPE_LABELS
from ftt.materials.texture_import import import_texture,validate_dds
from tkinter import ttk
from dark_dialogs import filedialog,messagebox
from window_policy import EditorWindow
from background_publish import run_job,PublishCancelled
from ftt.materials.pbr_materials import ROLES,SCALARS,NEW_SCALARS,stem,validate_entry,inspect_dds,import_map,pack_orm

class MaterialStudio(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.source=app.world.pbr_materials;self.maps={};self.key=None;self.photo=None;self.albedo=None;self.game_color=None;self.procedural_source=True;self.gen_cache=None;self.library_key=None;self.library=Library(Path(app.preferences_path).parent/'MaterialLibrary');self.preview_job=None;self.preview_cache=None;self.live_photo=None;self.thumb_job=None;self.thumbs={};self.gpu_preview=None;self.gpu_error=None;self.generated_pixels=None;self.generated_signature=None
        self.title('PBR Material Studio');self.geometry('1450x850');self.minsize(1120,700)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='PBR Material Studio',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Create reusable materials in your library, then assign copies to project surfaces. See Engine support for limits.',wraplength=920).pack(anchor='w',pady=(4,10))
        self.status=tk.StringVar(self,value='Start with New material or select a library material. Save to library to reuse it in any project.');footer=ttk.Frame(f);footer.pack(side='bottom',fill='x');ttk.Button(footer,text='Close',command=self.destroy).pack(side='right');ttk.Button(footer,text='Apply to project',command=self.save).pack(side='right',padx=5);ttk.Button(footer,text='Save to library',style='Accent.TButton',command=self.save_library).pack(side='right',padx=5);ttk.Label(f,textvariable=self.status,wraplength=900).pack(side='bottom',fill='x',pady=4)
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True);left=ttk.Frame(body,padding=6);right=ttk.Frame(body,padding=6);body.add(left,weight=1);body.add(right,weight=2);visual=ttk.Frame(body,padding=6);body.add(visual,weight=3)
        ttk.Button(left,text='New material',style='Accent.TButton',command=self.new).pack(fill='x',pady=(0,5))
        lists=ttk.Notebook(left);lists.pack(fill='both',expand=True);self.library_lists=lists;project_list=ttk.Frame(lists);library_list=ttk.Frame(lists);self.project_list=project_list;self.library_list=library_list;lists.add(library_list,text='Personal library');lists.add(project_list,text='Project materials')
        # Reserve action controls before the expandable lists, even on short screens.
        actions=ttk.Frame(library_list);actions.pack(side='bottom',fill='x')
        ttk.Button(actions,text='Import 16 example materials…',command=self.import_examples).pack(fill='x',pady=3)
        ttk.Button(actions,text='Import material pack…',command=self.import_library).pack(fill='x')
        ttk.Button(actions,text='Share selected materials…',command=self.share_library).pack(fill='x',pady=3)
        ttk.Button(actions,text='Remove selected from library',command=self.remove_library).pack(fill='x')
        ttk.Button(actions,text='Clean up exact duplicates…',command=self.cleanup_duplicates).pack(fill='x',pady=3)
        ttk.Button(actions,text='Library folder…',command=lambda:messagebox.showinfo('Personal library folder',str(self.library.root),parent=self)).pack(fill='x',pady=3)
        ttk.Label(actions,text='Ctrl / Shift: multi-select. Library is independent of projects.',wraplength=220,style='Hint.TLabel').pack(fill='x')
        r=ttk.Frame(project_list);r.pack(fill='both',expand=True,pady=4);self.tree=ttk.Treeview(r,show='tree',selectmode='browse',height=3);scroll=ttk.Scrollbar(r,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select)
        ttk.Button(project_list,text='Remove from project',command=self.remove).pack(fill='x',pady=3)
        
        ttk.Style(self).configure('MaterialLibrary.Treeview',rowheight=48);r=ttk.Frame(library_list);r.pack(fill='both',expand=True,pady=4);self.library_tree=ttk.Treeview(r,show='tree',selectmode='extended',height=3,style='MaterialLibrary.Treeview');scroll=ttk.Scrollbar(r,command=self.library_tree.yview);self.library_tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.library_tree.pack(side='left',fill='both',expand=True);self.library_tree.bind('<<TreeviewSelect>>',self.select_library)
        tabs=ttk.Notebook(right);tabs.pack(fill='both',expand=True);self.material_tabs=tabs;right=ttk.Frame(tabs,padding=5);self.maps_tab=right;creator=ttk.Frame(tabs,padding=5);self.creator_tab=creator;tabs.add(creator,text='Create material');tabs.add(right,text='Maps & settings');support=ttk.Frame(tabs,padding=10);tabs.add(support,text='Engine support');self.build_support(support)
        self.material_name=tk.StringVar(self,value='Untitled material');ttk.Label(right,text='Material name (library)').pack(anchor='w');ttk.Entry(right,textvariable=self.material_name).pack(fill='x',pady=(0,6));self.diffuse=tk.StringVar(self);ttk.Label(right,text='Resolved diffuse path (textures/…/*.dds or .tga)').pack(anchor='w');ttk.Entry(right,textvariable=self.diffuse).pack(fill='x',pady=(2,8))
        r=ttk.Frame(right);r.pack(fill='x',pady=3);ttk.Button(r,text='Import base color…',command=self.import_color).pack(side='left',fill='x',expand=True);ttk.Button(r,text='Preview game texture',command=self.load_game_color).pack(side='left',fill='x',expand=True);ttk.Button(r,text='Clear',command=self.clear_color).pack(side='right')
        self.color_label=tk.StringVar(self,value='No embedded base color');ttk.Label(right,textvariable=self.color_label,style='Hint.TLabel').pack(anchor='w')
        self.include_color=tk.BooleanVar(self,value=False);ttk.Checkbutton(right,text='Publish base color replacement (all matching surfaces)',variable=self.include_color).pack(anchor='w')
        self.labels={};self.scalar={};self.output=tk.StringVar(self)
        ttk.Label(right,text='Material maps (linear data)',style='Section.TLabel').pack(anchor='w')
        for role,label in [('orm','ORM • R Ambient Occlusion / G Roughness / B Metallic'),('normal','Normal Map • DirectX (−Y)'),('height','Height Map • red, brighter = higher')]:
            r=ttk.Frame(right);r.pack(fill='x',pady=2);var=tk.StringVar(self,value='Not assigned');self.labels[role]=var
            text=ttk.Frame(r);text.pack(side='left',fill='x',expand=True);ttk.Label(text,text=label).pack(anchor='w');ttk.Label(text,textvariable=var,style='Hint.TLabel').pack(anchor='w')
            ttk.Button(r,text='Clear',command=lambda role=role:self.clear(role)).pack(side='right');ttk.Button(r,text='Inspect',command=lambda role=role:self.preview(role)).pack(side='right',padx=3);ttk.Button(r,text='Import…',command=lambda role=role:self.load(role)).pack(side='right')
        ttk.Button(right,text='Pack ORM from channels / values…',command=self.pack_dialog).pack(fill='x',pady=(5,8))
        row=ttk.Frame(right);row.pack(fill='x');self.map_image=ttk.Label(row,text='Inspect a map to view its pixels.');self.map_image.pack(side='right');params=ttk.Frame(row);params.pack(side='left',fill='both',expand=True)
        ttk.Label(params,text='Material shader settings',style='Section.TLabel').pack(anchor='w')
        for k,(lo,hi,default) in SCALARS.items():
            r=ttk.Frame(params);r.pack(fill='x',pady=3);ttk.Label(r,text=f'{ {"roughness_scale":"Roughness Scale","reflectance":"Reflectance","metal_gain":"Metallic Gain","parallax_depth":"Parallax Depth"}[k]} ({lo}–{hi})').pack(side='left');v=tk.DoubleVar(self,value=NEW_SCALARS[k]);self.scalar[k]=v;ttk.Entry(r,textvariable=v,width=8).pack(side='right',padx=4);ttk.Scale(r,from_=lo,to=hi,variable=v,length=100).pack(side='right',fill='x',expand=True);v.trace_add('write',self.schedule_preview)
        self.build_preview(visual,creator)
        self.refresh();self.refresh_library();self.new();self.schedule_preview();self.toggle_spin()
    def build_preview(self,parent,creator):
        ttk.Label(parent,text='Material Preview (approximate)',style='Section.TLabel').pack(anchor='w')
        controls=ttk.Frame(parent);controls.pack(side='bottom',fill='x');self.backend_status=tk.StringVar(self,value='Renderer: initializing');ttk.Label(controls,textvariable=self.backend_status,style='Hint.TLabel',wraplength=430).pack(anchor='w');self.backend_mode=tk.StringVar(self,value='Auto (OpenGL)');r=ttk.Frame(controls);r.pack(fill='x');ttk.Combobox(r,textvariable=self.backend_mode,values=('Auto (OpenGL)','CPU'),state='readonly',width=18).pack(side='left');ttk.Button(r,text='Retry GPU',command=self.retry_gpu).pack(side='left',padx=4);self.backend_mode.trace_add('write',self.schedule_preview)
        self.live=ttk.Label(parent,anchor='center',text='Rendering…',takefocus=True);self.live.pack(fill='both',expand=True);parent=controls
        self.live.bind('<Configure>',self.resize_preview)
        self.orbit_yaw=0.;self.orbit_pitch=0.;self.view_zoom=1.;self.pan_x=0.;self.pan_y=0.;self.drag_origin=None;self.spin_job=None;self.spin_last=None
        for button in (1,2):
            self.live.bind(f'<ButtonPress-{button}>',self.start_drag)
            self.live.bind(f'<B{button}-Motion>',self.drag_preview)
            self.live.bind(f'<ButtonRelease-{button}>',self.end_drag)
        self.live.bind('<MouseWheel>',self.zoom_preview);self.live.bind('<Button-4>',self.zoom_preview);self.live.bind('<Button-5>',self.zoom_preview)
        self.live.bind('<Home>',lambda e:self.reset_view());self.live.bind('<FocusOut>',self.end_drag)
        self.shape=tk.StringVar(self,value='Torus');self.light=tk.DoubleVar(self,value=35);self.rotation=tk.DoubleVar(self,value=0);self.tiling=tk.DoubleVar(self,value=1);self.lighting=tk.StringVar(self,value='Outdoor');self.exposure=tk.DoubleVar(self,value=1);self.glass_study=tk.BooleanVar(self,value=False);self.auto_orbit=tk.BooleanVar(self,value=True)
        r=ttk.Frame(parent);r.pack(fill='x');ttk.Label(r,text='Preview Mesh').pack(side='left');self.shape_picker=ttk.Combobox(r,textvariable=self.shape,values=tuple(SHAPE_LABELS),state='readonly',width=15);self.shape_picker.pack(side='left',padx=4);ttk.Button(r,text='Frame All / Reset',command=self.reset_view).pack(side='right')
        r=ttk.Frame(parent);r.pack(fill='x');ttk.Label(r,text='Studio Light').pack(side='left');ttk.Combobox(r,textvariable=self.lighting,values=LIGHTING,state='readonly',width=10).pack(side='left',padx=4);ttk.Checkbutton(r,text='Auto Orbit',variable=self.auto_orbit,command=self.toggle_spin).pack(side='right')
        ttk.Label(parent,text='LMB / MMB: Orbit • Shift + drag: Pan • Wheel: Zoom',style='Hint.TLabel',wraplength=430).pack(anchor='w')
        def slider(label,var,lo,hi):
            r=ttk.Frame(parent);r.pack(fill='x');ttk.Label(r,text=label,width=21).pack(side='left');ttk.Scale(r,from_=lo,to=hi,variable=var).pack(side='left',fill='x',expand=True);ttk.Entry(r,textvariable=var,width=8).pack(side='right');var.trace_add('write',self.schedule_preview)
        self.shape.trace_add('write',self.schedule_preview);slider('Studio Light Rotation',self.light,-85,85);slider('UV Scale',self.tiling,1,8);slider('Exposure (preview)',self.exposure,.35,2.5);slider('UV Rotation',self.rotation,0,360);self.lighting.trace_add('write',self.schedule_preview);self.glass_study.trace_add('write',self.schedule_preview)
        ttk.Checkbutton(parent,text='Glass study (sphere, preview only — not exported)',variable=self.glass_study).pack(anchor='w')
        parent=creator
        r=ttk.Frame(parent);r.pack(fill='x',pady=(0,4));ttk.Label(r,text='Material name').pack(side='left');ttk.Entry(r,textvariable=self.material_name).pack(side='left',fill='x',expand=True,padx=(5,0))
        r=ttk.Frame(parent);r.pack(fill='x',pady=(0,4));ttk.Button(r,text='Import source image…',command=self.import_color).pack(side='left',fill='x',expand=True);ttk.Button(r,text='Use preset color',command=self.clear_color).pack(side='left',padx=4)
        ttk.Label(parent,textvariable=self.color_label,style='Hint.TLabel').pack(anchor='w')
        ttk.Label(parent,text='Material recipe',style='Section.TLabel').pack(anchor='w',pady=(3,0));self.generate=tk.BooleanVar(self,value=False);ttk.Checkbutton(parent,text='Generate maps from preset / base color on save',variable=self.generate).pack(anchor='w');self.generate.trace_add('write',self.schedule_preview)
        self.preset=tk.StringVar(self,value='Stone');self.color=tk.StringVar(self,value=PRESETS['Stone'][0]);self.genvars=[tk.DoubleVar(self,value=v) for v in PRESETS['Stone'][1:]]
        r=ttk.Frame(parent);r.pack(fill='x',pady=3);p=ttk.Combobox(r,textvariable=self.preset,values=tuple(PRESETS),state='readonly',width=23);p.pack(side='left');p.bind('<<ComboboxSelected>>',self.set_preset);ttk.Button(r,text='Base Color…',command=self.pick_color).pack(side='left',padx=4);ttk.Label(r,textvariable=self.color).pack(side='left')
        for label,var,limit in zip(('Roughness','Metallic','Ambient Occlusion','Height Strength','Map Variation'),self.genvars,(1,1,1,2,1)):slider(label,var,0,limit)
        self.infer=tk.BooleanVar(self,value=True);ttk.Checkbutton(parent,text='Infer weathering from source color (if loaded)',variable=self.infer).pack(anchor='w');self.infer.trace_add('write',self.schedule_preview)
        ttk.Button(parent,text='Calibrate weathered ORM only…',command=self.calibrate_weathered).pack(fill='x',pady=3)
        self.color.trace_add('write',self.schedule_preview);self.resolution=tk.StringVar(self,value='512');self.output_kind=tk.StringVar(self,value='Full material');r=ttk.Frame(parent);r.pack(fill='x',pady=3);ttk.Label(r,text='Generate').pack(side='left');ttk.Combobox(r,textvariable=self.output_kind,values=('Full material','Height only'),state='readonly',width=14).pack(side='left',padx=4);ttk.Combobox(r,textvariable=self.resolution,values=('256','512','1024','2048'),state='readonly',width=6).pack(side='right');ttk.Label(r,text='Resolution').pack(side='right',padx=4);self.output_kind.trace_add('write',self.schedule_preview);ttk.Button(parent,text='Bake generated maps now',command=self.bake_now).pack(fill='x');ttk.Label(parent,text='Use Maps & settings for shader controls and project targets. Generation is an estimate; turn it off to preserve imported maps.',wraplength=410,style='Hint.TLabel').pack(fill='x',pady=4)
    def build_support(self,parent):
        from ftt.materials.pbr_capabilities import CAPABILITIES
        ttk.Label(parent,text='NVForever authored materials v1',style='Section.TLabel').pack(anchor='w')
        for title,state,detail in CAPABILITIES:
            ttk.Label(parent,text=f'{title} — {state}',style='Section.TLabel').pack(anchor='w',pady=(3,0))
            ttk.Label(parent,text=detail,wraplength=410,justify='left').pack(anchor='w',fill='x')
        ttk.Button(parent,text='Open engine material specification',command=lambda:__import__('webbrowser').open('https://github.com/LootJunkieAzza/NVForever/blob/main/docs/spec-notes/pbr-materials.md')).pack(anchor='w',pady=8)
    def start_drag(self,e):
        self.live.focus_set();self.drag_origin=(e.x,e.y);return 'break'
    def end_drag(self,e=None):
        self.drag_origin=None
    def drag_preview(self,e):
        if self.drag_origin is None:self.drag_origin=(e.x,e.y);return 'break'
        dx,dy=e.x-self.drag_origin[0],e.y-self.drag_origin[1];self.drag_origin=(e.x,e.y)
        if e.state&1:
            size=max(96,min(640,min(getattr(self,'preview_dims',(256,256)))-4))
            if self.backend_mode.get()=='CPU' or self.gpu_preview is None:size=min(384,size)
            size*=.39
            self.pan_x=max(-2.,min(2.,self.pan_x+dx/size));self.pan_y=max(-2.,min(2.,self.pan_y-dy/size))
        else:
            self.orbit_yaw=(self.orbit_yaw+dx*.55)%360;self.orbit_pitch=max(-89.,min(89.,self.orbit_pitch+dy*.55))
        self.schedule_preview();return 'break'
    def zoom_preview(self,e):
        direction=1 if getattr(e,'num',None)==4 or getattr(e,'delta',0)>0 else -1
        self.view_zoom=max(.35,min(3.,self.view_zoom*1.12**direction));self.schedule_preview();return 'break'
    def reset_view(self):
        self.orbit_yaw=self.orbit_pitch=self.pan_x=self.pan_y=0.;self.view_zoom=1.;self.schedule_preview()
    def toggle_spin(self):
        import time
        if self.spin_job is not None:self.after_cancel(self.spin_job);self.spin_job=None
        self.spin_last=time.monotonic()
        if self.auto_orbit.get():self.spin_job=self.after(16,self.spin_tick)
    def spin_tick(self):
        import time
        self.spin_job=None
        if not self.auto_orbit.get():return
        now=time.monotonic();dt=min(.25,now-self.spin_last);self.spin_last=now
        if self.winfo_viewable() and self.drag_origin is None:self.orbit_yaw=(self.orbit_yaw+dt*35)%360;self.schedule_preview()
        self.spin_job=self.after(16 if self.gpu_preview and self.backend_mode.get()!='CPU' else 80,self.spin_tick)
    def set_preset(self,*_):
        color,*vals=PRESETS[self.preset.get()];self.color.set(color)
        for var,value in zip(self.genvars,vals):var.set(value)
        self.generate.set(True);self.glass_study.set(False);self.schedule_preview()
        if hasattr(self,'status'):self.status.set(('Procedural preset selected.' if self.procedural_source else 'Preset selected for loaded base color.')+' Saving in generator mode replaces draft maps; imported maps are not modified on disk.')
    def pick_color(self):
        color=colorchooser.askcolor(self.color.get(),parent=self)[1]
        if color:self.color.set(color);self.procedural_source=True;self.generate.set(True)
    def generation_args(self):
        import math
        vals=[v.get() for v in self.genvars]
        if any(not math.isfinite(v) or not 0<=v<=hi for v,hi in zip(vals,(1,1,1,2,1))):raise ValueError('Creator values are out of range.')
        return (self.preset.get(),self.color.get(),*vals)
    def schedule_preview(self,*_):
        if not hasattr(self,'generate') or not hasattr(self,'live'):return
        # Coalesce motion events without restarting the timer on every event.
        if self.preview_job is None:self.preview_job=self.after(16,self.redraw_preview)
    def retry_gpu(self):
        self.gpu_error=None
        if self.gpu_preview:self.gpu_preview.close();self.gpu_preview=None
        self.schedule_preview()
    def resize_preview(self,event):
        # A label's requested size can change when its image changes; avoid feedback loops.
        dims=(event.width,event.height)
        if dims!=getattr(self,'preview_dims',None):self.preview_dims=dims;self.schedule_preview()
    def redraw_preview(self):
        if self.preview_job is not None:
            self.after_cancel(self.preview_job);self.preview_job=None
        try:
            import time, os
            from PIL import ImageTk
            start=time.perf_counter()
            if self.generate.get():
                source=self.generation_source()
                if self.gen_cache is None and source is not None:self.gen_cache=read_pixels(source,256)
                args=self.generation_args();signature=(args,id(self.gen_cache) if source is not None else None,self.infer.get())
                if self.generated_pixels is None or self.generated_signature!=signature:
                    self.generated_pixels=make_maps(256,*args,source=self.gen_cache if source is not None else None,infer=self.infer.get());self.generated_signature=signature
                pixels=self.generated_pixels
                if self.output_kind.get()=='Height only':pixels={k:v for k,v in pixels.items() if k in ('albedo','height')}
            else:
                if self.preview_cache is None:self.preview_cache=prepare(self.albedo or self.game_color,self.maps)
                pixels=self.preview_cache
            args=dict(shape=SHAPE_LABELS.get(self.shape.get(),self.shape.get()),yaw=self.orbit_yaw,pitch=self.orbit_pitch,zoom=self.view_zoom,pan_x=self.pan_x,pan_y=self.pan_y,angle=self.light.get(),rotation=self.rotation.get(),tiling=max(1,min(8,self.tiling.get())),lighting=self.lighting.get(),exposure=max(.35,min(2.5,self.exposure.get())),glass_study=self.glass_study.get());scalars={k:v.get() for k,v in self.scalar.items()}
            dims=getattr(self,'preview_dims',(256,256));size=max(96,min(640,min(dims)-4))
            renderer=getattr(self.app,'renderer',None);use_gl=(self.backend_mode.get()!='CPU' and self.app.use_gl.get() and os.environ.get('NVF_SOFTWARE')!='1')
            if self.gpu_preview and self.gpu_preview.r is not renderer:self.gpu_preview.close();self.gpu_preview=None;self.gpu_error=None
            im=None;backend='CPU preview'
            if use_gl and renderer is not None and not self.gpu_error:
                try:
                    if self.gpu_preview is None:
                        from ftt.materials.pbr_gpu import PBRPreview
                        self.gpu_preview=PBRPreview(renderer)
                    im=self.gpu_preview.render(pixels,scalars,size=size,**args)
                    backend=('Software OpenGL' if renderer.software else 'GPU OpenGL')+' · '+renderer.driver
                except Exception as e:
                    from diagnostics import log
                    log.exception('PBR GPU preview failed; using CPU fallback');self.gpu_error=str(e)
                    if self.gpu_preview:self.gpu_preview.close();self.gpu_preview=None
            if im is None:
                size=min(384,size);im=render(pixels,scalars,size=size,**args)
                if use_gl:backend+=' (fallback: '+(self.gpu_error or 'OpenGL not ready')[:100]+')'
            self.live_photo=ImageTk.PhotoImage(im,master=self);self.live.configure(image=self.live_photo,text='');self.backend_status.set(f'{backend} · {size}² · {(time.perf_counter()-start)*1000:.1f} ms/frame')
        except Exception as e:self.live.configure(image='',text='Preview unavailable: '+str(e));self.backend_status.set('Preview unavailable')
    def import_color(self):
        p=filedialog.askopenfilename(parent=self,filetypes=[('Textures','*.dds *.png *.jpg *.jpeg')])
        if not p:return
        try:self.albedo=run_job(self,self.app,'Importing base color…',lambda control:import_texture(p));self.game_color=None;self.procedural_source=False;self.update_labels()
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Base color',str(e),parent=self)
    def load_game_color(self):
        try:
            path=self.diffuse.get().strip();stem(path);self.app.ensure_mesh_library();lib=self.app.mesh_library
            if lib is None:raise ValueError('Load game data first.')
            def read(control):
                raw=lib.read_asset(path)
                if not raw:raise ValueError('Texture not found.')
                return raw
            self.game_color=run_job(self,self.app,'Loading game texture…',read);self.albedo=None;self.procedural_source=False;self.include_color.set(False);self.update_labels();self.status.set('Game diffuse is preview / generation input only, not included in packs or project output.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Base color',str(e),parent=self)
    def clear_color(self):self.albedo=None;self.game_color=None;self.procedural_source=True;self.include_color.set(False);self.update_labels()
    def generation_source(self):return None if self.procedural_source else self.albedo or self.game_color
    def calibrate_weathered(self):
        try:
            from ftt.materials.pbr_creator import weathered_orm
            from PIL import Image
            from ftt.materials.pbr_materials import encode
            raw=self.albedo or self.game_color
            if not raw:
                self.load_game_color();raw=self.albedo or self.game_color
            if not raw:raise ValueError('Load or import a base color first.')
            if not messagebox.askyesno('Weathered surface calibration','Replace the draft roughness and metallic maps with a conservative weathered-surface estimate, and use low-reflection shader settings? Existing base color, normals and height maps are preserved. Apply to project to commit.',parent=self):return
            size=int(self.resolution.get());prior=self.maps.get('orm')
            def work(control):
                result=weathered_orm(raw,size)
                if prior:
                    with Image.open(io.BytesIO(prior)) as old,Image.open(io.BytesIO(result)) as new:
                        ao=old.convert('RGB').getchannel('R').resize((size,size),Image.Resampling.BOX)
                        _,rough,metal=new.convert('RGB').split();result=encode(Image.merge('RGB',(ao,rough,metal)),'orm')
                return result
            self.maps['orm']=run_job(self,self.app,'Estimating weathered material…',work)
            self.generate.set(False)
            for k,v in {**NEW_SCALARS,'parallax_depth':0.}.items():self.scalar[k].set(v)
            self.update_labels();self.material_tabs.select(self.maps_tab)
            self.status.set('Weathered ORM draft ready. Inspect the preview, then Apply to project. Color-based estimates are not material identification.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Weathered material',str(e),parent=self)
    def bake_now(self):
        try:
            args=self.generation_args();size=int(self.resolution.get());source=self.generation_source();infer=self.infer.get()
            color,maps=run_job(self,self.app,'Baking material maps…',lambda control:bake(size,args,source,infer))
            if self.procedural_source or self.game_color is None:self.albedo=color;self.game_color=None
            self.maps=({'height':maps['height']} if self.output_kind.get()=='Height only' else maps);self.generate.set(False);self.update_labels();self.status.set('Generated maps baked at selected resolution. Save to library or apply to project.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material creator',str(e),parent=self)
    def set_entry(self,e):
        self.output_kind.set('Height only' if set(e['maps'])=={'height'} else 'Full material');self.diffuse.set(e['diffuse']);self.maps={k:base64.b64decode(v) for k,v in e['maps'].items()};self.albedo=base64.b64decode(e['albedo']) if 'albedo' in e else None;self.game_color=None;self.procedural_source=self.albedo is None;self.include_color.set(self.albedo is not None and self.key is not None);self.generate.set(False);self.glass_study.set(False)
        for k,(_,_,v) in SCALARS.items():self.scalar[k].set(e['scalars'].get(k,v if e['maps'] else NEW_SCALARS[k]))
        self.update_labels()
    def draft_entry(self,path):
        if self.generate.get():
            args=self.generation_args();size=int(self.resolution.get());source=self.generation_source();infer=self.infer.get()
            color,maps=run_job(self,self.app,'Baking material maps…',lambda control:bake(size,args,source,infer))
            if self.procedural_source or self.game_color is None:self.albedo=color;self.game_color=None
            self.maps=({'height':maps['height']} if self.output_kind.get()=='Height only' else maps);self.generate.set(False);self.update_labels()
        e={'diffuse':path,'maps':{k:base64.b64encode(v).decode('ascii') for k,v in self.maps.items()},'scalars':{k:float(v.get()) for k,v in self.scalar.items()} if self.maps else {}}
        if self.albedo:e['albedo']=base64.b64encode(self.albedo).decode('ascii')
        return e
    def refresh_library(self):
        if self.thumb_job is not None:self.after_cancel(self.thumb_job);self.thumb_job=None
        self.thumbs.clear()
        self.library_tree.delete(*self.library_tree.get_children());items,errors=self.library.list()
        for key,name in sorted(items.items(),key=lambda kv:kv[1].lower()):self.library_tree.insert('','end',iid=key,text=name)
        self.thumb_queue=iter(self.library_tree.get_children());self.thumb_job=self.after(30,self.load_thumbnails)
        if errors:self.status.set('Some library files could not be listed: '+errors[0])
    def load_thumbnails(self):
        self.thumb_job=None
        from PIL import Image,ImageTk
        for _ in range(4):
            key=next(self.thumb_queue,None)
            if key is None:return
            try:
                im=self.library.thumbnail(key);self.thumbs[key]=ImageTk.PhotoImage(im,master=self);self.library_tree.item(key,image=self.thumbs[key])
            except Exception:pass
        self.thumb_job=self.after(30,self.load_thumbnails)
    def select_library(self,*_):
        sel=self.library_tree.selection()
        if len(sel)!=1 or sel[0]==self.library_key:return
        try:
            name,e=run_job(self,self.app,'Loading library material…',lambda control:self.library.get(sel[0]));self.key=None;self.tree.selection_remove(*self.tree.selection());self.library_key=sel[0];self.material_name.set(name);self.set_entry(e);self.sync_recipe(name);self.material_tabs.select(self.maps_tab);self.diffuse.set('');self.status.set('Library copy loaded. Set a project target only when applying to a project; library saves do not require one.')
        except PublishCancelled:return
        except Exception as e:self.status.set('Library load failed: '+str(e))
    def sync_recipe(self,name):
        # Loaded maps are baked; the controls represent a new recipe, not recovered source parameters.
        preset=name if name in PRESETS else 'Stone';self.preset.set(preset);color,*vals=PRESETS[preset];self.color.set(color)
        for var,value in zip(self.genvars,vals):var.set(value)
    def save_library(self):
        try:
            import re
            name=self.material_name.get().strip();target=self.diffuse.get().strip() or (self.library.get(self.library_key)[1]['diffuse'] if self.library_key else '') or 'textures/ftt_materials/'+(re.sub('[^a-z0-9_]+','_',name.lower()).strip('_') or 'material')+'.dds'
            entry=self.draft_entry(target);key=self.library_key
            if key and not messagebox.askyesno('Update library material?','Replace the saved library material? Choose No to save a new copy.',parent=self):key=None
            self.library_key=run_job(self,self.app,'Saving material to library…',lambda control:(control.stage('Writing library material',commit=True),self.library.save(name,entry,key))[1]);self.refresh_library();self.library_tree.selection_set(self.library_key);self.status.set('Saved to personal library. Project unchanged.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material library',str(e),parent=self)
    def import_examples(self):
        path=Path(__file__).with_name('FTT_PBR_Example_Materials_v2.zip')
        if path.is_file():self.import_library(path)
        else:self.status.set('Example pack missing. Use Import material pack to select it manually.')
    def import_library(self,path=None):
        if path is None:path=filedialog.askopenfilename(parent=self,filetypes=[('FTT material pack','*.zip *.fttmat')])
        if not path:return
        try:
            keys=run_job(self,self.app,'Validating and importing material pack…',lambda control:(control.stage('Validating and importing pack',commit=True),self.library.import_pack(path))[1]);self.refresh_library();self.status.set(f'Imported {len(keys)} materials; skipped {keys.skipped} exact duplicates. Project unchanged.'+(f' {len(keys.errors)} unreadable library entries.' if keys.errors else ''))
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material pack',str(e),parent=self)
    def cleanup_duplicates(self):
        try:
            count,backup,errors=run_job(self,self.app,'Finding exact duplicate materials…',lambda control:(control.stage('Checking and archiving duplicates',commit=True),self.library.consolidate())[1]);self.library_key=None;self.refresh_library()
            self.status.set(f'Archived {count} exact duplicates. Project copies unchanged.'+(f' Backup: {backup}' if backup else '')+(f' {len(errors)} unreadable entries retained.' if errors else ''))
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material library',str(e),parent=self)
    def share_library(self):
        keys=self.library_tree.selection()
        if not keys:self.status.set('Select one or more library materials to share.');return
        if len(keys)>MAX_ITEMS:self.status.set('Select at most 32 materials per pack.');return
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.zip',filetypes=[('FTT material pack','*.zip')],initialfile='FTT-Materials.zip')
        if not path:return
        try:run_job(self,self.app,'Creating material pack and PNG previews…',lambda control:(control.stage('Writing material pack',commit=True),write_pack(path,(self.library.get(k) for k in keys)))[1]);self.status.set(f'Pack saved: {len(keys)} materials with static PNG previews.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material pack',str(e),parent=self)
    def remove_library(self):
        keys=self.library_tree.selection()
        if keys and messagebox.askyesno('Remove library materials?',f'Remove {len(keys)} saved library materials? Project copies remain intact.',parent=self):
            try:
                for key in keys:self.library.remove(key)
                self.library_key=None;self.refresh_library();self.status.set('Removed from library. Project copies unchanged.')
            except Exception as e:messagebox.showerror('Material library',str(e),parent=self)
    def destroy(self):
        if self.spin_job is not None:self.after_cancel(self.spin_job);self.spin_job=None
        if self.gpu_preview:self.gpu_preview.close();self.gpu_preview=None
        if self.thumb_job is not None:self.after_cancel(self.thumb_job);self.thumb_job=None
        if self.preview_job is not None:self.after_cancel(self.preview_job);self.preview_job=None
        super().destroy()
    def check(self):
        if self.source is not self.app.world.pbr_materials:raise ValueError('Project materials changed or another project is open. Reopen Material Studio to avoid overwriting newer edits.')
        if getattr(self.app,'_publish_busy',False):raise ValueError('Wait until publishing has finished.')
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for key,entry in sorted(self.source.items()):self.tree.insert('','end',iid=key,text=entry['diffuse'])
        self.update_labels()
    def update_labels(self):
        for role,var in self.labels.items():
            raw=self.maps.get(role)
            if raw:
                w,h,fmt=inspect_dds(raw,role);var.set(f'{w} × {h} • {fmt} • {len(raw)/1048576:.2f} MiB')
            else:var.set('Not assigned')
        self.color_label.set('Embedded base color • %.2f MiB'%(len(self.albedo)/1048576) if self.albedo else 'Game texture • preview only' if self.game_color else 'No embedded base color')
        self.map_image.configure(image='',text='Inspect a map');self.photo=None;self.preview_cache=None;self.gen_cache=None;self.generated_signature=None;self.generated_pixels=None;self.schedule_preview()
    def new(self):
        self.tree.selection_remove(*self.tree.selection());self.library_tree.selection_remove(*self.library_tree.selection());self.key=None;self.library_key=None;self.material_name.set('Untitled material');self.diffuse.set('');self.maps={};self.albedo=None;self.game_color=None;self.procedural_source=True;self.include_color.set(False);self.generate.set(True);self.preset.set('Stone');self.set_preset()
        for k,v in NEW_SCALARS.items():self.scalar[k].set(v)
        self.infer.set(True);self.output_kind.set('Full material');self.library_lists.select(self.library_list)
        self.update_labels();self.material_tabs.select(self.creator_tab);self.status.set('New material draft. Save to library to reuse it, or set a target in Maps & settings to apply it to this project.')
    def select(self,*_):
        sel=self.tree.selection()
        if not sel or sel[0]==self.key:return
        e=self.source.get(sel[0]);
        if not e:return
        self.library_lists.select(self.project_list);self.material_tabs.select(self.maps_tab);self.key=sel[0];self.library_key=None;self.library_tree.selection_remove(*self.library_tree.selection());self.material_name.set(e['diffuse'].replace('\\','/').rsplit('/',1)[-1].rsplit('.',1)[0]);self.set_entry(e)
        for k,(_,_,v) in SCALARS.items():self.scalar[k].set(str(e['scalars'].get(k,v if e['maps'] else NEW_SCALARS[k])))
        self.update_labels();self.status.set('Editing saved material. Save to commit changes.')
    def clear(self,role):self.maps.pop(role,None);self.generate.set(False);self.update_labels()
    def load(self,role):
        path=filedialog.askopenfilename(parent=self,title=f'Import {role} map',filetypes=[('DDS or PNG','*.dds *.png')])
        if not path:return
        try:
            self.maps[role]=run_job(self,self.app,'Importing material map…',lambda control:import_map(path,role));self.generate.set(False);self.update_labels()
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('PBR import',str(e),parent=self)
    def preview(self,role):
        if role not in self.maps:return
        try:
            from PIL import Image,ImageTk
            with Image.open(io.BytesIO(self.maps[role])) as im:
                im.thumbnail((180,180));self.photo=ImageTk.PhotoImage(im.convert('RGB'),master=self)
            self.map_image.configure(image=self.photo,text='')
        except Exception as e:self.status.set(f'Map preview unavailable: {e}. Authored DDS remains preserved.')
    def pack_dialog(self):
        d=tk.Toplevel(self);d.title('Pack occlusion / roughness / metallic');d.transient(self);d.configure(bg='#171b22');d.grab_set();f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Import a red-channel image or use a constant for each channel. Images are resampled to a square map; use an authored ORM to preserve non-square dimensions.',wraplength=540).pack(fill='x',pady=4)
        paths=[];vals=[]
        for label,value in [('Occlusion (R)',1),('Roughness (G)',.65),('Metallic (B)',0)]:
            row=ttk.Frame(f);row.pack(fill='x',pady=4);p=tk.StringVar(d);v=tk.StringVar(d,value=str(value));paths.append(p);vals.append(v);ttk.Label(row,text=label,width=17).pack(side='left');ttk.Entry(row,textvariable=v,width=7).pack(side='left');ttk.Entry(row,textvariable=p,width=27).pack(side='left',fill='x',expand=True,padx=4)
            def browse(p=p):
                q=filedialog.askopenfilename(parent=d,filetypes=[('Maps','*.png *.dds')]);
                if q:p.set(q)
            ttk.Button(row,text='Browse…',command=browse).pack(side='right')
        size=tk.StringVar(d,value='1024');row=ttk.Frame(f);row.pack(fill='x',pady=6);ttk.Label(row,text='Final resolution').pack(side='left');ttk.Combobox(row,textvariable=size,values=('256','512','1024','2048'),state='readonly',width=8).pack(side='left',padx=5)
        def apply():
            try:
                args=(int(size.get()),[p.get() for p in paths],[float(v.get()) for v in vals]);raw=run_job(d,self.app,'Packing ORM channels…',lambda control:pack_orm(*args));self.maps['orm']=raw;self.generate.set(False);self.update_labels();d.destroy()
            except PublishCancelled:return
            except Exception as e:messagebox.showerror('Pack ORM',str(e),parent=d)
        ttk.Button(f,text='Pack ORM',command=apply,style='Accent.TButton').pack(side='right');ttk.Button(f,text='Cancel',command=d.destroy).pack(side='right',padx=4)
    def commit(self,new,label):
        self.check()
        from asset_variants import items
        for item in items(self.app.world).values():
            for path in item['variant_colors']:
                key=stem(path)
                if key not in new or new[key].get('diffuse')!=path or not new[key].get('albedo'):raise ValueError('A project asset variant requires its Base Color. Keep it embedded or remove the variant.')
        from ftt.materials.global_textures import check_pbr_conflict
        check_pbr_conflict(self.app.world.global_textures,new)
        self.app.snapshot_fields(label,shared=('pbr_materials',));self.app.world.pbr_materials=new;self.source=new;self.app.finish_edit();self.app.ensure_mesh_library();self.app.request_redraw();self.app.workflows.refresh();self.refresh()
    def save(self):
        try:
            self.check();path=self.diffuse.get().strip();key=stem(path);draft=self.draft_entry(path)
            if self.include_color.get() and 'albedo' not in draft:raise ValueError('Import or generate a base color before enabling replacement.')
            entry=project_copy(draft,path,self.include_color.get());self.check()
            if path.startswith('textures/ftt_variants/') and key in self.source and 'albedo' not in entry:entry['albedo']=self.source[key]['albedo']
            if key in self.source and key!=self.key:raise ValueError('A material already exists for that diffuse stem. Select it to edit.')
            new=dict(self.source)
            if self.key==key and 'asset_source' in new.get(key,{}):entry['asset_source']=new[key]['asset_source']
            if self.key in new and new[self.key].get('paint_layers'):
                prior=new[self.key]
                if self.key==key and all(entry.get(k)==prior.get(k) for k in ('albedo','maps','diffuse','scalars')):
                    entry['paint_layers']=prior['paint_layers']
                elif not messagebox.askyesno('Flatten material layers','Replacing these maps discards the editable paint stack. Continue?',parent=self):return
            if self.key:new.pop(self.key,None)
            new[key]=entry;self.key=key;self.commit(new,'Save PBR material');self.tree.selection_set(key);self.library_lists.select(self.project_list);self.status.set('Saved to project. Embedded maps are included in full ZIP exports and native publishing and project storage statistics.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('PBR material',str(e),parent=self)
    def remove(self):
        if not self.key:return
        try:
            new=dict(self.source);entry=new.pop(self.key,None)
            if entry and entry['diffuse'].startswith('textures/ftt_variants/'):
                new[self.key]={'diffuse':entry['diffuse'],'albedo':entry['albedo'],'maps':{},'scalars':{}}
            self.commit(new,'Remove PBR material maps');self.new()
        except Exception as e:messagebox.showerror('PBR material',str(e),parent=self)

def open_studio(app):
    w=getattr(app,'pbr_window',None)
    if w is not None and w.winfo_exists():
        if w.source is app.world.pbr_materials:w.lift();return w
        w.destroy()
    app.pbr_window=MaterialStudio(app);return app.pbr_window


def open_project_material(app,path):
    w=getattr(app,'pbr_window',None)
    if w is not None and w.winfo_exists() and w.source is app.world.pbr_materials:
        if not messagebox.askyesno('Switch material draft?', 'Open this project surface in the full studio? Unsaved studio changes will be discarded.',parent=w):
            w.lift();return None
    w=open_studio(app);key=stem(path)
    if key in w.source:
        w.key=None;w.tree.selection_set(key);w.select()
    else:
        w.new();w.diffuse.set(path);w.material_name.set(Path(path).stem);w.load_game_color()
    w.material_tabs.select(w.maps_tab);return w
