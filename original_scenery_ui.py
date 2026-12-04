"""Full object-editing context for an original location, using the common scene viewport."""
from ftt.construction.assembly_ui import LocationAssemblyUI
from ftt.construction.prefab_ui import LocationPrefabUI
import math, tkinter as tk
from tkinter import ttk
from copy import deepcopy,copy
from types import SimpleNamespace
from vanilla_interior_ui import EmbeddedOriginalScene
from vanilla_interior import surface_position,plane_position
from mesh_view import world_vertices,Preview
from original_scenery import KEYS,allowed_base,movable_records,position,allocate,validate
from asset_browser import Catalog,CATEGORIES,PAGE_SIZE
from preview_link import PreviewLink
from design_ui import PANEL,FG,SELECT,BORDER
from dark_dialogs import messagebox
from hotkeys import alt_pressed, shortcut_modified, dispatch_tool
from ftt.construction.construction import snapped
from placement import reset_rotation,rotate_preview,preview_shape

class OriginalSceneryScene(LocationAssemblyUI,LocationPrefabUI,EmbeddedOriginalScene):
    assembly_original=True
    scene_edit=True
    def __init__(self,route,cell_id,mojave=None):
        self.placement_angle=0.;self.placement_alt=False;self.alt_held=False;self.hover_point=None;self.top_held=False;self.camera_held=set();self.camera_pointer=None;self.gesture_button=None;self.selected=None;self.group_refs=();self.asset=None;self.syncing=False;self.preview_link=None;self.ghost=None;self.snap_hint=None;self.hover_job=None
        self.wire=tk.BooleanVar(route.manager,value=False);self.light_preview=tk.BooleanVar(route.manager,value=True);self.night=tk.BooleanVar(route.manager,value=False);self.doors=tk.BooleanVar(route.manager,value=True)
        # Base initialization calls overridden methods before the asset panel exists.
        super().__init__(route,cell_id,None,mojave=mojave)
        self.selected=None;self.tool.set('Select');self.selection_text.set('Select an object in the viewport or object list.');self.note.set('Place an asset on the loaded surface, or select an existing object.');self.apply_btn.pack_forget()
        self.base_refs=deepcopy(self.refs);self.allowed=movable_records(self.app.game_master,self.cell_id,self.base_refs,self.scene_records)
        self.allowed={k:r for k,r in self.allowed.items() if str(k) not in route.moves}
        self.originals={o['ref']:dict(o) for o in self.base_refs}
        if mojave is not None:
            self.grid_snap=self.app.grid_snap;self.grid_size=self.app.grid_step;self.angle_snap=self.app.angle_snap;self.angle_size=self.app.angle_step
        else:
            from preferences import read_settings
            prefs=read_settings(self.app.preferences_path)
            self.grid_snap=tk.BooleanVar(self,value=bool(prefs.get('interior_grid_snap',self.app.grid_snap.get())));self.grid_size=tk.StringVar(self,value=str(prefs.get('interior_grid_step',self.app.grid_step.get())));self.angle_snap=tk.BooleanVar(self,value=bool(prefs.get('interior_angle_snap',True)));self.angle_size=tk.StringVar(self,value=str(prefs.get('interior_angle_step',90)))
        self.axis=tk.StringVar(self,value='Z');self.edge_snap=self.app.edge_snap;self.edge_step=self.app.edge_step
        if mojave is None:
            self.edge_snap=tk.BooleanVar(self,value=bool(prefs.get('interior_edge_snap',False)));self.edge_step=tk.StringVar(self,value=str(prefs.get('interior_edge_step',32)))
        from scene_toolbar import build_construction
        construction_start=len(self.edit_flow.groups)
        build_construction(self.edit_flow,self.app,self.axis,self.grid_snap,self.grid_size,self.angle_snap,self.angle_size,self.schedule,self.construction_changed)
        from scene_toolbar import add_edge_snap
        add_edge_snap(self.edit_flow,self.app,self.edge_snap,self.edge_step,self.construction_changed)
        # Place the shared snap controls directly after the shared camera row,
        # ahead of location-specific cutaway controls constructed by the base scene.
        groups=self.edit_flow.groups;at=self.construction_insert
        groups[at:]=groups[construction_start:]+groups[at:construction_start];self.edit_flow.schedule()

        sidebar=self.inspector.content
        self.app.button(sidebar,"Rotate preview (R)",lambda:self.rotate_placement(self.app.snap_step(self.angle_size) if self.angle_snap.get() else 15)).pack(fill="x",pady=2)
        self.floor_button=self.app.button(sidebar,'Snap to ground' if mojave is not None else 'Snap to floor',self.snap_selected_surface);self.floor_button.pack(fill='x',pady=2)
        from selection_copy_ui import build as build_place_copy
        self.place_copy_button=build_place_copy(self,sidebar)
        self.app.button(sidebar,'Travel & connections',route.manager.connections).pack(fill='x',pady=2)
        b=self.app.button(sidebar,'Select editable objects',self.select_editable);b.pack(fill='x',pady=2)
        self.app.tooltips.attach(b,'Select project-added objects and safe original references only. Protected or disabled objects are excluded from group operations.')
        settings=self.inspector.location_content
        self.app.button(settings,'Environment records…',lambda:__import__('ftt.projects.project_record_ui', fromlist=["*"]).open_environment(self.app,self.cell_id,True)).pack(fill='x',pady=2)
        if mojave is not None:
            self.app.button(self.terrain_flow.terrain_drawer.group(),'Original landscape…',lambda:__import__('original_landscape_ui').open_editor(self),width=0,style='Compact.TButton').pack(side='left',padx=1)
        ttk.Label(settings,text='Original location protections',style='Section.TLabel').pack(anchor='w',pady=(8,2))
        ttk.Label(settings,text='Edits are saved to the project, not the source game. Persistent, linked or scripted references are protected. Shared project asset variants can be placed here.'+(' Use Original landscape for bounded height and base texture edits. Roads remain read-only.' if mojave is not None else ''),style='Hint.TLabel',wraplength=195).pack(anchor='w',fill='x',pady=(0,5))
        self.remove_button=ttk.Button(sidebar,text='Remove / disable selected…',command=self.remove);self.remove_button.pack(fill='x',pady=(6,2));self.reset_button=ttk.Button(sidebar,text='Restore original object',command=self.restore);self.reset_button.pack(fill='x',pady=2)
        ttk.Button(sidebar,text='Focus selected object',command=self.focus).pack(fill='x',pady=2)
        self.inspector.bind_children()
        # Match the constructed-location inspector / viewport / library split.
        body=self.canvas.master.master
        right=ttk.Frame(body,width=350,padding=4);right.pack_propagate(False);body.add(right,weight=0)
        tabs=self.right_tabs=ttk.Notebook(right,style='World.TNotebook');tabs.pack(fill='both',expand=True);library=ttk.Frame(tabs,padding=4);placed=ttk.Frame(tabs,padding=4);tabs.add(library,text='Asset library');tabs.add(placed,text='Placed objects')
        self.interior_library=mojave is None
        self.category=tk.StringVar(self,value='Buildings & structures' if mojave is not None else 'Floors');self.kind=self.category;self.query=tk.StringVar(self);self.show_helpers=tk.BooleanVar(self,value=False);self.results=[];self.page=0;self.gallery=None
        if self.interior_library:
            from interior_assets import InteriorCatalog,INTERIOR_CATEGORIES
            from preferences import read_settings
            from interior_library_ui import build_interior_library
            prefs=read_settings(self.app.preferences_path);self.favorites=self.app.read_ids(prefs.get('interior_favorites'));self.recent=self.app.read_ids(prefs.get('interior_recent'));self.catalog=InteriorCatalog.cached(self.app.game_master);self.categories=INTERIOR_CATEGORIES
            build_interior_library(self,library,self.app,self.categories)
        else:
            self.favorites=self.app.favorites;self.catalog=Catalog(self.app.game_master);self.categories=CATEGORIES;self.asset_count=self.count=tk.StringVar(self);self.asset_detail=tk.StringVar(self)
            from world_library_ui import build_world_library
            build_world_library(self,library,self.app,self.categories,self.app.view.renderer,allow_scatter=False)
        self.category.trace_add('write',lambda *_:self.search_reset());self.query.trace_add('write',lambda *_:self.search_reset());self.search_reset()
        from placed_objects_ui import PlacedObjects,object_actions,selection_actions
        self.placed_objects=PlacedObjects(placed,self.app,self.list_select,self.focus,multiple=True);self.objects=self.placed_objects.list;self.object_filter=self.placed_objects.query
        from world_asset_edit import list_context
        self.objects.bind("<Button-3>",lambda e:list_context(self,e,"original"))
        self.object_actions=object_actions(placed,self.app,self.focus,self.placed_visual,self.duplicate,self.remove)
        self.selection_bar=selection_actions(placed,self.app,self.all_objects,self.clear_selection)
        from hotkeys import bind_scene_history
        for widget in (self.canvas,self.objects):bind_scene_history(widget,lambda:self.scene_history(False),lambda:self.scene_history(True))
        self.objects.bind('<Control-a>',self.all_objects)
        self.objects.bind('<Control-d>',lambda e:(self.duplicate() if not self.busy() else None,'break')[1]);self.objects.bind('<Delete>',lambda e:(self.remove(),'break')[1]);self.canvas.bind('<Control-d>',lambda e:(self.duplicate() if not self.busy() else None,'break')[1]);self.canvas.bind('<KeyRelease>',self.camera_release);self.canvas.bind('<FocusOut>',self.camera_blur,add='+');self.canvas.bind('<Control-q>',self.toggle_angle);self.canvas.tag_bind('original-gate','<Double-Button-1>',self.pick_gate_marker)
        self.canvas.bind('<Motion>',self.hover);self.canvas.bind('<Leave>',self.clear_ghost);self.canvas.bind('<ButtonRelease-1>',self.release_object);self.canvas.bind('<ButtonRelease-2>',self.end_camera);self.canvas.bind('<ButtonRelease-3>',self.end_camera);self.canvas.bind('<Delete>',lambda e:(self.remove() if not self.busy() else None,'break')[1]);self.canvas.bind('<Escape>',self.cancel_tool)
        self.placed_objects.bind_actions(self.object_actions,self.selection_bar,busy=self.busy)
        self.canvas.bind('<Button-3>',self.right_press);self.canvas.bind('<B3-Motion>',self.right_move);self.canvas.bind('<ButtonRelease-3>',self.right_release)
        self.canvas.bind('<B1-Motion>',self.left_move);self.canvas.bind('<ButtonRelease-1>',self.left_release)
        self.camera_keys.changed=self.camera_changed;self.camera_keys.busy=lambda:bool(self.object_drag or (self.drag and self.drag[0] not in ('orbit','pan')) )
        for v in (self.mode,self.plane,self.cut,self.cut_height):v.trace_add('write',lambda *_:self.refresh_ghost())
        self.build_assembly_controls(sidebar);self.inspector.bind_children()
        self.sync_from_project();self.fit();self.schedule()
    def scene_history(self,redo):
        self.release_object();self.drag=None;self.gesture_button=None
        self.app.redo_action() if redo else self.app.undo_action()
        self.sync_from_project();self.schedule()
    def busy(self):return bool(self.drag or self.object_drag or self.gesture_button)
    def activate_tool(self,name):
        b=self.tool_buttons.get(name)
        if b is None or b.instate(['disabled']):return
        if name=='Place':self.place_selected()
        else:b.invoke()
    def key_down(self,e):
        k=e.keysym.lower();k='shift' if k in ('shift_l','shift_r') else k
        if dispatch_tool(e,'exterior' if self.original_exterior_shell else 'interior',self.activate_tool,self.busy()):return 'break'
        if k in ('alt_l','alt_r'):
            self.alt_held=True;self.placement_alt=True;self.refresh_ghost();return 'break'
        if self.tool.get()=='Place' and not self.busy():
            from placement import rotation_delta
            delta=rotation_delta(e,self.angle_size.get() if self.angle_snap.get() else 0)
            if delta is not None:
                self.rotate_placement(delta);return 'break'
        if k=='t' and not shortcut_modified(e.state,allow_shift=True):
            if not self.busy() and not self.top_held:self.top_held=True;self.top()
            return 'break'
        if not shortcut_modified(e.state) and k in ('c','q','f'):
            if not self.busy():
                if k=='c':self.focus()
                elif k=='q':self.grid_snap.set(not self.grid_snap.get());self.construction_changed()
                else:self.snap_selected_surface()
            return 'break'
        # Track Shift in the movement controller even when GECK consumes it.
        if k=='shift':self.camera_keys.press(e)
        if self.app.geck_enabled.get() and not shortcut_modified(e.state,allow_shift=True):
            if k=='s':self.camera_held.add('s')
            if k in ('shift','space','v','x','y','z'):
                if k not in self.camera_held:self.camera_pointer=None
                self.camera_held.add(k);return 'break'
        return super().key_down(e)
    def toggle_angle(self,e=None):
        if not self.busy():self.angle_snap.set(not self.angle_snap.get());self.construction_changed()
        return 'break'
    def construction_changed(self,*_):
        try:
            if self.original_exterior_shell:self.app.save_construction_prefs()
            else:
                from preferences import update_settings
                update_settings(self.app.preferences_path,interior_grid_snap=self.grid_snap.get(),interior_grid_step=self.grid_size.get(),interior_angle_snap=self.angle_snap.get(),interior_angle_step=self.angle_size.get(),interior_edge_snap=self.edge_snap.get(),interior_edge_step=self.edge_step.get())
        except OSError as exc:self.note.set(str(exc))
        self.refresh_ghost();self.schedule()
    def cancel_tool(self,e=None):
        if not self.busy():
            if self.tool.get()=='Place':self.tool.set('Select');self.alt_held=False;self.placement_alt=False;self.clear_ghost();self.schedule()
            elif getattr(self.route.manager,'focus',None) and self.route.manager.focus.active:self.route.manager.focus.exit()
            elif self.tool.get()!='Select':self.tool.set('Select');self.clear_ghost();self.schedule()
            else:self.clear_selection()
        return 'break'
    def camera_release(self,e):
        self.camera_keys.release(e);k=e.keysym.lower();self.camera_held.discard('shift' if k in ('shift_l','shift_r') else k);self.camera_pointer=None
        if k=='t':self.top_held=False
        if k in ('alt_l','alt_r'):self.alt_held=False;self.placement_alt=False;self.refresh_ghost()
    def camera_blur(self,e=None):
        self.camera_keys.stop();self.camera_held.clear();self.camera_pointer=None;self.top_held=False;self.gesture_button=None;self.drag=None;self.release_object();self.alt_held=False;self.placement_alt=False;self.clear_ghost()
    def camera_changed(self):self.refresh_ghost();self.schedule()
    def top(self):super().top();self.refresh_ghost()
    def set_original_view(self):super().set_original_view();self.refresh_ghost()
    def start_drag(self,e,mode):
        if self.busy():return 'break'
        self.canvas.focus_set();self.clear_ghost();super().start_drag(e,mode)
    def end_camera(self,e):
        if not self.drag:return
        self.drag=None;self.hover(e);self.schedule()
    def zoom(self,e):
        from scene_camera_gestures import wheel
        wheel(self.camera,e,2048 if self.original_exterior_shell else 128);self.camera_changed();return 'break'
    def cached_bounds(self,base):
        mesh=self.local_meshes.get(base) or self.app.mesh_cache.get(base,(None,''))[0]
        return mesh.bounds if mesh and mesh.vertices else None
    def resolve_snap(self,o,x,y,axis_lock=None):
        from ftt.construction.interior_snap import snap_position,capture_distance
        grid=self.grid_step_value();edge=0
        if self.edge_snap is not None and self.edge_snap.get():
            edge=capture_distance(self.app.snap_step(self.edge_step),self.camera.scale)
        neighbors=tuple(dict(r,slot=r['ref']) for r in self.refs if r['ref']!=-999 and not r.get('disabled')) if edge else ()
        return snap_position(dict(o,slot=o.get('ref')),x,y,neighbors,self.cached_bounds,grid,edge,axis_lock,unbounded=True)
    def set_snap_hint(self,o,x,y,target):
        self.snap_hint=(dict(o,x=x,y=y),target) if self.edge_snap is not None and self.edge_snap.get() else None
    def draw_snap_hint(self):
        from ftt.construction.interior_snap import draw_footprint
        if not self.snap_hint or not self.edge_snap.get():return
        obj,target=self.snap_hint;color='#81d6a8' if target is not None else '#82c5f4'
        draw_footprint(self.canvas,self.camera,obj,self.cached_bounds(obj['base']),color)
        other=next((o for o in self.refs if o['ref']==target and not o.get('disabled')),None)
        if other:draw_footprint(self.canvas,self.camera,other,self.cached_bounds(other['base']),color)
    def grid_step_value(self):return self.app.snap_step(self.grid_size) if self.grid_snap.get() else 0
    def snap_selected_surface(self):
        o=self.target()
        if not o or not o['movable'] or len(self.selection_keys())>1:self.note.set('Select one editable object to snap to a surface.');return
        if self.terrain:
            mesh,t=self.terrain;cam=copy(self.camera);cam.pitch=90;cam.yaw=0;cam.x=o['x'];cam.y=o['y'];sx,sy=cam.project(o['x'],o['y'],o['offset'])[:2]
            pos=surface_position(cam,sx,sy,[(mesh,world_vertices(mesh,t,t['offset']))],horizontal=False)
            z=pos[2] if pos is not None else None
        else:
            from ftt.construction.interior_floor import floor_alignment
            from interior_assets import interior_category
            mesh=self.mesh(o['base']);neighbors=[]
            for other in self.refs:
                if other['ref']==o['ref'] or other['disabled']:continue
                entry=self.app.game_master.entries.get(other['base'])
                if entry and interior_category(entry) in ('Floors','Stairs & ramps'):
                    neighbors.append((dict(other,slot=other['ref']),self.mesh(other['base']),True))
            if not mesh or any(m is None for _,m,_ in neighbors):self.note.set('Floor or object models are loading or unavailable.');return
            result=floor_alignment(dict(o,slot=o['ref']),mesh,neighbors);z=result[0] if result else None
        if z is None:self.note.set('No usable ground or floor surface found.');return
        self.update_target({'offset':z})
    def door(self):return None
    def landing_target(self):return None
    def target(self):return next((o for o in getattr(self,'refs',[]) if o['ref']==self.selected and o['ref']!=-999),None)
    def selection_keys(self):
        valid={o['ref'] for o in getattr(self,'refs',[]) if o['ref']!=-999}
        if self.selected not in self.group_refs:self.group_refs=(self.selected,) if self.selected in valid else ()
        self.group_refs=tuple(k for k in self.group_refs if k in valid)
        return self.group_refs
    def selected_items(self):
        keys=set(self.selection_keys());return [o for o in self.refs if o['ref'] in keys]
    def editable_selection(self):
        items=self.selected_items();return bool(items) and all(o['movable'] and not o.get('disabled') for o in items)
    def transform_anchor(self):
        items=self.selected_items()
        if len(items)<2:return self.target()
        return dict(x=sum(o['x'] for o in items)/len(items),y=sum(o['y'] for o in items)/len(items),offset=sum(o['offset'] for o in items)/len(items),angle=0.,angle_x=0.,angle_y=0.,scale=1.,movable=self.editable_selection())
    def select_many(self,keys,primary=None):
        valid={o['ref'] for o in self.refs if o['ref']!=-999};self.group_refs=tuple(k for k in dict.fromkeys(keys) if k in valid);self.selected=primary if primary in self.group_refs else (self.group_refs[0] if self.group_refs else None)
        self.select_object(self.target(),preserve=True)
    def all_objects(self,e=None):
        self.select_many(o['ref'] for o in self.refs if o['ref']!=-999 and not o.get('disabled'));return 'break'
    def select_editable(self):
        if self.busy():return
        self.select_many(o['ref'] for o in self.refs if o['ref']!=-999 and o.get('movable') and not o.get('disabled'))
    def clear_selection(self,e=None):
        self.select_many(());return 'break'
    def area(self):return self.app.world.original_areas.get(str(self.cell_id),{})
    def sync_from_project(self):
        a=self.area();sel=self.selected;self.refs=deepcopy(self.base_refs)
        if self.mojave is not None and a.get('landscape',{})!=getattr(self,'landscape_preview',{}):
            try:
                from vanilla_interior import load_mojave_scene
                _,_,mesh,t=load_mojave_scene(self.app.game_master,self.mojave,scenery=True,landscape=a.get('landscape'));self.terrain=(mesh,t);self.local_meshes[-999]=mesh;self.landscape_preview=deepcopy(a.get('landscape',{}))
            except ValueError as e:self.note.set(str(e))
        for o in self.refs:
            o['movable']=o['ref'] in self.allowed
            o.update(a.get('overrides',{}).get(str(o['ref']),{}))
        for k,o in a.get('objects',{}).items():self.refs.append(dict(o,ref=-int(k),movable=True))
        self.selected=sel if any(o['ref']==sel for o in self.refs) else None
        self.select_object(self.target(),preserve=True)
        self.ghost=None;self.snap_hint=None
    def commit(self,label,objects=None,overrides=None,next_object=None):
        from original_scenery import commit_area
        if commit_area(self.app,self.cell_id,label,objects,overrides,next_object):self.refresh_list()
    def persist(self):
        o=self.target()
        if not o or not o['movable']:return
        data={k:o[k] for k in KEYS};data['disabled']=o.get('disabled',False)
        try:
            position(self.app.game_master,self.cell_id,data)
            if o['ref']<0:
                table=deepcopy(self.area().get('objects',{}));table[str(-o['ref'])]=dict(table[str(-o['ref'])],**data,base=o['base']);self.commit('Transform placed object',objects=table)
            else:
                table=deepcopy(self.area().get('overrides',{}));old=self.originals[o['ref']]
                if all(abs(old.get(k,0)-data[k])<1e-5 for k in KEYS) and old.get('disabled',False)==data['disabled']:table.pop(str(o['ref']),None)
                else:table[str(o['ref'])]=data
                self.commit('Transform original object',overrides=table)
        except ValueError as exc:self.note.set(str(exc));self.sync_from_project()
    def persist_group(self):
        if not self.editable_selection():self.sync_from_project();return
        objects=deepcopy(self.area().get('objects',{}));overrides=deepcopy(self.area().get('overrides',{}))
        try:
            for o in self.selected_items():
                data={k:o[k] for k in KEYS};data['disabled']=o.get('disabled',False);position(self.app.game_master,self.cell_id,data)
                if o['ref']<0:objects[str(-o['ref'])]=dict(objects[str(-o['ref'])],**data,base=o['base'])
                else:
                    old=self.originals[o['ref']];key=str(o['ref'])
                    if all(abs(old.get(k,0)-data[k])<1e-5 for k in KEYS) and old.get('disabled',False)==data['disabled']:overrides.pop(key,None)
                    else:overrides[key]=data
            self.commit('Transform original-location group',objects=objects,overrides=overrides)
        except ValueError as exc:self.note.set(str(exc));self.sync_from_project()
    def refresh_fields(self):
        o=self.target();self.editing_fields=True
        try:
            for k,v in self.transform_vars.items():v.set(f'{o.get(k,0):.3f}' if o else '')
        finally:self.editing_fields=False;self.fields_dirty=False
        from transform_fields_ui import enable_transform
        enable_transform(self.transform_fields,self.transform_apply,bool(o and o['movable']) and len(self.selection_keys())==1)
        if hasattr(self,'remove_button'):
            self.remove_button.state(['!disabled'] if o and (self.editable_selection() if len(self.selection_keys())>1 else o['movable']) else ['disabled']);self.reset_button.state(['!disabled'] if o and len(self.selection_keys())==1 and o['ref']>0 and str(o['ref']) in self.area().get('overrides',{}) else ['disabled'])
    def commit_fields(self):
        if not self.fields_dirty:return
        o=self.target()
        if not o or not o['movable'] or len(self.selection_keys())>1:self.refresh_fields();return
        try:values={k:float(v.get()) for k,v in self.transform_vars.items()}
        except ValueError:self.note.set('Enter valid numeric transform values.');return
        self.update_target(values)
        if not self.fields_dirty:self.canvas.focus_set()
    def tool_changed(self):
        from hitch_monitor import mark_editor_priority
        mark_editor_priority(self.app)
        if self.tool.get()!='Place':self.reference_group=None;self.reference_prefab=None
        self.release_object();self.clear_ghost();self.commit_fields();self.canvas.focus_set();
        if self.tool.get()=='Place':self.place_selected()
        else:self.schedule()
    def select_object(self,o,preserve=False):
        if self.object_drag and self.object_drag[0]=='geck' and (not o or o['ref']!=self.selected):self.release_object()
        if not preserve:self.group_refs=(o['ref'],) if o and o['ref']!=-999 else ()
        if not o or o['ref']==-999:self.group_refs=();self.selected=None;self.selection_text.set('No object selected');self.note.set('Place an asset or select an object.');self.refresh_fields();self.refresh_list();self.schedule();return
        self.selected=o['ref'];e=self.app.game_master.entries.get(o['base']);self.selection_text.set((e.name or e.edid if e else 'Object')+(' · editable' if o['movable'] else ' · protected original'))
        if len(self.selection_keys())>1:self.selection_text.set(f'{len(self.group_refs)} objects selected'+(' · group editable' if self.editable_selection() else ' · contains protected/disabled references'))
        self.note.set('Group transforms use the shared pivot; select one for exact coordinates.' if len(self.group_refs)>1 else 'Use Move, Rotate, Scale or exact coordinates.' if o['movable'] else 'This reference is protected because its original data cannot be safely overridden.')
        self.refresh_fields();self.schedule()
        if hasattr(self,'placed_objects'):self.refresh_list()
    def focus(self):
        o=self.transform_anchor()
        if o:self.camera.x,self.camera.y,self.camera.z=o['x'],o['y'],o['offset'];self.camera.extent=1200;self.camera.zoom=1;self.camera_changed()
    def focus_arrival(self):
        p=self.route.manager.arrival_position()
        if p is None:
            self.note.set('No connected arrival in this location. Use Travel & connections to create one.');return
        self.camera.x,self.camera.y,self.camera.z=p[:3];self.camera.extent=1200;self.camera.zoom=1;self.camera_changed();self.canvas.focus_set()
    def click(self,e):
        self.camera_keys.cancel_coast()
        self.commit_fields();self.canvas.focus_set()
        if self.busy() or self.fields_dirty:return 'break'
        if self.tool.get() in ('Select','Move','Rotate','Scale') and getattr(e,'state',0)&4:
            if self.timer is not None:self.draw()
            hit=self.pick_reference(e)
            if hit and hit['ref']!=-999:
                k=hit['ref'];keys=self.selection_keys();self.select_many(tuple(i for i in keys if i!=k) if k in keys else (*keys,k),k)
            return 'break'
        if self.app.geck_enabled.get() and self.camera_held.intersection({'space','shift','v'}):
            self.gesture_button=1;self.camera_pointer=(e.x,e.y);self.clear_ghost();return 'break'
        if self.app.locations.npcs.click(e,self,original=True):return 'break'
        if self.app.geck_enabled.get() and self.tool.get()=='Select' and not (getattr(e,'state',0)&5):
            if self.timer is not None:self.draw()
            hit=self.pick_reference(e)
            if not hit or hit['ref'] not in self.selection_keys():self.select_object(hit)
            if hit and self.target() and hit['movable'] and not hit.get('disabled'):self.begin_geck(e,'move')
            return 'break'
        if self.tool.get()=='Place':return self.place(e)
        if len(self.selection_keys())>1 and self.tool.get() in ('Move','Rotate','Scale'):
            from mesh_view import segment_distance,MOVE_HANDLE_HIT
            if self.timer is not None:self.draw()
            anchor=self.transform_anchor();x,y,_=self.camera.project(anchor['x'],anchor['y'],anchor['offset']);mode=self.tool.get();forced=None
            if mode=='Move':
                for key,(a,b,vec,col) in self.handles.items():
                    if math.hypot(e.x-a[0],e.y-a[1])>9 and segment_distance(e.x,e.y,a,b)<MOVE_HANDLE_HIT:forced=(key.lower(),False);break
                on_handle=forced is not None or math.hypot(e.x-x,e.y-y)<12
            else:on_handle=math.hypot(e.x-x,e.y-y)<45;forced=(self.axis.get().lower(),False) if mode=='Rotate' else (None,True)
            hit=None if on_handle else self.pick_reference(e)
            if on_handle or hit and hit['ref'] in self.selection_keys():
                self.begin_geck(e,'rotate' if mode=='Rotate' else 'move',forced=forced,button=1);return 'break'
            self.select_object(hit)
        if self.tool.get()=='Scale':
            o=self.target()
            if o and o['movable']:
                x,y,_=self.camera.project(o['x'],o['y'],o['offset'])
                if math.hypot(e.x-x,e.y-y)<45:self.object_drag=('Scale',e.x,e.y,dict(o),None);return
        super().click(e)
        if self.tool.get() in ('Rotate','Scale') and not self.object_drag and self.target() and self.target()['movable']:
            o=self.target();x,y,_=self.camera.project(o['x'],o['y'],o['offset'])
            if math.hypot(e.x-x,e.y-y)<45:self.object_drag=(self.tool.get(),e.x,e.y,dict(o),None)
        if self.object_drag and not (self.target() and self.target()['movable']):self.object_drag=None
    def begin_geck(self,e,kind,forced=None,button=None):
        o=self.target()
        if not o or not self.editable_selection() or self.busy():return False
        self.clear_ghost();self.object_drag=('geck',dict(kind=kind,start=(e.x,e.y),old=dict(self.transform_anchor()),ref=o['ref'],mode=None,started=False,group=[dict(v) for v in self.selected_items()],forced=forced,button=button or (3 if kind=='rotate' else 1)));return True
    def right_press(self,e):
        self.camera_keys.cancel_coast()
        from world_asset_edit import start_right
        start_right(self,e)
        if self.camera_held.intersection({"space","shift","v","x","y","z"}) or self.busy() or self.fields_dirty:self._asset_right=None
        self.commit_fields();self.canvas.focus_set()
        if self.busy() or self.fields_dirty:return 'break'
        if self.app.geck_enabled.get() and self.tool.get() in ('Select','Move','Rotate','Scale') and not self.camera_held.intersection({'space','shift','v'}) and self.begin_geck(e,'rotate'):return 'break'
        self.start_drag(e,'orbit');return 'break'
    def right_move(self,e):
        from world_asset_edit import move_right
        if move_right(self,e):return "break"
        if self.object_drag and self.object_drag[0]=='geck' and self.object_drag[1]['button']==3:self.drag_object(e)
        elif self.drag and self.drag[0]=='orbit':self.move(e)
        return 'break'
    def right_release(self,e):
        from world_asset_edit import end_right,menu
        click=end_right(self,e)
        if self.object_drag and self.object_drag[0]=='geck' and self.object_drag[1]['button']==3:self.release_object(e)
        elif self.drag:self.end_camera(e)
        if click and not self.busy() and not self.fields_dirty:
            if self.timer is not None:self.draw()
            o=self.pick_reference(e)
            if o and o.get('ref',-999)!=-999:
                self.select_object(o)
                from world_asset_edit import original_placement_key,placement
                key=original_placement_key(self,o)
                menu(self,e,o['base'],key,placement(self.app.world,key) if key else o)
        return 'break'
    def left_move(self,e):
        if self.gesture_button==1:
            from scene_camera_gestures import geck_step
            previous=self.camera_pointer;self.camera_pointer=(e.x,e.y)
            if geck_step(self.camera,self.camera_held,previous,e,2048 if self.original_exterior_shell else 128):
                if self.original_exterior_shell and self.camera.pitch!=90:self.view_mode.set('3D terrain')
                self.schedule()
        elif not (self.object_drag and self.object_drag[0]=='geck' and self.object_drag[1]['button']==3):self.drag_object(e)
        return 'break'
    def left_release(self,e):
        if self.gesture_button==1:self.gesture_button=None;self.hover(e)
        elif self.object_drag and not (self.object_drag[0]=='geck' and self.object_drag[1]['button']==3):self.release_object(e)
        return 'break'
    def geck_transform(self,e,g):
        from object_gestures import transform_values,gesture_mode
        o=self.target()
        if not o or not o['movable'] or o['ref']!=g['ref']:return
        alt=self.alt_held or alt_pressed(getattr(e,'state',0));mode=gesture_mode(g['kind'],self.camera_held,alt)
        if g['forced'] is not None:mode=(*g['forced'],alt)
        items=self.selected_items()
        if [v['ref'] for v in items]!=[v['ref'] for v in g['group']] or not self.editable_selection():return
        dx=e.x-g['start'][0];dy=e.y-g['start'][1]
        if not g['started'] and math.hypot(dx,dy)<3:return
        if g['started'] and g['mode']!=mode:
            g.update(start=(e.x,e.y),old=dict(self.transform_anchor()),group=[dict(v) for v in items],mode=mode);return
        g['mode']=mode
        values=transform_values(self.camera,g['old'],dx,dy,g['kind'],mode,self.grid_step_value(),self.app.snap_step(self.angle_size) if self.angle_snap.get() else 0,max_scale=100)
        if not values:return
        self.snap_hint=None
        if len(items)>1:
            from object_gestures import absolute_group_values
            new=absolute_group_values(g['group'],g['old'],values)
            if any(not all(math.isfinite(v[k]) and abs(v[k])<1e8 for k in KEYS) or not .01<=v['scale']<=100 or self.mojave is not None and (math.floor(v['x']/4096),math.floor(v['y']/4096))!=self.mojave for v in new):
                self.note.set('Group transform would exceed editable cell or scale limits.');return
            for v,n in zip(items,new):v.update(n)
            g['started']=True;self.refresh_fields();self.schedule();return
        if g['kind']=='move' and not mode[1] and not alt and self.edge_snap is not None and self.edge_snap.get() and mode[0]!='z':
            raw=transform_values(self.camera,g['old'],dx,dy,g['kind'],mode,0,0,max_scale=100);axis_lock='xy'.index(mode[0]) if mode[0] in ('x','y') else None
            x,y,target=self.resolve_snap(o,raw.get('x',o['x']),raw.get('y',o['y']),axis_lock);self.set_snap_hint(o,x,y,target)
            if axis_lock!=1:values['x']=x
            if axis_lock!=0:values['y']=y
        if self.mojave is not None and (math.floor(values.get('x',o['x'])/4096),math.floor(values.get('y',o['y'])/4096))!=self.mojave:
            self.note.set('Keep scenery inside the selected exterior cell.');return
        g['started']=True;self.update_target(values)
    def update_target(self,values):
        o=self.target()
        if not o or not o['movable']:self.refresh_fields();return
        if not all(math.isfinite(v) and abs(v)<1e8 for v in values.values()) or not .01<=values.get('scale',o['scale'])<=100:self.note.set('Invalid transform (scale must be 0.01–100).');self.refresh_fields();return
        o.update(values);self.refresh_fields();self.schedule()
        if not self.object_drag:self.persist()
    def drag_object(self,e):
        if not self.object_drag or self.object_drag[0]=='scrub':return
        if self.object_drag[0]=='geck':return self.geck_transform(e,self.object_drag[1])
        key,x,y,o,vec=self.object_drag
        if key=='Scale':self.update_target({'scale':max(.01,min(100,o['scale']*math.exp(max(-5,min(5,((e.x-x)-(e.y-y))/100)))))});return
        if key=='Rotate':
            axis={'X':'angle_x','Y':'angle_y','Z':'angle'}[self.axis.get()];a=(o.get(axis,0)+(e.x-x)*.7)%360
            if self.angle_snap.get() and not (self.alt_held or alt_pressed(getattr(e,'state',0))):a=snapped(a,self.app.snap_step(self.angle_size))%360
            self.update_target({axis:a});return
        super().drag_object(e)
        t=self.target();self.snap_hint=None
        if t and not (self.alt_held or alt_pressed(getattr(e,'state',0))):
            if key=='Z':t['offset']=snapped(t['offset'],self.grid_step_value())
            elif key in ('X','Y','XY'):
                t['x'],t['y'],target=self.resolve_snap(t,t['x'],t['y'],'XY'.index(key) if key!='XY' else None);self.set_snap_hint(t,t['x'],t['y'],target)
            self.refresh_fields();self.schedule()
    def scrub_start(self,e,key):
        self.commit_fields();o=self.target()
        if self.fields_dirty or not o or not o['movable'] or len(self.selection_keys())>1 or self.object_drag or self.drag:return 'break'
        self.object_drag=('scrub',key,e.x_root,dict(o));return 'break'
    def scrub_move(self,e):
        if not self.object_drag or self.object_drag[0]!='scrub':return
        from placement import scrub_value
        _,key,start,old=self.object_drag;value=scrub_value(key,old.get(key,0),e.x_root-start,e.state,self.camera.extent,unbounded=True) if e.x_root!=start else old.get(key,0)
        self.update_target({key:value});return 'break'
    def scrub_end(self,e=None):
        if self.object_drag and self.object_drag[0]=='scrub':self.release_object();return 'break'
    def release_object(self,e=None):
        self.snap_hint=None;self.schedule()
        if self.object_drag:
            drag=self.object_drag;self.object_drag=None
            if drag[0]=='geck' and len(drag[1]['group'])>1:
                if drag[1]['started']:self.persist_group()
            elif drag[0]!='geck' or drag[1]['started']:self.persist()
    def rotate_placement(self,delta):
        if self.tool.get()=='Place':rotate_preview(self,delta or 15,self.axis.get());self.refresh_ghost();self.canvas.focus_set()
    def placement_candidate(self,x,y,z,alt=False):
        if not self.asset:return None
        o=dict(base=self.asset.id,x=x,y=y,offset=z+(128. if self.asset.typ=='LIGH' else 0.),angle=self.placement_angle,angle_x=0.,angle_y=0.,scale=1.,disabled=False);o.update(preview_shape(self,self.asset.id))
        self.snap_hint=None
        if not alt:
            if getattr(self,"reference_group",None):x,y=snapped(x,self.grid_step_value()),snapped(y,self.grid_step_value())
            else:x,y,target=self.resolve_snap(o,x,y);self.set_snap_hint(o,x,y,target)
        if self.mojave is not None and (math.floor(x/4096),math.floor(y/4096))!=self.mojave:self.snap_hint=None;return None
        return dict(o,x=x,y=y)
    def pick_placement(self,x,y,alt=False):
        if self.mode.get()=='Surface':
            geometry=[(m,o) for m,o in self.geometry_faces if not o.get('disabled')]
            if self.terrain and not any(o['ref']==-999 for _,o in geometry):geometry.append(self.terrain)
            pos=surface_position(self.camera,x,y,((m,world_vertices(m,o,o['offset'])) for m,o in geometry),self.cut_z())
        else:pos=plane_position(self.camera,x,y,float(self.plane.get()))
        if pos is None or not all(map(math.isfinite,pos)):return None
        return self.placement_candidate(*pos,alt=alt)
    def place(self,e,landing=False):
        if self.asset is None:self.note.set('Select an asset from the library first.');return
        if self.timer is not None:self.draw()
        try:
            candidate=self.pick_placement(e.x,e.y,self.alt_held or alt_pressed(getattr(e,'state',0)))
            if candidate is None:self.note.set('No valid surface or position inside the editable cell.');return
            if getattr(self,"reference_group",None):
                from reference_scene import place_group
                place_group(self,candidate,"original")
            else:self.commit_placement(candidate,repeat=True)
            self.refresh_ghost()
        except (ValueError,OverflowError) as exc:self.note.set(str(exc))
    def add_at(self,x,y,z):
        candidate=self.placement_candidate(x,y,z)
        if candidate is None:raise ValueError('Choose a supported game asset and position inside the editable cell.')
        return self.commit_placement(candidate)
    def commit_placement(self,o,repeat=False):
        if not allowed_base(self.app.game_master,o['base']):raise ValueError('Choose a supported game asset.')
        position(self.app.game_master,self.cell_id,o);k=allocate(self.app.world);table=deepcopy(self.area().get('objects',{}));table[k]=o
        asset=self.asset;angle=self.placement_angle;tilt=getattr(self,'placement_tilt',(0.,0.));self.ghost=None;self.commit('Place original-location object',objects=table,next_object=int(k)+1);self.sync_from_project();self.select_object(next(r for r in self.refs if r['ref']==-int(k)));self.record_used(asset)
        if repeat:
            self.asset=asset;self.placement_angle=angle;self.placement_tilt=tilt;self.note.set('Click to place again · R / Shift+R rotate · Alt bypass snap · Esc cancel')
        else:self.tool.set('Move')
        return k
    def remove(self):
        o=self.target()
        if not o or not o['movable'] or self.busy():return
        if len(self.selection_keys())>1:
            if not self.editable_selection():return
            if not messagebox.askyesno('Remove objects','Remove added objects and disable editable originals in this selection?',parent=self):return
            objects=deepcopy(self.area().get('objects',{}));overrides=deepcopy(self.area().get('overrides',{}))
            for v in self.selected_items():
                if v['ref']<0:objects.pop(str(-v['ref']),None)
                else:overrides[str(v['ref'])]=dict({k:v[k] for k in KEYS},disabled=True)
            try:self.commit('Remove original-location group',objects=objects,overrides=overrides);self.select_many(());self.sync_from_project()
            except ValueError as exc:self.note.set(str(exc))
            return
        if not messagebox.askyesno('Remove object','Remove this project object?' if o['ref']<0 else 'Disable this original object in the exported mod?',parent=self):return
        if o['ref']<0:
            t=deepcopy(self.area().get('objects',{}));t.pop(str(-o['ref']),None)
            try:self.commit('Remove placed object',objects=t);self.selected=None;self.sync_from_project()
            except ValueError as exc:self.note.set(str(exc))
        else:self.update_target({'disabled':True})
    def restore(self):
        o=self.target()
        if o and len(self.selection_keys())==1 and o['ref']>0 and str(o['ref']) in self.area().get('overrides',{}):
            t=deepcopy(self.area()['overrides']);t.pop(str(o['ref']));self.commit('Restore original object',overrides=t);self.sync_from_project()
    def placed_visual(self):
        from asset_visuals import open_selection_visual,entry_for
        return open_selection_visual(self,self.app,lambda:entry_for(self.app,self.target()['base']) if self.target() else None)
    def duplicate(self):
        o=self.target()
        if not o or not o['movable'] or o.get('disabled') or self.busy():return
        if not self.editable_selection():return
        items=self.selected_items();delta=self.grid_step_value() or 128
        if self.mojave is not None and max(v['x'] for v in items)+delta>=(self.mojave[0]+1)*4096:delta=-delta
        try:self.add_copies(1,delta,0,0)
        except ValueError as exc:self.note.set(str(exc))
    def refresh_list(self):
        if not hasattr(self,'placed_objects'):return
        rows=[];overrides=self.area().get('overrides',{})
        for o in self.refs:
            if o['ref']==-999:continue
            e=self.app.game_master.entries.get(o['base']);name=(e.name or e.edid) if e else 'Object';status='Added' if o['ref']<0 else 'Disabled' if o.get('disabled') else 'Modified' if str(o['ref']) in overrides else 'Original' if o['movable'] else 'Protected'
            rows.append((o['ref'],f'{name} | {status} | {abs(o["ref"]):08X}'))
        self.placed_objects.replace(rows,self.selection_keys(),self.selected)
        o=self.target()
        multi=len(self.selection_keys())>1;editable=self.editable_selection()
        self.placed_objects.action_state(focus=bool(o),preview=bool(o) and not multi,duplicate=editable,delete=editable)
        self.floor_button.state(['!disabled'] if editable and not multi else ['disabled'])
        for name in ('array_button','capture_button'):
            if hasattr(self,name):getattr(self,name).state(['!disabled'] if editable else ['disabled'])
        from selection_copy_ui import refresh
        refresh(self)
        from ftt.construction.construction_tools_ui import refresh as refresh_precision
        refresh_precision(self)
    def list_select(self,e=None):
        sel=self.placed_objects.selection()
        if tuple(sel)!=self.selection_keys():self.select_many(sel,self.placed_objects.active())
    def button(self,*args,**kwargs):return self.app.button(*args,**kwargs)
    def refresh_assets(self):self.search_reset()
    def turn_page(self,d):self.change_page(d)
    def place_mode(self):self.place_selected()
    def refresh_catalog(self):
        # Refresh in-place after creating/removing a variant, without losing the camera.
        previous=self.asset.id if self.asset else None
        from world_records import is_custom
        self.local_meshes={k:v for k,v in self.local_meshes.items() if not is_custom(k)}
        if self.interior_library:
            from interior_assets import InteriorCatalog
            self.catalog=InteriorCatalog.cached(self.app.game_master)
        else:self.catalog=Catalog(self.app.game_master)
        self.reference_group=None;self.reference_prefab=None;self.clear_ghost();self.tool.set('Select')
        self.search_reset()
        if previous is not None:self.select_by_id(previous)
        self.sync_from_project()
    def search_reset(self):
        self.page=0
        if self.interior_library:results=self.catalog.search(self.query.get(),self.category.get(),self.favorites,self.recent,self.show_helpers.get())
        else:results=self.catalog.search(self.query.get(),self.category.get(),self.show_helpers.get(),self.favorites,self.app.recent)
        self.results=[e for e in results if allowed_base(self.app.game_master,e.id)];self.render_page()
        if self.gallery and self.gallery.winfo_exists():self.gallery.refresh()
    def change_page(self,d):self.page=max(0,min(max(0,(len(self.results)-1)//PAGE_SIZE),self.page+d));self.render_page()
    def render_page(self):
        self.assets.delete(0,'end');self.page_assets=self.results[self.page*PAGE_SIZE:(self.page+1)*PAGE_SIZE]
        for e in self.page_assets:self.assets.insert('end',('★ ' if self.interior_library and e.id in self.favorites else '')+(e.label() if self.interior_library else e.name+' — '+e.edid if e.name else e.edid))
        total=len(self.results);pages=max(1,(total+PAGE_SIZE-1)//PAGE_SIZE)
        if self.interior_library:
            from world_library_ui import update_interior_pages
            update_interior_pages(self,total,pages)
        else:
            self.count.set(f'{total:,} assets' if total else 'No matching assets.');self.page_label.configure(text=f'{self.page+1} / {pages}' if total else '');self.prev_page.state(['!disabled'] if self.page>0 else ['disabled']);self.next_page.state(['!disabled'] if self.page+1<pages else ['disabled'])
        self.asset=None;self.ghost=None;self.asset_selected(follow=False)
    def select_asset(self,e=None,follow=True):self.asset_selected(e,follow)
    def asset_selected(self,e=None,follow=True):
        previous=self.asset;sel=self.assets.curselection();self.asset=self.page_assets[sel[0]] if sel and sel[0]<len(self.page_assets) else None;a=self.asset
        if previous is not a:reset_rotation(self)
        for b in (self.place_button,self.favorite_button):b.state(['!disabled'] if a else ['disabled'])
        favorite=bool(a and a.id in self.favorites)
        self.favorite_button.configure(text='Remove from favorites' if favorite else 'Add to favorites')
        self.asset_detail.set(f'{a.edid} [{a.typ} {a.id:08X}]\n{a.model}' if a else 'Select an asset to see its details')
        self.preview_link.select(a,self.preview);self.clear_ghost()
        if follow and self.gallery and self.gallery.winfo_exists():self.gallery.follow_asset(a)
    def asset_context(self,e):
        if not self.assets.size():return
        i=self.assets.nearest(e.y);self.assets.selection_clear(0,'end');self.assets.selection_set(i);self.asset_selected()
        if not self.asset:return
        m=tk.Menu(self,tearoff=False);m.add_command(label='Remove from favorites' if self.asset.id in self.favorites else 'Add to favorites',command=self.toggle_favorite);m.add_command(label='Open 3D preview',command=self.large_preview);m.add_command(label='Place selected',command=self.place_selected);m.add_command(label='Open in Asset Studio…',command=lambda:__import__('world_asset_edit').open_asset(self.app,self.asset.id))
        try:m.tk_popup(e.x_root,e.y_root)
        finally:m.grab_release();m.destroy()
    def persist_library(self):
        if self.interior_library:
            from preferences import update_settings
            try:update_settings(self.app.preferences_path,interior_favorites=self.favorites,interior_recent=self.recent)
            except OSError as exc:self.note.set(str(exc))
        else:self.app.persist_asset_lists()
    def record_used(self,a):
        if self.interior_library:
            self.recent=([a.id]+[v for v in self.recent if v!=a.id])[:100];self.persist_library()
        else:self.app.record_used(a)
        if self.category.get()=='Recently used':self.search_reset()
    def select_by_id(self,base):
        i=next((i for i,e in enumerate(self.results) if e.id==base),None)
        if i is None:return False
        self.page=i//PAGE_SIZE;self.render_page();self.assets.selection_set(i%PAGE_SIZE);self.assets.see(i%PAGE_SIZE);self.asset_selected();return True
    def place_selected(self):
        self.reference_group=None;self.reference_prefab=None
        self.reference_shape=None
        if self.asset:
            reset_rotation(self);self.alt_held=False;self.placement_alt=False;self.clear_ghost();self.tool.set('Place');self.note.set('Click to place '+(self.asset.name or self.asset.edid)+' · R / Shift+R rotate · Alt bypass snap · Esc cancel');self.canvas.focus_set();self.schedule()
        else:self.tool.set('Select');self.right_tabs.select(0);self.note.set('Select an asset from the library first.');self.schedule()
    def toggle_favorite(self):
        if not self.asset:return
        n=self.asset.id
        if n in self.favorites:self.favorites.remove(n)
        else:self.favorites.append(n)
        self.persist_library()
        if self.category.get()=='Favorites':self.search_reset()
        else:self.asset_selected()
    def large_preview(self):return self.preview_link.open(self.asset)
    def open_gallery(self):
        from interior_gallery import InteriorGallery,InteriorGalleryHost
        from gallery import Gallery
        if self.gallery and self.gallery.winfo_exists():self.gallery.lift();return
        host=InteriorGalleryHost(self);host.gallery_categories=self.categories;host.gallery_title='Original location asset gallery';host.gallery_place_label='Place in location'
        self.gallery=InteriorGallery.__new__(InteriorGallery);self.gallery.editor=self;Gallery.__init__(self.gallery,host,parent=self)
    def hover(self,e):
        from scene_camera_gestures import geck_step
        previous=self.camera_pointer;self.camera_pointer=(e.x,e.y)
        if self.app.geck_enabled.get() and not (self.drag or self.object_drag) and geck_step(self.camera,self.camera_held,previous,e,2048 if self.original_exterior_shell else 128):
            if self.original_exterior_shell and self.camera.pitch!=90:self.view_mode.set('3D terrain')
            self.clear_ghost();self.schedule();return
        if self.tool.get()!='Place' or not self.asset or self.busy():return
        self.hover_point=(e.x,e.y);self.placement_alt=alt_pressed(getattr(e,'state',0)) or self.alt_held
        if self.hover_job is None:self.hover_job=self.after(65,self.update_ghost)
    def clear_ghost(self,e=None):
        if self.hover_job is not None:self.after_cancel(self.hover_job);self.hover_job=None
        self.hover_point=None
        if self.ghost or self.snap_hint:self.ghost=None;self.snap_hint=None;self.schedule()
    def refresh_ghost(self):
        if self.hover_job is not None:self.after_cancel(self.hover_job);self.hover_job=None
        self.update_ghost()
    def update_ghost(self):
        self.hover_job=None;old=self.ghost;old_hint=self.snap_hint;self.ghost=None;self.snap_hint=None
        if self.hover_point is not None and self.tool.get()=='Place' and self.asset and not self.busy():
            try:self.ghost=self.pick_placement(*self.hover_point,self.placement_alt)
            except (ValueError,OverflowError):pass
        if old!=self.ghost or old_hint!=self.snap_hint:self.schedule()
    def draw_ghost_gl(self,renderer):
        if self.ghost and self.tool.get()=='Place' and not (getattr(self,'reference_prefab',None) and getattr(self,'reference_group',None)):
            from placement import ghost_gl
            ghost_gl(renderer,self.mesh(self.ghost['base'],True),self.ghost,self.ghost['offset'])
    def pick_gate_marker(self,e=None):
        for item in self.canvas.find_withtag('current'):
            for tag in self.canvas.gettags(item):
                if tag.startswith('original-gate:'):
                    _,slot,gate=tag.split(':');self.route.manager.select_gate(int(slot),int(gate));return 'break'
    def draw_scene_overlays(self,rendered):
        if self.ghost and self.tool.get()=='Place' and not (getattr(self,'reference_prefab',None) and getattr(self,'reference_group',None)):
            from placement import ghost_overlay
            ghost_overlay(self.canvas,self.camera,self.mesh(self.ghost['base'],True),self.ghost,self.ghost['offset'],software=not rendered)
        from reference_scene import group_overlay
        group_overlay(self,self.ghost,"original")
        self.draw_snap_hint()
        from lighting import sources,marker
        selected=set(self.selection_keys())
        if self.light_preview.get():
            for o,l,p in sources(self.app.game_master,(o for o in self.refs if not o['disabled']),lambda o:o['offset']):marker(self.canvas,self.camera,o,l,p,selected=o['ref'] in selected)
        if len(self.selection_keys())>1:
            for o in self.selected_items():
                x,y,_=self.camera.project(o['x'],o['y'],o['offset']);self.canvas.create_oval(x-7,y-7,x+7,y+7,outline='#ffcf80',width=2)
        if self.doors.get():
            from ftt.travel.map_markers import draw as draw_map_markers
            draw_map_markers(self.canvas,self.camera.project,self.app.world,cell=self.cell_id)
            from ftt.travel.original_travel import local_gates
            from ftt.travel.landing_visual import draw_marker
            from ftt.travel.arrival import vanilla_landing
            for slot,gate,name,q,_ in local_gates(self.app.world,self.app.game_master,self.cell_id):
                if q['z']>self.cut_z():continue
                x,y,_=self.camera.project(q['x'],q['y'],q['z']);tag=('original-gate',f'original-gate:{slot}:{gate}')
                self.canvas.create_rectangle(x-7,y-7,x+7,y+7,outline='#e8c081',width=2,tags=tag)
                self.canvas.create_text(x+10,y-9,text=f'{name} · Entrance {gate+1}',anchor='sw',fill='#e8c081',tags=tag)
                draw_marker(self.canvas,self.camera.project,tuple(q[k] for k in ('x','y','z')),vanilla_landing(q),tag=tag,label='Player lands here')
            for o in self.refs:
                e=self.app.game_master.entries.get(o['base'])
                from ftt.travel.door_network import is_travel_door
                if not is_travel_door(e) or o['disabled'] or o['offset']>self.cut_z():continue
                x,y,_=self.camera.project(o['x'],o['y'],o['offset']);self.canvas.create_rectangle(x-5,y-5,x+5,y+5,outline='#81d6a8',width=2)
        from ftt.construction.construction_tools_ui import overlay
        overlay(self)
    def draw(self):
        super().draw()
        if self.preview_link and self.winfo_ismapped():self.preview_link.show(self.preview,self.asset)
    def destroy(self):
        if self.hover_job is not None:self.after_cancel(self.hover_job);self.hover_job=None
        if self.preview_link:self.preview_link.close()
        if getattr(self,'gallery',None) and self.gallery.winfo_exists():self.gallery.destroy()
        super().destroy()
