"""First-stage independent asset variant designer."""
from window_policy import EditorWindow
import tkinter as tk
from processing import processing
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from ftt.characters.character_workshop_ui import CharacterModelView,pan_character_camera
from types import SimpleNamespace
import asset_materials as am
from ftt.materials.pbr_materials import stem
from pbr_library import Library
from pathlib import Path
from copy import copy
from picker_visual import image_bytes
from asset_workshop import Variant
from ftt.materials.texture_import import import_texture,dimensions
from ftt.materials.texture_export_ui import ExportMenu
from meshes import MeshLibrary,normalize
from ftt.records.record_creation import suggest_id

class AssetModelView(CharacterModelView):
    presentation_label='Asset Material Preview'
    native_compatible=False
    def __init__(self,canvas,renderer=None):
        super().__init__(canvas,renderer);self.pan_origin=None
        canvas.bind('<Button-2>',self.start_pan);canvas.bind('<B2-Motion>',self.pan);canvas.bind('<ButtonRelease-2>',lambda e:setattr(self,'pan_origin',None));canvas.bind('<Home>',lambda e:self.frame_all())
    def start(self,e):super().start(e);self.canvas.focus_set()
    def drag(self,e):
        if self.origin:
            x,y=self.origin;self.origin=(e.x,e.y);cam=self.camera;cam.yaw=(cam.yaw+(e.x-x)*.45)%360;cam.pitch=max(-85,min(85,cam.pitch+(e.y-y)*.35));self.draw()
    def start_pan(self,e):self.pan_origin=(e.x,e.y);self.canvas.focus_set()
    def pan(self,e):
        if self.pan_origin:
            x,y=self.pan_origin;self.pan_origin=(e.x,e.y);pan_character_camera(self.camera,e.x-x,e.y-y);self.draw()
    def frame_all(self):
        if self.mesh:
            from viewport import Camera
            b=self.mesh.bounds;self.camera=Camera(exaggeration=1);self.camera.x,self.camera.y,self.camera.z=((a+c)/2 for a,c in b);self.camera.extent=max(1,*(c-a for a,c in b));self.camera.zoom=1.4;self.draw()
    def draw_model_overlays(self):
        from collision import edges
        box=getattr(self,'collision_box',None)
        for a,b in (edges(box) if box is not None else getattr(self,'collision_edges',())):
            x,y,_=self.camera.project(*a);u,v,_=self.camera.project(*b)
            self.canvas.create_line(x,y,u,v,fill='#f0b96a',width=2)
        if self.mesh is not None and getattr(self.mesh,'asset_pbr',None):
            error=getattr(self.mesh,'asset_pbr_error',None)
            state='PBR shader unavailable: '+error if error else 'PBR preview (approximate outdoor lighting)' if self.renderer else 'Diffuse fallback (OpenGL unavailable)'
            self.canvas.create_text(8,30,anchor='nw',text=state,fill='#80c6df')

class AssetWorkshop(EditorWindow):
    def __init__(self,studio,row,project_variant=None,parent=None):
        # Validate before creating a window, so a failed source leaves no blank dialog.
        world=studio.app.world
        library=MeshLibrary.for_project(studio.root,world)
        if project_variant is None:variant=Variant(studio.index,row,library,allow_shared=True)
        self.project_variant=project_variant
        if project_variant is not None:
            from asset_workshop import ModelCopy
            from core import string
            from world_records import decode
            from meshes import model_path
            item=world.custom_records[str(project_variant)];_,_,data=decode(str(project_variant),item)
            variant=Variant.__new__(Variant);variant.index=studio.index;variant.row=row;variant.library=library;variant.replacements={};variant.token=item['variant_token'];variant.model=ModelCopy(library.read_asset(model_path(string(data['MODL']))))
        self.can_copy=project_variant is None and getattr(variant,'copy_allowed',True)
        super().__init__(parent if parent is not None else studio);self.studio=studio;self.variant=variant;self.title('Asset Studio');self.geometry('1380x850');self.minsize(1000,680);self.project_source=studio.app.world.pbr_materials;self.variant_source=studio.app.world.variant_assets;self.paint_window=None;self.mesh=None;self.mode=tk.StringVar(self,value='Project textures');self.paint_role=tk.StringVar(self,value='Base Color');self.configure(bg='#171b22');self.photo=None
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Asset Studio',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text=f'{row.edid}  •  {row.source}\n'+('Edit shared textures or create a project-owned asset variant.' if self.can_copy else 'Edit project textures on this model.')+' Original files remain untouched.',wraplength=760).pack(anchor='w',pady=(3,8))
        modebar=ttk.Frame(f);modebar.pack(fill='x',pady=(0,5));ttk.Label(modebar,text='Editing scope').pack(side='left');box=ttk.Combobox(modebar,textvariable=self.mode,values=('Project textures','Independent copy'),state='readonly',width=22);box.pack(side='left',padx=5);box.bind('<<ComboboxSelected>>',lambda e:self.refresh());ttk.Label(modebar,text='Project textures affect matching paths; copies can be saved into the project or exported separately.' if self.can_copy else 'Project textures affect all matching paths. Independent record copies are unavailable here.',style='Hint.TLabel').pack(side='left',padx=5);
        form=ttk.Frame(f);form.pack(fill='x');form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        self.edid=tk.StringVar(self,value=(suggest_id(studio.index,studio.patch,row)+'_Variant' if self.can_copy else row.edid) if project_variant is None else string(data['EDID']));self.edid.set(self.edid.get()[:64]);self.name=tk.StringVar(self,value='NVFMT_Variant_'+variant.token[:8]);
        if project_variant is not None:self.edid.set(string(data['EDID']))
        if not self.can_copy:box.configure(state='disabled')
        ttk.Label(form,text='Editor ID' if not self.can_copy else 'New Editor ID').grid(row=0,column=0,sticky='w');ttk.Entry(form,textvariable=self.edid,state='normal' if self.can_copy else 'readonly').grid(row=0,column=1,sticky='ew',padx=(5,15));
        if not self.can_copy:self.edid.set(row.edid if project_variant is None else string(data['EDID']))
        if self.can_copy:
            ttk.Label(form,text='Standalone plugin name').grid(row=0,column=2,sticky='w');ttk.Entry(form,textvariable=self.name).grid(row=0,column=3,sticky='ew',padx=5)
        pan=ttk.Panedwindow(f,orient='horizontal');left=ttk.Frame(pan,padding=5);right=ttk.Frame(pan,padding=5);pan.add(left,weight=3);pan.add(right,weight=2)
        ttk.Label(left,text='Model preview',style='Section.TLabel').pack(anchor='w');ttk.Label(left,text='Drag to orbit · middle drag to pan · wheel to zoom · Home to frame.',style='Hint.TLabel').pack(anchor='w');canvas=tk.Canvas(left,bg='#10151b',highlightthickness=0,width=470,height=330);canvas.pack(fill='both',expand=True,pady=5);self.preview=AssetModelView(canvas,getattr(studio.app.view,'renderer',None));ttk.Button(left,text='Frame All',command=self.preview.frame_all).pack(anchor='e')
        collision_bar=ttk.Frame(left);collision_bar.pack(fill='x',pady=4)
        self.collision_status=tk.StringVar(self);ttk.Label(collision_bar,textvariable=self.collision_status).pack(side='left',fill='x',expand=True)
        self.collision_show=tk.BooleanVar(self,value=False);ttk.Checkbutton(collision_bar,text='Show Collider',variable=self.collision_show,command=self.update_collision).pack(side='right')
        if project_variant is not None and row.typ=='STAT':ttk.Button(left,text='Collision Studio…',command=self.collision_studio).pack(fill='x')
        ttk.Label(right,text='Texture slots',style='Section.TLabel').pack(anchor='w');self.tree=ttk.Treeview(right,columns=('slot','path'),show='headings',selectmode='browse',height=7);self.tree.heading('slot',text='Shader / slot');self.tree.heading('path',text='Original or replacement path');self.tree.column('slot',width=92,stretch=False);self.tree.column('path',width=280);self.tree.pack(fill='both',expand=True,pady=(4,0));self.tree.bind('<<TreeviewSelect>>',self.show_texture);self.tree.bind('<Double-Button-1>',lambda e:self.paint(False));self.slots=list(variant.model.slots());self.detail=tk.StringVar(self);ttk.Label(right,textvariable=self.detail,wraplength=340).pack(fill='x',pady=4)
        self.image=tk.Label(right,bg='#10151b',fg='#dce4ed',text='Select a slot',width=24,height=7);self.image.pack(fill='x',pady=4)
        controls=ttk.Frame(right);controls.pack(fill='x');ttk.Button(controls,text='Import texture…',command=self.import_texture).pack(side='left',fill='x',expand=True);
        if self.can_copy:ttk.Button(controls,text='Reset copy slot',command=self.reset).pack(side='right',padx=(4,0))
        paintbar=ttk.Frame(right);paintbar.pack(fill='x',pady=(5,0));ttk.Label(paintbar,text='Paint target').pack(side='left');ttk.Combobox(paintbar,textvariable=self.paint_role,values=am.PAINT_TARGETS,state='readonly',width=18).pack(side='left',padx=4)
        buttons=ttk.Frame(right);buttons.pack(fill='x',pady=4);ttk.Button(buttons,text='Texture Paint (3D)…',style='Accent.TButton',command=lambda:self.paint(True)).pack(side='left',fill='x',expand=True);ttk.Button(buttons,text='Texture Paint (2D)…',command=lambda:self.paint(False)).pack(side='left',fill='x',expand=True,padx=4)
        ttk.Button(right,text='Material Painting / Reflections…',command=self.open_material_brush).pack(fill='x',pady=2)
        matbar=ttk.Frame(right);matbar.pack(fill='x',pady=4);ttk.Button(matbar,text='Assign library material…',command=self.assign_material).pack(side='left',fill='x',expand=True);ttk.Button(matbar,text='Adjust material…',command=self.edit_material).pack(side='left',fill='x',expand=True,padx=4)
        ttk.Button(right,text='Remove project texture / material…',command=self.remove_project_material).pack(fill='x',pady=2)
        export_row=ttk.Frame(right);export_row.pack(fill='x',pady=(4,0));self.remaster_btn=ttk.Button(export_row,text='Remaster texture…',command=self.remaster_texture);self.remaster_btn.pack(fill='x',pady=(0,4));
        footer=ttk.Frame(f);footer.pack(fill='x',side='bottom');self.status=tk.StringVar(self,value='Project mode: edits embed DDS maps immediately; publish the complete project normally.');ttk.Label(footer,textvariable=self.status,wraplength=650).pack(side='left',fill='x',expand=True);ttk.Button(footer,text='Close',command=self.destroy).pack(side='right',padx=(4,0));
        if self.can_copy:
            from world_records import PLACEABLE
            if row.typ in PLACEABLE:ttk.Button(footer,text='Create project variant…',style='Accent.TButton',command=self.create_project_variant).pack(side='right',padx=4)
            ttk.Button(footer,text='Export copy ZIP…',command=self.export).pack(side='right')
        elif project_variant is not None:self.status.set('Project variant • isolated resources • paint and assign materials here, then publish the full project.')
        else:self.status.set('Shared texture editing • changes affect all matching paths. Independent copies are unavailable for this record.')
        self.save_btn=ExportMenu(export_row,self,self.export_selection,self.read_export_resource,self.variant.library.root,self.status);self.save_btn.pack(fill='x');pan.pack(fill='both',expand=True,pady=8);self.refresh()
    def create_project_variant(self):
        try:
            self.variant.require_copy();self.check_project();app=self.studio.app
            if self.paint_window is not None and self.paint_window.winfo_exists():raise ValueError('Finish and close Texture Paint before creating a variant.')
            if not app.require_master():return
            from asset_variants import create
            from background_publish import run_job
            from edit_history import clone_world
            from core import World
            app.finish_edit();app.settings();expected=app.world;revision=app.workspace_revision
            detached=World(**clone_world(expected.__dict__));edid=self.edid.get().strip();v=copy(self.variant);v.replacements=dict(v.replacements)
            new,base=run_job(self,app,'Creating project asset variant…',lambda c:(c.stage('Copying NIF, texture maps and base record…'),create(detached,app.game_master,v,edid))[1])
            if app.world is not expected or app.workspace_revision!=revision:raise ValueError('Project changed during creation. Retry.')
            app.commit_scoped_world('Create project asset variant',new);app.sync();app.kind.set('Custom objects');app.query.set('');app.refresh_assets();app.queue_project_autosave()
            from app import PAGE_SIZE
            i=next((i for i,e in enumerate(app.asset_matches) if e.id==base),None)
            if i is not None:
                app.asset_page=i//PAGE_SIZE;app.render_asset_page();app.assets.selection_set(i%PAGE_SIZE);app.assets.see(i%PAGE_SIZE);app.asset_selected()
            app.status.set('Variant saved. Available in Custom objects in every project location.')
            win=AssetWorkshop(self.studio,self.variant.row,base,parent=self.master);self.destroy();return win
        except Exception as e:messagebox.showerror('Create project variant',str(e),parent=self)
    def selected(self):
        sel=self.tree.selection();return self.slots[int(sel[0])][0] if sel else None
    def refresh(self):
        sel=self.tree.selection();self.tree.delete(*self.tree.get_children())
        for n,(slot,path) in enumerate(self.slots):
            label=f'{slot[0]} / {slot[1]}'+(' Base Color' if slot[1]==0 else ' Map')
            state='Replaced ✓' if slot in self.variant.replacements else path or '(empty)'
            if self.mode.get()=='Project textures' and slot not in self.variant.replacements:
                try:state=('Project • '+path) if slot[1]==0 and stem(am.target(path)) in self.project_source else path or '(empty)'
                except ValueError:state=path or '(empty)'
            self.tree.insert('','end',iid=str(n),values=(label,state))
        if self.slots:self.tree.selection_set(sel[0] if sel else '0')
        if self.mode.get()=='Project textures' and not self.variant.replacements:
            mesh=self.variant.preview();from ftt.materials.reflection_tools import preview_entries
            self.mesh=am.overlay(mesh,preview_entries(mesh,self.variant.library,self.project_source),self.variant.library)
        elif self.mode.get()=='Project textures':
            v=copy(self.variant);v.replacements={};mesh=v.preview();from ftt.materials.reflection_tools import preview_entries
            self.mesh=am.overlay(mesh,preview_entries(mesh,self.variant.library,self.project_source),self.variant.library)
        else:self.mesh=self.variant.preview()
        cam=self.preview.camera if self.preview.mesh is not None else None;self.preview.set(self.mesh)
        if cam is not None:self.preview.camera=cam;self.preview.draw()
        self.show_texture();self.update_collision()
    def update_collision(self):
        from collision import inspect_box,inspect_hulls,hull_edges
        model=self.variant.model;box=inspect_box(model);has=any(k.startswith('bhk') for k in model.kinds);hulls=inspect_hulls(model) if has and not box else []
        self.collision_status.set('Box collider' if box else f'Convex collision • {len(hulls)} hull(s)' if hulls else 'Native collision (preserved)' if has else 'No collision blocks')
        self.preview.collision_box=box if self.collision_show.get() else None;self.preview.collision_edges=hull_edges(hulls) if self.collision_show.get() and hulls else [];self.preview.draw()
    def collision_studio(self):
        from collision_ui import open_collision
        return open_collision(self)
    def export_selection(self):
        slot=self.selected();path=dict(self.slots).get(slot)
        return ('texture',path or 'texture.dds') if slot is not None and (path or slot in self.variant.replacements) else None
    def read_export_resource(self,original):
        slot=self.selected()
        return self.current_texture(slot,original) if slot is not None else None
    def show_texture(self,*_):
        self.save_btn.refresh();slot=self.selected();self.remaster_btn.state(['!disabled'] if slot is not None and (dict(self.slots).get(slot) or slot in self.variant.replacements) else ['disabled'])
        if slot is None:return
        self.detail.set(dict(self.slots)[slot] or 'Empty texture slot');self.photo=None
        try:
            raw=self.current_texture(slot)
            if not raw:raise ValueError('No texture assigned')
            w,h=dimensions(raw);self.detail.set(self.detail.get()+f' • {w} × {h} original pixels')
            self.photo=tk.PhotoImage(master=self,data=image_bytes(raw,112),format='PPM');self.image.configure(image=self.photo,text='',width=112,height=112)
        except Exception as e:self.image.configure(image='',text=str(e),width=30,height=5)
    def remaster_texture(self):
        slot=self.selected()
        if slot is None:return
        try:
            from texture_remaster_ui import RemasterDialog
            raw=self.current_texture(slot)
            scope=self.mode.get();path=am.target(dict(self.slots)[slot]) if scope=='Project textures' else dict(self.slots)[slot];entry=self.project_entry(path) if scope=='Project textures' else None;expected=self.project_source
            if scope=='Project textures' and slot[1]!=0:raise ValueError('Choose a Base Color slot for project remastering.')
            def apply(result):
                if self.mode.get()!=scope or self.current_texture(slot)!=raw:raise ValueError('This texture changed since Remaster Studio opened. Reopen it to use the latest texture.')
                if scope=='Project textures':self.commit_project(am.target(path),am.paint_result(entry,'Base Color',result),expected)
                else:self.variant.replace(slot,result);self.refresh();w,h=dimensions(result);self.status.set(f'Remastered texture to {w} × {h}. Export variant when ready.')
            path=dict(self.slots).get(slot)
            try:original=self.variant.texture(slot,True)
            except (OSError,ValueError):original=None
            if path:
                from meshes import normalize
                key=normalize(path);archive,archive_name=self.variant.library.archived_texture(key if key.startswith('textures/') else 'textures/'+key)
            else:archive,archive_name=None,''
            RemasterDialog(self,raw,apply,self.studio.app.mesh_executor,path or 'Replacement texture',data_map=slot[1]!=0,original_raw=original,archive_raw=archive,archive_name=archive_name,preferences_path=getattr(self.studio.app,'preferences_path',None))
        except Exception as exc:messagebox.showerror('Texture remaster',str(exc),parent=self)
    def import_texture(self):
        slot=self.selected()
        if slot is None:return
        path=filedialog.askopenfilename(parent=self,title='Choose replacement texture',filetypes=[('Textures','*.dds *.png *.jpg *.jpeg')])
        if not path:return
        try:
            with processing(self,'Importing asset texture…'):raw=import_texture(path)
            if self.mode.get()=='Project textures':
                target=self.selected_target();self.commit_project(target,am.paint_result(self.project_entry(target),'Base Color',raw),self.project_source)
            else:self.variant.replace(slot,raw);self.refresh();self.status.set(f'{len(self.variant.replacements)} copy texture slot(s) replaced.')
        except Exception as e:messagebox.showerror('Texture import',str(e),parent=self)
    def reset(self):
        if not self.can_copy:return
        slot=self.selected()
        if slot is not None:self.mode.set('Independent copy');self.variant.replacements.pop(slot,None);self.refresh()
    def front_angle(self,mesh=None):return 0.
    @property
    def models(self):return (self.preview,self.preview)
    def paint_targets(self):
        """Only diffuse paths actually bound to visible UV geometry are paint targets."""
        visible={normalize(k) for _,_,k in self.mesh.parts if k} if self.mesh else set()
        out={}
        for slot,path in self.slots:
            if slot[1]!=0 or not path:continue
            try:key=am.target(path)
            except ValueError:continue
            if key in visible:out.setdefault(key,slot)
        return out
    def choose_paint_target(self):
        slot=self.selected();targets=self.paint_targets()
        if slot is not None:
            diffuse=dict(self.slots).get((slot[0],0))
            if diffuse:
                try:key=am.target(diffuse)
                except ValueError:key=None
                if key in targets:self.select_texture_path(key);return
        if targets:self.select_texture_path(next(iter(targets)))
    def validate_paint_surface(self,path):
        self.check_project()
        if self.mode.get()!='Project textures':raise ValueError('Surface switching requires Project textures mode. Create a project variant for isolated edits.')
        slot=self.paint_targets().get(path)
        if slot is None:raise ValueError('This surface does not have a supported diffuse texture and UV layout.')
        raw=self.variant.texture(slot,True)
        if not raw:raise ValueError('The surface texture could not be loaded.')
        key=next(p for _,_,p in self.mesh.parts if p and normalize(p)==path)
        am.paint_geometry(self.mesh,key,raw)
        return slot
    def switch_paint_surface(self,previous,path,hit=None):
        # The old painter is kept until the replacement opens successfully.
        try:
            self.validate_paint_surface(path);state=previous.surface_state();old_selection=self.tree.selection()
            self.select_texture_path(path);self.paint_window=None
            new=self.open_material_brush(transferred=state) if previous.material_mode else self.paint(True)
            if new is None:
                self.paint_window=previous
                if old_selection:self.tree.selection_set(old_selection)
                return False
            try:new.restore_surface_state(state)
            except Exception as exc:new.status.set('Surface opened; brush settings could not be restored: '+str(exc))
            previous.destroy();new.lift()
            if hit is not None:
                try:new.update_idletasks();new.paint_surface_hit(hit)
                except Exception as exc:new.status.set('Surface switched; click again to paint: '+str(exc))
            return True
        except Exception as exc:
            previous.status.set('Cannot paint this surface: '+str(exc));return False
    def selected_target(self):
        slot=self.selected()
        if slot is None or slot[1]!=0:raise ValueError('Select a Base Color (diffuse) texture slot.')
        return am.target(dict(self.slots)[slot])
    def select_texture_path(self,path):
        for n,(slot,source) in enumerate(self.slots):
            if slot[1]!=0 or not source:continue
            try:matches=am.target(source)==am.target(path)
            except ValueError:continue
            if matches:
                self.tree.selection_set(str(n));self.tree.see(str(n));self.show_texture();return True
        return False
    def project_entry(self,path):
        self.check_project();entry=self.project_source.get(stem(path),am.blank(path))
        if normalize(entry['diffuse'])!=path:raise ValueError('A project material with the same texture stem has a different extension. Resolve it in Material Studio first.')
        from ftt.materials.reflection_tools import pack_entry
        return pack_entry(self.variant.library,path,entry) or entry
    def check_project(self):
        if self.variant_source is not self.studio.app.world.variant_assets or self.project_source is not self.studio.app.world.pbr_materials:raise ValueError('Project materials changed. Reopen Asset Studio before editing to avoid overwriting changes.')
        if getattr(self.studio.app,'_publish_busy',False):raise ValueError('Wait for publishing to finish.')
    def current_texture(self,slot,original=False):
        raw=self.variant.texture(slot,original=original or self.mode.get()=='Project textures')
        if not original and self.mode.get()=='Project textures' and slot[1]==0:
            try:path=am.target(dict(self.slots)[slot])
            except ValueError:return raw
            entry=self.project_source.get(stem(path),{});return am.base_color(entry,raw) if entry and normalize(entry['diffuse'])==path else raw
        return raw
    def commit_project(self,path,entry,expected):
        from ftt.materials.pbr_materials import validate_entry
        self.check_project()
        if expected is not self.project_source:raise ValueError('Texture changed while editor was open. Reopen painting.')
        key=stem(path);new=dict(self.project_source)
        if entry is None:new.pop(key,None)
        else:
            entry=dict(entry)
            if self.project_variant is None:entry['asset_source']=[self.variant.row.source,self.variant.row.id]
            validate_entry(key,entry);new[key]=entry
        from ftt.materials.global_textures import check_pbr_conflict
        check_pbr_conflict(self.studio.app.world.global_textures,new)
        app=self.studio.app;app.snapshot_fields('Edit asset texture / material',shared=('pbr_materials',));app.world.pbr_materials=new;self.project_source=new;self.variant.library.project_materials=new;app.finish_edit();app.ensure_mesh_library();app.request_redraw();app.workflows.refresh();self.refresh();self.status.set('Saved to isolated variant. All instances of this variant update; the original stays unchanged.' if self.project_variant is not None else 'Saved to project. Matching texture paths share this material; included in full publishing.')
    def paint(self,three_d=True):
        try:
            if self.paint_window is not None and self.paint_window.winfo_exists():self.paint_window.lift();return self.paint_window
            if self.mode.get()=='Project textures':self.choose_paint_target()
            slot=self.selected();path=self.selected_target();scope=self.mode.get();role=self.paint_role.get();source=self.project_source
            if scope=='Project textures':
                entry=self.project_entry(path)
                if entry.get('paint_layers') and not messagebox.askyesno('Flatten material layers','Single-channel painting uses the baked maps and will replace the editable material layer stack when applied. Continue?',parent=self):return
                raw=am.paint_input(entry,self.variant.texture(slot,True),role);mesh=self.mesh;key=path
                # Resolve the actual parsed texture key, including canonical path spelling.
                key=next((p for _,_,p in mesh.parts if p and normalize(p)==path),path)
                def apply(result):
                    nonlocal source,entry
                    from background_publish import run_job
                    entry_new=run_job(self,self.studio.app,'Preparing painted material…',lambda control:am.paint_result(entry,role,result));self.mode.set('Project textures');self.commit_project(path,entry_new,source);source=self.project_source;entry=entry_new
            else:
                if role!='Base Color':raise ValueError('Independent copy painting currently supports Base Color. Use project texture mode for PBR maps.')
                raw=self.variant.texture(slot)
                if not raw:raise ValueError('No texture data available.')
                v=copy(self.variant);v.replacements=dict(v.replacements);v.replace(slot,raw);mesh=v.preview();key=v.path(slot)
                def apply(result):
                    nonlocal raw
                    if self.variant.texture(slot)!=raw:raise ValueError('Copy texture changed while painting. Reopen the painter.')
                    self.variant.replace(slot,result);raw=result;self.mode.set(scope);self.refresh();self.status.set('Painted copy texture; export the independent variant when ready.')
            if not raw:raise ValueError('No texture data available.')
            if three_d:
                from ftt.characters.face_paint_ui import FacePaintStudio
                mesh,ids=am.paint_geometry(mesh,key,raw)
                composite=am.PaintPreview(mesh,key,entry,self.variant.texture(slot,True),role) if scope=='Project textures' else None
                self.paint_window=FacePaintStudio(self,mesh,SimpleNamespace(path=path+' • '+role),raw,ids,key,apply,self.studio.app.mesh_executor,asset_mode=True,material_preview=composite)
            else:
                from ftt.materials.texture_paint_ui import TexturePaintStudio
                self.paint_window=TexturePaintStudio(self,raw,apply,title='Texture Paint — '+role)
            return self.paint_window
        except Exception as e:messagebox.showerror('Texture Paint',str(e),parent=self)
    def open_material_brush(self,previous=None,transferred=None):
        try:
            if self.paint_window is not None and self.paint_window.winfo_exists():
                if previous is not self.paint_window:self.paint_window.lift();return self.paint_window
                if not previous.close():return
            if self.mode.get()!='Project textures':raise ValueError('Create a project variant first to paint an independent PBR material.')
            self.check_project();self.choose_paint_target();slot=self.selected();path=self.selected_target();source=self.project_source;entry=self.project_entry(path);raw=self.variant.texture(slot,True)
            if not raw:raise ValueError('No Base Color texture available.')
            key=next((p for _,_,p in self.mesh.parts if p and normalize(p)==path),path)
            mesh,ids=am.paint_geometry(self.mesh,key,raw);normal=None
            try:normal=self.variant.texture((slot[0],1),True)
            except (OSError,ValueError,KeyError):pass
            def apply(result):
                nonlocal source
                self.commit_project(path,result,source);source=self.project_source
            from ftt.materials.material_brush_ui import MaterialPaintStudio
            self.paint_window=MaterialPaintStudio(self,mesh,SimpleNamespace(path=path),ids,key,entry,raw,normal,apply,self.studio.app.mesh_executor,transferred=transferred)
            return self.paint_window
        except Exception as e:messagebox.showerror('Material Brush',str(e),parent=self)
    def assign_material(self):
        try:
            path=self.selected_target();entry=self.project_entry(path);expected=self.project_source
            if entry.get('paint_layers') and not messagebox.askyesno('Replace material layers','Assigning a whole material will replace the editable paint stack. Continue?',parent=self):return
            lib=Library(Path(self.studio.app.preferences_path).parent/'MaterialLibrary');items,_=lib.list()
            if not items:raise ValueError('Personal material library is empty. Create or import materials in PBR Material Studio.')
            d=EditorWindow(self);d.title('Assign material');d.geometry('470x500');f=ttk.Frame(d,padding=10);f.pack(fill='both',expand=True)
            ttk.Label(f,text=path,wraplength=420).pack(anchor='w');tree=ttk.Treeview(f,show='tree',selectmode='browse');tree.pack(fill='both',expand=True,pady=5)
            for k,name in sorted(items.items(),key=lambda p:p[1].casefold()):tree.insert('','end',iid=k,text=name)
            replace_color=tk.BooleanVar(d,value=False);ttk.Checkbutton(f,text='Replace Base Color (otherwise keep project / game color)',variable=replace_color).pack(anchor='w')
            def apply():
                sel=tree.selection()
                if not sel:return
                try:
                    _,material=lib.get(sel[0]);self.mode.set('Project textures');self.commit_project(path,am.assign(entry,material,path,replace_color.get()),expected);d.destroy()
                except Exception as e:messagebox.showerror('Assign material',str(e),parent=d)
            ttk.Button(f,text='Assign to project',style='Accent.TButton',command=apply).pack(fill='x',pady=5);tree.bind('<Double-Button-1>',lambda e:apply());return d
        except Exception as e:messagebox.showerror('Assign material',str(e),parent=self)
    def edit_material(self):
        try:
            path=self.selected_target();entry=self.project_entry(path)
            from ftt.materials.pbr_project_ui import ProjectMaterial
            from pbr_materials_ui import open_project_material
            existing=getattr(self,'material_window',None)
            if existing is not None and existing.winfo_exists():existing.lift();return existing
            self.mode.set('Project textures');raw=self.current_texture(self.selected());expected=self.project_source
            def full():
                w=open_project_material(self.studio.app,path)
                if w:self.status.set('Full Material Studio opened. Reopen Asset Studio after saving there.')
            self.material_window=ProjectMaterial(self,path,entry,expected,self.commit_project,raw,full,self.assign_material)
            return self.material_window
        except Exception as e:messagebox.showerror('Edit material',str(e),parent=self)
    def remove_project_material(self):
        try:
            path=self.selected_target();self.check_project()
            if stem(path) not in self.project_source:return
            if self.project_variant is not None:
                entry=self.project_entry(path);keep=am.blank(path);keep['albedo']=entry['albedo']
                if messagebox.askyesno('Remove material maps','Remove PBR maps but retain the required variant Base Color?',parent=self):self.commit_project(path,keep,self.project_source)
            elif messagebox.askyesno('Remove project material','Remove all project-owned maps and Base Color for this shared texture path?',parent=self):self.mode.set('Project textures');self.commit_project(path,None,self.project_source)
        except Exception as e:messagebox.showerror('Remove material',str(e),parent=self)
    def export(self):
        path=filedialog.asksaveasfilename(parent=self,title='Export standalone asset variant (copy edits only)',initialfile=self.name.get()+'.zip',defaultextension='.zip',filetypes=[('Mod archive','*.zip')])
        if not path:return
        try:
            with processing(self,'Exporting asset variant…'):name,masters=self.variant.export(self.edid.get().strip(),self.name.get().strip(),path)
            self.status.set(f'Exported {name}. Required masters: '+', '.join(masters));messagebox.showinfo('Asset variant exported','Install the ZIP with the NVForever launcher or a compatible mod manager and enable its plugin. The variant is a new base record, not an automatic replacement of existing objects. World-project placement of packaged assets is not yet supported.',parent=self)
        except Exception as e:messagebox.showerror('Asset variant export',str(e),parent=self)
