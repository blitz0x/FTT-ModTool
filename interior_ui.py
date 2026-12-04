"""Separate indoor construction workspace; guide grid is never exported."""
import construction_layers as layers
from construction_layers_ui import open_layers
from ftt.construction.assembly_ui import LocationAssemblyUI
from ftt.construction.prefab_ui import LocationPrefabUI
from placement import reset_rotation,rotate_preview,preview_shape,rotation_label
from window_policy import EditorWindow
from hitch_monitor import timed
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox, simpledialog
import math,copy,sys
from core import BASE_TYPES
from interiors import new_cell,free_slot,MAX_OBJECTS,EXTENT,validate,extent,expand,MAX_EXTENT
from viewport import Camera
from interior_assets import INTERIOR_CATEGORIES,InteriorCatalog,interior_category
from ftt.construction.interior_floor import floor_alignment
from preferences import read_settings,update_settings
from mesh_view import Preview,projected_faces,world_vertices,axis_handles,axis_delta,segment_distance,draw_selection_bounds,draw_move_handle,MOVE_HANDLE_HIT
from preview_link import PreviewLink
from ftt.construction.construction import snapped,AXES
from placement import ghost_gl,ghost_overlay,scrub_value,BLUE,GREEN
from ftt.construction.interior_snap import GRID_STEPS,EDGE_STEPS,local_box,translated,snap_position,capture_distance
from ui_icons import icon
from hotkeys import dispatch_tool, tool_tip, show_reference, shortcut_modified, alt_pressed, install_viewport_focus
from camera_movement import CameraMovement
BG='#20262e'; FG='#d8e1e9'; ACC='#86c5e9'
class InteriorEditorBase(LocationAssemblyUI,LocationPrefabUI):
    assembly_original=False
    def build_editor(self,app,embedded=False):
        self.app=app;self.embedded=embedded;self.configure(bg=BG)
        if not embedded:
            self.title('Interior construction');self.geometry('1160x760');self.minsize(1000,650);self.protocol('WM_DELETE_WINDOW',self.close)
        self.ghost=None;self.ghost_target=None;self.ghost_pointer=None;self.placement_angle=0.;self.placement_alt=False;self.alt_held=False;self.closing=False;self.gallery=None;self.fullscreen=False;self.catalog=InteriorCatalog.cached(app.game_master);prefs=read_settings(app.preferences_path);self.favorites=app.read_ids(prefs.get('interior_favorites'));self.recent=app.read_ids(prefs.get('interior_recent'));self.show_helpers=tk.BooleanVar(self,value=False);self.cell_slot=None;self.obj_slot=None;self.group_slots=();self.group_cell=None;self.asset=None;self.results=[];self.drag=None;self.redraw_id=None;self.camera=Camera(x=4096,y=4096,z=0,extent=EXTENT,exaggeration=1,zoom=12);self.scene=[];self.proxies=[];self.photo=None;self.held=set();self.motion_pos=None
        self.light_preview=tk.BooleanVar(self,value=bool(prefs.get('interior_light_preview',True)));self.light_info=tk.StringVar(self,value='');self.grid_snap=tk.BooleanVar(self,value=bool(prefs.get('interior_grid_snap',app.grid_snap.get())));self.edge_snap=tk.BooleanVar(self,value=bool(prefs.get('interior_edge_snap',False)));self.grid_step=tk.StringVar(self,value=str(prefs.get('interior_grid_step',app.grid_step.get())));self.edge_step=tk.StringVar(self,value=str(prefs.get('interior_edge_step',32)));self.kit_fit=tk.BooleanVar(self,value=bool(prefs.get('interior_kit_fit',True)));self.snap_hint=None;self.snap_text=tk.StringVar(self,value='');self.query=tk.StringVar();self.category=tk.StringVar(value=prefs.get('interior_category') if prefs.get('interior_category') in INTERIOR_CATEGORIES else 'Floors');self.tool=tk.StringVar(value='Select');self.rotate_axis=tk.StringVar(value='Z');self.angle_snap=tk.BooleanVar(value=bool(prefs.get('interior_angle_snap',True)));self.angle_step=tk.StringVar(value=str(prefs.get('interior_angle_step',90)));self.handles={};self.plane=tk.StringVar(value='0');self.info=tk.StringVar(value='Create or select an interior.');self.vars={k:tk.StringVar() for k in ('x','y','offset','angle_x','angle_y','angle','scale')};self.cell_name=tk.StringVar();self.cell_edid=tk.StringVar();self.ambient=tk.StringVar();self.extent_label=tk.StringVar();self.page=0
        bar=ttk.Frame(self,padding=(8,5));bar.pack(fill='x')
        ttk.Label(bar,text='Interior',style='Section.TLabel').pack(side='left',padx=(0,6));self.cell_choice=ttk.Combobox(bar,state='readonly',width=28);self.cell_choice.pack(side='left',fill='x',expand=True);self.cell_choice.bind('<<ComboboxSelected>>',self.choose_cell)
        for text,fn,width in [('New location…',lambda:app.locations.new_location('Interior'),14),('Delete interior',self.delete_cell,14),('Exterior' if embedded else 'Close',lambda:app.locations.open((app.world.world_slot,-1)) if embedded else self.close(),9)]:app.button(bar,text,fn,width=width).pack(side='left',padx=2)
        self.full_button=app.button(bar,'Full screen (F11)',self.toggle_fullscreen,width=18);self.full_button.pack(side='right',padx=2);app.tooltips.attach(self.full_button,'Toggle full screen (F11); Escape returns to the normal window')
        if embedded:bar.pack_forget()  # The shared location tabs and F11 action own navigation.
        self.bind('<F11>',lambda e:self.focus_mode.toggle(e));self.bind('<F2>',lambda e:self.focus_mode.toggle_tools(e));self.bind('<Escape>',self.exit_fullscreen)
        from scene_toolbar import FlowBar, add_tool_groups, add_actions, build_view_controls, build_camera_controls, build_construction, add_edge_snap, build_cutaway_controls, add_pitch_control
        footer=ttk.Frame(self);footer.pack(side='bottom',fill='x')
        ttk.Label(footer,textvariable=self.snap_text,foreground=ACC,padding=5).pack(side='right')
        ttk.Label(footer,textvariable=self.info,foreground=ACC,padding=5).pack(side='left',fill='x',expand=True)
        body=ttk.Panedwindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=4,pady=(0,4))
        # Keep the asset library on the right, as in the exterior workspace.
        inspector=ttk.Frame(body);center=ttk.Frame(body);library=ttk.Frame(body,width=350,padding=4);library.pack_propagate(False)
        body.add(inspector,weight=0);body.add(center,weight=5);body.add(library,weight=0)
        from interior_library_ui import build_interior_library
        self.right_tabs=ttk.Notebook(library,style='World.TNotebook');self.right_tabs.pack(fill='both',expand=True)
        library_panel=ttk.Frame(self.right_tabs,padding=4);placed_panel=ttk.Frame(self.right_tabs,padding=4);self.right_tabs.add(library_panel,text='Asset library');self.right_tabs.add(placed_panel,text='Placed objects')
        build_interior_library(self,library_panel,app,INTERIOR_CATEGORIES)
        # Same measured wrapping layout as World Builder. Each small group is
        # a direct child, never redirected into a sibling row frame.
        self.edit_flow=FlowBar(center);self.edit_flow.pack(fill='x');modebar=self.edit_flow
        self.show_door_markers=tk.BooleanVar(self,value=True)
        self.show_navmesh=tk.BooleanVar(self,value=True);self._nav_overlay_cache=None;self._nav_brush=None;self.nav_brush_state=tk.IntVar(self,value=1);self.nav_regions=tk.BooleanVar(self,value=False)
        self.wire=tk.BooleanVar(self,value=False)
        self.visibility_buttons,_=build_view_controls(modebar,app,self.open_game_preview,[('Lighting',self.light_preview,self.toggle_lighting,'Preview placed lights.'),('Wireframe',self.wire,self.schedule,'Show mesh edges instead of shaded surfaces.'),('Doors',self.show_door_markers,self.schedule,'Show door and travel connection markers.')],lambda:self.history(False),lambda:self.history(True))
        add_pitch_control(modebar,app,lambda:self.camera,self.schedule)
        self.tool_buttons=add_tool_groups(self.edit_flow,app,self.tool,self.toolbar_tool_changed)
        self.edit_flow.break_before(self.tool_buttons['Select'].master,spacing=3)
        build_camera_controls(self.edit_flow,app,self.fit,self.focus_object,self.focus_arrival,self.top,self.connect_door,self.open_interior_navigation,new_row=True)
        build_construction(self.edit_flow,app,self.rotate_axis,self.grid_snap,self.grid_step,self.angle_snap,self.angle_step,self.schedule,lambda *_:None)
        add_edge_snap(self.edit_flow,app,self.edge_snap,self.edge_step,lambda *_:None)
        self.cut=tk.BooleanVar(self,value=False);self.cut_height=tk.StringVar(self,value='180')
        cutbar=build_cutaway_controls(self.edit_flow,app,self.cut,self.cut_height,self.schedule,self.change_cut)
        self.edit_flow.break_before(cutbar,min_width=800)
        from cutaway_slider import CutawaySlider,height_range,finite
        self.cut_slider=CutawaySlider(cutbar,self.cut_height,self.cut,lambda value:height_range((self.cell() or {}).get('objects',[]),value,finite(self.plane.get())),self.schedule,plane=self.plane);self.cut_slider.pack(side='left',padx=3)
        self.cut_height.trace_add('write',lambda *_:self.schedule())
        placebar=self.edit_flow.group()
        ttk.Label(placebar,text='Placement Z').pack(side='left',padx=(2,3));zentry=ttk.Entry(placebar,textvariable=self.plane,width=6);zentry.pack(side='left');app.tooltips.attach(zentry,'Vertical placement plane in game units.');self.plane.trace_add('write',lambda *_:(self.refresh_ghost(),self.schedule()));self.place_angle_label=tk.StringVar(value='0°');placebar=self.edit_flow.group();ttk.Label(placebar,textvariable=self.place_angle_label).pack(side='left',padx=3);ttk.Button(placebar,text='Rotate preview (R)',style='Compact.TButton',command=lambda:self.rotate_placement(self.rotation_step() or 15)).pack(side='left')
        extra=add_actions(self.edit_flow,app,[('Copy a layout…',self.open_starter_room)])
        nav_group=self.edit_flow.group();nav_toggle=ttk.Checkbutton(nav_group,text='Navmesh',variable=self.show_navmesh,command=self.schedule);nav_toggle.pack(side='left',padx=2)
        app.tooltips.attach(nav_toggle,'Show saved navigation triangles on the floor, including live paint previews.')
        self.edit_flow.scene_menu.add_checkbutton(label='Show navmesh on floor',variable=self.show_navmesh,command=self.schedule)
        self.edit_flow.scene_menu.add_command(label='Paint navmesh in 3D',command=self.enter_nav_paint)
        ttk.Button(nav_group,text='Paint navmesh',command=self.enter_nav_paint,style='Compact.TButton').pack(side='left',padx=2)
        self.edit_flow.bind('<Configure>',lambda e:self.edit_flow.visible(nav_group,e.width>=600),add='+')
        self.edit_flow.visible(nav_group,False)
        self.edit_flow.scene_menu.add_checkbutton(label='Smart room-kit fitting',variable=self.kit_fit)
        for var in (self.grid_snap,self.edge_snap,self.grid_step,self.edge_step,self.kit_fit):var.trace_add('write',self.snap_changed)
        self.tool.trace_add('write',self.tool_changed)
        for var in (self.angle_snap,self.angle_step):var.trace_add('write',self.save_angle_settings)
        self.nav_paint_bar=ttk.Frame(center);ttk.Label(self.nav_paint_bar,text='NAV PAINT').pack(side='left',padx=3)
        for value,label in ((1,'Walkable'),(0,'Blocked'),(2,'Preferred')):ttk.Radiobutton(self.nav_paint_bar,text=label,value=value,variable=self.nav_brush_state).pack(side='left',padx=2)
        ttk.Checkbutton(self.nav_paint_bar,text='Islands',variable=self.nav_regions,command=self.schedule).pack(side='left',padx=2)
        ttk.Button(self.nav_paint_bar,text='Done',command=lambda:self.tool.set('Select')).pack(side='right',padx=2)
        self.canvas=tk.Canvas(center,bg='#10151b',highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.schedule());self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<Double-Button-1>',self.door_double_click);self.canvas.bind('<B1-Motion>',self.move);self.canvas.bind('<ButtonRelease-1>',self.release)
        for b,mode in [(2,'pan')]:
            self.canvas.bind(f'<Button-{b}>',lambda e,m=mode:self.start_camera(e,m));self.canvas.bind(f'<B{b}-Motion>',self.camera_move);self.canvas.bind(f'<ButtonRelease-{b}>',lambda e:setattr(self,'drag',None) if not self._nav_brush else 'break')
        self.canvas.bind('<Button-3>',self.right_press);self.canvas.bind('<B3-Motion>',self.right_move);self.canvas.bind('<ButtonRelease-3>',self.right_release)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.canvas.bind(seq,self.zoom)
        for seq,fn in [('<Control-z>',lambda:self.history(False)),('<Control-y>',lambda:self.history(True)),('<Control-Shift-Z>',lambda:self.history(True)),('<Control-q>',self.toggle_angle_shortcut),('<Delete>',self.delete_object),('<Control-d>',self.duplicate)]:self.canvas.bind(seq,lambda e,f=fn:(f(),'break')[1])
        self.camera_keys=CameraMovement(self.canvas,lambda:self.camera,lambda:not self.closing,lambda:bool(self._nav_brush or (self.drag and self.drag[0] not in ('orbit','pan','geck_camera'))),self.keyboard_camera_changed,lambda:self.app.camera_speed('interior'),lambda:self.app.camera_boost,lambda:self.app.camera_smoothing)
        install_viewport_focus(self.canvas);self.canvas.bind('<KeyPress>',self.key_down);self.canvas.bind('<KeyRelease>',self.key_up);self.canvas.bind('<FocusOut>',lambda e:self.clear_keys());self.canvas.bind('<Motion>',self.geck_motion);self.canvas.bind('<Motion>',self.hover_snap,add='+');self.canvas.bind('<Leave>',lambda e:self.clear_ghost())
        from world_inspector_ui import InspectorTabs
        self.inspector=InspectorTabs(inspector);self.inspector.pack(fill='both',expand=True);cell_panel=self.inspector.location_content;objects_panel=self.inspector.content
        ttk.Label(cell_panel,text='Location settings',style='Section.TLabel').pack(anchor='w')
        for label,var in [('Display name',self.cell_name),('Editor ID',self.cell_edid),('Ambient (0–255)',self.ambient)]:ttk.Label(cell_panel,text=label).pack(anchor='w');ttk.Entry(cell_panel,textvariable=var,width=24).pack(fill='x')
        app.button(cell_panel,'Apply cell properties',self.cell_properties).pack(fill='x',pady=4)
        ttk.Label(cell_panel,textvariable=self.extent_label,style='Hint.TLabel',wraplength=190).pack(anchor='w',pady=(6,2))
        app.button(cell_panel,'Expand construction area…',self.expand_area).pack(fill='x',pady=3)
        app.button(cell_panel,'Construction layers…',lambda:open_layers(self,True)).pack(fill='x',pady=3)
        app.button(cell_panel,'Environment records…',lambda:__import__('ftt.projects.project_record_ui', fromlist=["*"]).open_environment(app,self.cell_slot) if self.cell() else None).pack(fill='x',pady=4)
        app.button(cell_panel,'Copy teleport command',self.copy_coc).pack(fill='x',pady=3)
        if embedded:app.button(cell_panel,'Delete interior',self.delete_cell).pack(fill='x',pady=3)
        ttk.Label(cell_panel,text='Use the Arrival tool to place the player spawn point. Build floors beneath it.',style='Hint.TLabel',wraplength=190).pack(anchor='w',pady=6)
        from placed_objects_ui import PlacedObjects,object_actions,selection_actions
        self.placed_objects=PlacedObjects(placed_panel,app,self.select_object,self.focus_object,multiple=True);self.objects=self.placed_objects.list
        from world_asset_edit import list_context
        self.objects.bind('<Button-3>',lambda e:list_context(self,e,'interior'))
        self.object_actions=object_actions(placed_panel,app,self.focus_object,self.placed_visual,self.duplicate,self.delete_object)
        self.selection_bar=selection_actions(placed_panel,app,self.all_objects,self.clear_selection)
        self.placed_objects.bind_actions(self.object_actions,self.selection_bar,busy=lambda:bool(self.drag))
        from hotkeys import bind_scene_history
        for widget in (self.canvas,self.objects):bind_scene_history(widget,lambda:self.history(False),lambda:self.history(True))
        self.objects.bind('<Control-a>',self.all_objects)
        from transform_fields_ui import build_transform_inspector
        self.transform_fields,self.transform_apply=build_transform_inspector(self,objects_panel,app,self.vars,self.apply_transform)
        ttk.Label(objects_panel,textvariable=self.light_info,wraplength=190,foreground=ACC).pack(anchor='w')
        kit_toggle=ttk.Checkbutton(objects_panel,text='Smart room-kit fitting',variable=self.kit_fit);kit_toggle.pack(anchor='w');app.tooltips.attach(kit_toggle,'Align nearby structural pieces and floor heights while placing. Hold Alt to bypass.')
        self.floor_button=app.button(objects_panel,'Snap to floor',self.snap_floor);self.floor_button.pack(fill='x',pady=1)
        app.tooltips.attach(self.floor_button,'Adjust Z to rest the selected mesh on an overlapping floor. Uses visible mesh surfaces; warns about possible bounds overlap. Undoable.')
        self.door_actions={}
        for text,fn in [('Travel & connections',self.connect_door),('Open linked location',lambda:app.locations.follow_selected()),('Remove door link',self.unlink)]:
            b=app.button(objects_panel,text,fn);b.pack(fill='x',pady=1);self.door_actions[text]=b
        from selection_copy_ui import build as build_place_copy
        self.place_copy_button=build_place_copy(self,objects_panel)
        self.build_assembly_controls(objects_panel)
        self.inspector.bind_children()
        from original_focus import LocationFocus
        self.focus_mode=LocationFocus(app,self,self,embedded=embedded,paned=True)
        self.query.trace_add('write',lambda *_:self.search_reset());self.category.trace_add('write',lambda *_:self.category_changed());self.search_reset();self.refresh();self.fit();
        if not embedded:self.maximize()
        self.canvas.focus_set()
        from window_policy import refresh_on_focus
        refresh_on_focus(self,app,self.reconcile_workspace)
    def enter_nav_paint(self):
        if self.drag:return
        c=self.cell()
        if not c:return
        from ftt.navigation.interior_navigation import signature
        if not c.get('navigation') or c['navigation']['source']!=signature(c):
            self.open_interior_navigation();return
        self.show_navmesh.set(True);self.cut.set(True);self.select_many(());self.refresh();self.tool.set('NavPaint');self.canvas.focus_set()
        self.info.set('Paint navmesh: drag across floor triangles; Esc cancels. Foremost nav surface is selected through props.')
    def toolbar_tool_changed(self):
        if self.tool.get()=='Place':self.activate_tool_hotkey('Place')
        else:self.canvas.focus_set()
    def tool_changed(self,*_):
        from hitch_monitor import mark_editor_priority
        mark_editor_priority(self.app)
        if hasattr(self,'nav_paint_bar'):
            if self.tool.get()=='NavPaint':self.nav_paint_bar.pack(fill='x',before=self.canvas)
            else:
                from ftt.navigation.interior_nav_brush import cancel
                cancel(self);self.nav_paint_bar.pack_forget()
        if self.tool.get()!='Place':self.reference_group=None;self.reference_prefab=None
        if self.embedded and hasattr(self.app,"locations") and self.app.locations.npcs.active() and not self.app.locations.changing and self.tool.get()!="Select":self.app.locations.npcs.close()
        self.clear_ghost();self.schedule()
    def open_game_preview(self):
        from game_preview import open_game_preview
        return open_game_preview(self.app,self)
    def maximize(self):
        try:
            if sys.platform=='win32':self.state('zoomed')
            else:self.attributes('-zoomed',True)
        except tk.TclError:pass
    def toggle_fullscreen(self):
        return self.focus_mode.toggle()
    def exit_fullscreen(self,e=None):
        if self._nav_brush:
            from ftt.navigation.interior_nav_brush import cancel
            cancel(self);return 'break'
        if self.drag:return 'break'
        if self.tool.get()=='Place':self.tool.set('Select');return 'break'
        if self.fullscreen:self.focus_mode.exit();return 'break'
        if self.tool.get()!='Select':self.tool.set('Select');return 'break'
        return self.clear_selection(e)
    def destroy(self):
        self.closing=True
        if hasattr(self,'camera_keys'):self.camera_keys.stop()
        if hasattr(self,'focus_mode'):
            if self.fullscreen:self.focus_mode.exit()
            self.focus_mode.close()
        if self.gallery and self.gallery.winfo_exists():self.gallery.destroy()
        if hasattr(self,'preview_link'):self.preview_link.close()
        if self.redraw_id is not None:self.after_cancel(self.redraw_id);self.redraw_id=None
        super().destroy()
    def close(self,save=True):
        if self.redraw_id is not None:self.after_cancel(self.redraw_id);self.redraw_id=None
        self.app.finish_edit()
        if save:self.app.queue_project_autosave()
        if self.embedded:self.app.locations.release_editor(self)
        self.app.interior_window=None;self.destroy()
        if self.embedded:self.app.locations.show_exterior()
        self.app.redraw();self.app.canvas.focus_set()
    def reconcile_workspace(self):
        if self.obj_slot is not None and not self.obj():self.obj_slot=None
        self.refresh()
    def open_starter_room(self):
        c=self.cell()
        if not c:return
        if c['objects']:
            self.info.set('Starter rooms are for empty interiors. Existing objects are never replaced.');return
        from ftt.construction.housing_templates_ui import HousingDialog
        return HousingDialog(app=self.app,route=('location',self.app.world.world_slot,c['slot']))
    def open_interior_navigation(self):
        if not self.cell():return
        from ftt.navigation.interior_navigation_ui import open_editor
        return open_editor(self.app,self)
    def cell(self):return next((c for c in self.app.world.interiors if c['slot']==self.cell_slot),None)
    def extent(self):return extent(self.cell())
    def expand_area(self):
        c=self.cell()
        if not c or self.drag or self._nav_brush:return
        current=extent(c)
        raw=simpledialog.askstring('Expand interior',f'Current area: {current:,} × {current:,} game units.\nEnter a larger side length (multiple of 128, max {MAX_EXTENT:,}). Existing objects and arrivals stay in place.',initialvalue=str(min(MAX_EXTENT,current*2)),parent=self)
        if raw is None:return
        try:value=int(raw.replace(',', '').strip())
        except ValueError:self.app.error(ValueError('Enter a whole number of game units.'));return
        if value==current:return
        if self.commit('Expand interior construction area',lambda:expand(c,value)):
            self.info.set(f'Interior expanded to {value:,} × {value:,} units. Existing content preserved.')
    def obj(self):
        c=self.cell();return next((o for o in c['objects'] if o['slot']==self.obj_slot and layers.editable(c,o)),None) if c else None
    def selection_keys(self):
        c=self.cell();valid={o['slot'] for o in c['objects'] if layers.editable(c,o)} if c else set()
        if self.group_cell!=self.cell_slot or self.obj_slot not in self.group_slots:
            self.group_slots=(self.obj_slot,) if self.obj_slot in valid else ()
        self.group_cell=self.cell_slot;self.group_slots=tuple(k for k in self.group_slots if k in valid)
        if self.obj_slot not in valid:self.obj_slot=next(iter(self.group_slots),None)
        return self.group_slots
    def selected_items(self):
        c=self.cell();keys=set(self.selection_keys());return [o for o in c['objects'] if o['slot'] in keys] if c else []
    def select_many(self,keys,primary=None):
        c=self.cell();valid={o['slot'] for o in c['objects'] if layers.editable(c,o)} if c else set()
        self.group_slots=tuple(k for k in dict.fromkeys(keys) if k in valid);self.group_cell=self.cell_slot
        self.obj_slot=primary if primary in self.group_slots else (self.group_slots[0] if self.group_slots else None)
    def selection_anchor(self):
        items=self.selected_items()
        if len(items)<2:return self.obj()
        return dict(x=sum(o['x'] for o in items)/len(items),y=sum(o['y'] for o in items)/len(items),offset=sum(o['offset'] for o in items)/len(items),scale=1.,angle=0.,angle_x=0.,angle_y=0.)
    def commit(self,label,fn):
        old=copy.deepcopy(self.app.world.interiors);old_links=copy.deepcopy(self.app.world.door_links);self.app.snapshot_scene(label)
        try:
            fn();self.app.prune_door_links();validate(self.app.world)
            from ftt.travel.door_network import validate as validate_network
            validate_network(self.app.world,self.app.game_master)
        except (ValueError,TypeError,KeyError) as e:self.app.world.interiors=old;self.app.world.door_links=old_links;self.app.history_pending=None;self.app.error(e);self.refresh();return False
        self.app.finish_edit();self.app.dirty=True;self.refresh();return True
    def refresh(self):
        self.clear_ghost()
        cells=self.app.world.interiors;self.cell_choice['values']=[c['name']+' · '+c['edid'] for c in cells]
        if not self.cell():self.cell_slot=cells[0]['slot'] if cells else None;self.obj_slot=None
        c=self.cell();self.cell_choice.set('');rows=[]
        boundary=extent(c);cam=self.camera
        if cam.extent!=boundary:
            cam.zoom=max(.45,min(128*boundary/EXTENT,cam.zoom*boundary/cam.extent));cam.extent=boundary
        self.extent_label.set(f'Construction area: {boundary:,} × {boundary:,} units' if c else '')
        if c:
            links=self.door_pairs()
            self.cell_choice.current(cells.index(c));self.cell_name.set(c['name']);self.cell_edid.set(c['edid']);self.ambient.set(str(c['ambient']))
            for i,o in enumerate(c['objects']):
                if not layers.editable(c,o):continue
                e=self.app.game_master.entries.get(o['base']);rows.append((o['slot'],f"{o['slot']:03} | {e.edid if e else hex(o['base'])}"+(f' [{layers.name(o)}]' if layers.name(o)!=layers.DEFAULT else '')+(' [linked]' if o.get('link') or o.get('original_home_link') or (c['slot'],o['slot']) in links else '')))
            self.info.set(f"{c['name']} · {len(c['objects'])} objects · coc {c['edid']}")
        else:
            for v in (self.cell_name,self.cell_edid,self.ambient):v.set('')
            self.info.set('Create an interior to begin.')
        self.placed_objects.replace(rows,self.selection_keys(),self.obj_slot)
        self.refresh_transform();self.cut_slider.refresh_range();self.schedule()
        if self.embedded and hasattr(self.app,'locations'):self.app.locations.editor_refreshed(self)
    def toggle_lighting(self):
        update_settings(self.app.preferences_path,interior_light_preview=self.light_preview.get());self.schedule()
    def refresh_transform(self):
        o=self.obj()
        from lighting import description
        multi=len(self.selection_keys())>1
        from selection_copy_ui import name,refresh
        detail=description(self.app.game_master,o['base']) if o else ''
        self.light_info.set(f'{len(self.group_slots)} objects selected · group drag uses shared pivot' if multi else name(self.app.game_master,o)+('\n'+detail if detail else ''))
        for k,v in self.vars.items():v.set(str(round(o.get(k,0),4)) if o else '')
        from transform_fields_ui import enable_transform
        enable_transform(self.transform_fields,self.transform_apply,bool(o) and not multi)
        self.floor_button.state(['!disabled'] if o and not multi else ['disabled'])
        self.placed_objects.action_state(focus=bool(o),preview=bool(o) and not multi,duplicate=bool(o),delete=bool(o))
        from ftt.travel.door_network import is_door
        door=bool(not multi and is_door(self.app.game_master,o));local_link=bool(door and (o.get('link') or (self.cell_slot,self.obj_slot) in self.door_pairs()));cross_link=bool(door and any((self.app.world.world_slot,self.cell_slot,self.obj_slot)==tuple(l[side]) for l in self.app.world.cross_links for side in ('a','b')))
        for text,enabled in [('Travel & connections',door),('Open linked location',local_link or cross_link),('Remove door link',local_link)]:self.door_actions[text].state(['!disabled'] if enabled else ['disabled'])
        for b in (self.array_button,self.capture_button):b.state(['!disabled'] if o else ['disabled'])
        refresh(self)
        from ftt.construction.construction_tools_ui import refresh as refresh_precision
        refresh_precision(self)
    def choose_cell(self,e=None):
        i=self.cell_choice.current()
        if i>=0:
            slot=self.app.world.interiors[i]['slot']
            if self.embedded:self.app.locations.open((self.app.world.world_slot,slot))
            else:self.cell_slot=slot;self.obj_slot=None;self.refresh();self.fit()
    def create_cell(self):
        name=simpledialog.askstring('New interior','Interior name:',parent=self)
        if not name:return
        def fn():
            c=new_cell(self.app.world,name.strip());self.app.world.interiors.append(c);self.cell_slot=c['slot'];self.obj_slot=None
        if self.embedded:self.app.locations.capture()
        if self.commit('Create interior',fn):
            self.fit()
            if self.embedded:self.app.locations.adopt_interior(self)
    def delete_cell(self):
        c=self.cell()
        if c:
            from narrative import require_empty_location
            try:require_empty_location(self.app.world,self.app.world.world_slot,c['slot'])
            except ValueError as exc:self.app.error(exc);return
        if c and messagebox.askyesno('Delete interior','Delete this cell and all its objects and linked doors?',parent=self):self.commit('Delete interior',lambda:self.app.world.interiors.remove(c))
    def cell_properties(self):
        c=self.cell()
        if c:self.commit('Interior properties',lambda:c.update(name=self.cell_name.get().strip(),edid=self.cell_edid.get().strip(),ambient=int(self.ambient.get())))
    def persist_library(self):
        try:update_settings(self.app.preferences_path,interior_favorites=self.favorites,interior_recent=self.recent,interior_category=self.category.get())
        except OSError as e:self.info.set('Could not save interior library settings: '+str(e))
    def search_reset(self):self.page=0;self.search()
    def category_changed(self):self.search_reset();self.persist_library()
    def search(self):
        selected=self.asset.id if self.asset else None
        self.results=self.catalog.search(self.query.get(),self.category.get(),self.favorites,self.recent,self.show_helpers.get())
        self.page=max(0,min(self.page,max(0,(len(self.results)-1)//60)));self.render_page(selected)
        if self.gallery and self.gallery.winfo_exists():self.gallery.refresh()
    def render_page(self,selected=None):
        self.assets.delete(0,'end');items=self.results[self.page*60:self.page*60+60]
        for i,e in enumerate(items):
            self.assets.insert('end',('★ ' if e.id in self.favorites else '')+e.label())
            if selected==e.id:self.assets.selection_set(i);self.assets.see(i)
        from world_library_ui import update_interior_pages
        update_interior_pages(self,len(self.results),max(1,math.ceil(len(self.results)/60)))
        self.select_asset(follow=False)
    def change_page(self,d):self.page+=d;self.search()
    def select_by_id(self,base):
        if self.asset and self.asset.id==base:return True
        i=next((i for i,a in enumerate(self.results) if a.id==base),None)
        if i is None:return False
        self.page=i//60;self.render_page(base);return self.asset is not None and self.asset.id==base
    def select_asset(self,e=None,follow=True):
        sel=self.assets.curselection()
        self.asset=self.results[self.page*60+sel[0]] if sel and self.page*60+sel[0]<len(self.results) else None
        self.preview_link.select(self.asset,self.preview)
        self.clear_ghost()
        if follow and self.gallery and self.gallery.winfo_exists():self.gallery.follow_asset(self.asset)
        from world_library_ui import update_interior_details
        update_interior_details(self)
        for button in (self.favorite_button,self.place_button):button.state(['!disabled'] if self.asset else ['disabled'])
    def toggle_favorite(self):
        if not self.asset:return
        base=self.asset.id
        if base in self.favorites:self.favorites.remove(base)
        else:self.favorites.append(base)
        self.persist_library();self.search()
    def asset_context(self,e):
        if not self.assets.size():return
        i=self.assets.nearest(e.y);self.assets.selection_clear(0,'end');self.assets.selection_set(i);self.select_asset()
        if not self.asset:return
        a=self.asset
        if getattr(self,'asset_menu',None):self.asset_menu.destroy()
        m=tk.Menu(self,tearoff=False,bg=BG,fg=FG);m.add_command(label='Remove from interior favorites' if a.id in self.favorites else 'Add to interior favorites',command=self.toggle_favorite);m.add_command(label='Open 3D preview',command=self.large_preview);m.add_command(label='Place in interior',command=self.place_selected);m.add_command(label='Open in Asset Studio…',command=lambda:__import__('world_asset_edit').open_asset(self.app,a.id))
        self.asset_menu=m
        try:m.tk_popup(e.x_root,e.y_root)
        finally:m.grab_release()
    def open_gallery(self):
        if self.gallery and self.gallery.winfo_exists():self.gallery.lift();return self.gallery
        from interior_gallery import InteriorGallery
        self.gallery=InteriorGallery(self);self.gallery.lift();self.gallery.search.focus_set();return self.gallery
    def large_preview(self,parent=None):
        return self.preview_link.open(self.asset)
    def place_selected(self):
        self.reference_group=None;self.reference_prefab=None
        self.reference_shape=None
        if self.asset:reset_rotation(self);self.place_angle_label.set('0°');self.clear_ghost();self.tool.set('Place');self.canvas.focus_set();self.info.set('Move to preview · R / Shift+R rotate · Alt bypass snap · click to place')
    def record_used(self,base):
        self.recent=[base]+[v for v in self.recent if v!=base];self.recent=self.recent[:100];self.persist_library()
        if self.category.get()=='Recently used':self.search()
    def placed_visual(self):
        from asset_visuals import open_selection_visual,entry_for
        def asset():
            o=self.obj()
            return entry_for(self.app,o['base']) if o else None
        return open_selection_visual(self,self.app,asset)
    def select_object(self,e=None):
        c=self.cell();s=self.placed_objects.selection()
        if c:self.select_many(s,self.placed_objects.active());self.placed_objects.select_keys(s,self.obj_slot);self.refresh_transform();self.schedule()
    def all_objects(self,e=None):
        self.select_many(o['slot'] for o in (self.cell() or {}).get('objects',[]));self.refresh();return 'break'
    def clear_selection(self,e=None):
        self.select_many(());self.refresh();return 'break'
    def schedule(self):
        if self.redraw_id is None:self.redraw_id=self.after(16,self.draw)
    def fit(self):
        c=self.cell();cam=self.camera
        if not c or not c['objects']:
            cam.x,cam.y,cam.z=(c['spawn'][:3] if c else (4096,4096,0));cam.zoom=12*cam.extent/EXTENT
        else:
            boxes=[]
            for o in c['objects']:
                mesh=self.app.mesh_cache.get(o['base'],(None,''))[0]
                r=max(100,max((abs(v) for p in mesh.bounds for v in p),default=100)*o['scale']*1.73) if mesh else 180*o['scale']
                p=(o['x'],o['y'],o['offset']);boxes.append([(v-r,v+r) for v in p])
            lo=[min(b[i][0] for b in boxes) for i in range(3)];hi=[max(b[i][1] for b in boxes) for i in range(3)]
            cam.x,cam.y,cam.z=[(a+b)/2 for a,b in zip(lo,hi)];cam.zoom=max(.45,min(128*cam.extent/EXTENT,cam.extent/max(256,*(b-a for a,b in zip(lo,hi)))))
        self.clear_ghost();self.schedule()
    def focus_arrival(self):
        cell=self.cell()
        if cell:
            self.camera.x,self.camera.y,self.camera.z=cell['spawn'][:3]
            self.clear_ghost();self.schedule();self.canvas.focus_set()
    def focus_object(self):
        o=self.selection_anchor()
        if len(self.selection_keys())>1 and o:
            self.camera.x,self.camera.y,self.camera.z=o['x'],o['y'],o['offset'];self.clear_ghost();self.schedule();return
        if o:
            self.camera.x,self.camera.y,self.camera.z=o['x'],o['y'],o['offset'];mesh=self.app.mesh_for(o['base'],True);span=600 if not mesh else max(100,*(b-a for a,b in mesh.bounds))*o['scale'];self.camera.zoom=max(.45,min(128*self.camera.extent/EXTENT,self.camera.extent/span));self.clear_ghost();self.schedule()
    def clear_keys(self):
        from ftt.navigation.interior_nav_brush import cancel
        cancel(self)
        if self.drag and self.drag[0]=='geck':self.release(None)
        elif self.drag and self.drag[0]=='geck_camera':self.drag=None
        self.camera_keys.stop();self.held.clear();self.motion_pos=None;self.alt_held=False;self.placement_alt=False;self.clear_ghost()
    def activate_tool_hotkey(self,name):
        if name=='Place':
            if not self.asset:
                if self.tool.get()=='Place':self.tool.set('Select')
                self.right_tabs.select(0);self.info.set('Select an asset in the library first.');return
            self.place_selected()
        else:self.tool_buttons[name].invoke()
        self.canvas.focus_set()
    def toggle_angle_shortcut(self):
        if not self.drag:self.angle_snap.set(not self.angle_snap.get())
    def key_down(self,e):
        if dispatch_tool(e,'interior',self.activate_tool_hotkey,bool(self.drag)):return 'break'
        k=e.keysym.lower()
        if k=='f1':self.camera_keys.stop();show_reference(self);return 'break'
        if not shortcut_modified(e.state) and k in ('c','f','q'):
            if not self.drag:
                if k=='c':self.focus_object()
                elif k=='f':self.snap_floor()
                else:self.grid_snap.set(not self.grid_snap.get())
            return 'break' 
        if k in ('alt_l','alt_r'):self.alt_held=True;self.placement_alt=True;self.refresh_ghost();return 'break'
        if self.tool.get()=='Place':
            from placement import rotation_delta
            delta=rotation_delta(e,self.rotation_step())
            if delta is not None and not self.drag:self.rotate_placement(delta);return 'break'
        if k=='t' and not shortcut_modified(e.state,allow_shift=True):
            if not self.drag and 't' not in self.held:self.held.add('t');self.top()
            return 'break'
        if self.app.geck_enabled.get() and not shortcut_modified(e.state,allow_shift=True):
            if k in ('x','y','z','s'):self.held.add(k)
        if self.camera_keys.press(e):return 'break'
        if not self.app.geck_enabled.get():return
        k=e.keysym.lower();k='shift' if k in ('shift_l','shift_r') else k
        if k in ('shift','space','v'):self.held.add(k);self.motion_pos=None;return 'break'
        if k=='c':self.focus_object();return 'break'
    def key_up(self,e):
        self.camera_keys.release(e)
        if e.keysym.lower() in ('alt_l','alt_r'):self.alt_held=False;self.placement_alt=False;self.refresh_ghost()
        k=e.keysym.lower();k='shift' if k in ('shift_l','shift_r') else k;self.held.discard(k);self.motion_pos=None
    def keyboard_camera_changed(self):
        if self.ghost_pointer:self.refresh_ghost()
        self.schedule()
    def geck_motion(self,e):
        if not self.app.geck_enabled.get() or self.drag:return
        prev=self.motion_pos;self.motion_pos=(e.x,e.y)
        if not prev:return
        from scene_camera_gestures import geck_step
        if geck_step(self.camera,self.held,prev,e,128*self.camera.extent/EXTENT):self.clear_ghost();self.schedule()
    def top(self):self.camera.toggle_top();self.clear_ghost();self.schedule();self.canvas.focus_set()
    def zoom(self,e):
        if self._nav_brush:return 'break'
        from scene_camera_gestures import wheel
        wheel(self.camera,e,128*self.camera.extent/EXTENT);self.refresh_ghost();self.schedule();return 'break'
    def start_camera(self,e,mode):
        if self._nav_brush:return 'break'
        self.canvas.focus_set();self.clear_ghost();self.drag=(mode,e.x,e.y)
    def camera_move(self,e):
        if self.drag and self.drag[0] in ('orbit','pan'):
            m,x,y=self.drag;(self.camera.orbit if m=='orbit' else self.camera.pan)(e.x-x,e.y-y);self.drag=(m,e.x,e.y);self.schedule()
    def plane_pick(self,x,y,z):
        o,d=self.camera.ray(x,y);t=(z-o[2])/d[2];return o[0]+t*d[0],o[1]+t*d[1]
    def cut_z(self):
        if not self.cut.get():return None
        try:
            z=float(self.plane.get())+float(self.cut_height.get())
            return z if math.isfinite(z) else None
        except ValueError:return None
    def change_cut(self,delta):
        try:
            h=float(self.cut_height.get());h=h if math.isfinite(h) else 180
        except ValueError:h=180
        self.cut_height.set(f'{h+delta:g}');self.cut.set(True);self.schedule()
    def pick_object(self,x,y):
        i=self._pick_object(x,y);c=self.cell()
        return i if c and i is not None and 0<=i<len(c["objects"]) and layers.editable(c,c["objects"][i]) else None
    def _pick_object(self,x,y):
        for item in reversed(self.canvas.find_overlapping(x-4,y-4,x+4,y+4)):
            tag=next((t for t in self.canvas.gettags(item) if t.startswith('door-index:')),None)
            if tag:return int(tag.split(':')[1])
        for i,sx,sy in reversed(self.proxies):
            if math.hypot(x-sx,y-sy)<12:return i
        r=self.app.renderer if self.app.use_gl.get() else None
        if r and self.scene:
            try:
                r.begin(self.camera,pick=True)
                try:
                    r.clip_ceiling(self.cut_z())
                    for mesh,t,i in self.scene:r.draw(mesh,t,pick=i+1)
                    n=r.pixel(int(x),int(y),self.camera.height);return n-1 if n else None
                finally:r.clip_ceiling()
            except Exception:pass
        for item in reversed(self.canvas.find_overlapping(x-2,y-2,x+2,y+2)):
            for tag in self.canvas.gettags(item):
                if tag.startswith('obj:'):return int(tag[4:])
    def snap_changed(self,*_):
        try:update_settings(self.app.preferences_path,interior_grid_snap=self.grid_snap.get(),interior_edge_snap=self.edge_snap.get(),interior_grid_step=self.grid_step.get(),interior_edge_step=self.edge_step.get(),interior_kit_fit=self.kit_fit.get())
        except OSError as ex:self.info.set(str(ex))
        self.clear_snap_hint();self.refresh_ghost();self.schedule()
    def save_angle_settings(self,*_):
        try:update_settings(self.app.preferences_path,interior_angle_snap=self.angle_snap.get(),interior_angle_step=self.angle_step.get())
        except OSError as ex:self.info.set(str(ex))
    def rotation_step(self):
        try:return max(1,int(self.angle_step.get())) if self.angle_snap.get() else 0
        except ValueError:return 90
    def alt_down(self,e):
        return self.alt_held or alt_pressed(getattr(e,'state',0))
    def snap_settings(self):
        def step(var,allowed,default):
            try:v=int(var.get())
            except ValueError:return default
            return v if v in allowed else default
        return (step(self.grid_step,GRID_STEPS,128) if self.grid_snap.get() else 0,step(self.edge_step,EDGE_STEPS,32) if self.edge_snap.get() else 0)
    def mesh_bounds(self,base):
        mesh=self.app.mesh_cache.get(base,(None,''))[0]
        return mesh.bounds if mesh and mesh.vertices else None
    def resolve_snap(self,obj,x,y,axis_lock=None):
        grid,edge=self.snap_settings();c=self.cell()
        return snap_position(obj,x,y,c['objects'] if c else (),self.mesh_bounds,grid,capture_distance(edge,self.camera.scale),axis_lock,extent=self.extent())
    def clear_snap_hint(self):
        self.snap_hint=None;self.snap_text.set('')
        if hasattr(self,'canvas'):self.canvas.delete('snap_hint')
    def show_snap_hint(self,obj,x,y,target):
        self.snap_hint=(dict(obj,x=x,y=y),target);self.draw_snap_hint()
    def draw_snap_hint(self):
        c=self.canvas;c.delete('snap_hint')
        if not self.snap_hint:return
        obj,target=self.snap_hint;cam=self.camera;cell=self.cell();grid,edge=self.snap_settings()
        color='#81d6a8' if target is not None else '#82c5f4'
        from ftt.construction.interior_snap import draw_footprint
        def footprint(o,col):draw_footprint(c,cam,o,self.mesh_bounds(o['base']),col)
        if not getattr(self,'reference_group',None):footprint(obj,color)
        if target is not None and cell:
            t=next((o for o in cell['objects'] if o['slot']==target),None)
            if t:footprint(t,color)
        x,y=cam.project(obj['x'],obj['y'],obj['offset'])[:2]
        c.create_line(x-9,y,x+9,y,fill=color,width=2,tags='snap_hint');c.create_line(x,y-9,x,y+9,fill=color,width=2,tags='snap_hint')
        mode='Edge aligned / structure fit' if target is not None else ('Grid aligned' if grid else 'Edge snap: move near a compatible piece')
        if edge and target is None and self.mesh_bounds(obj['base']) is None:mode+=' · model bounds loading/unavailable'
        elif edge and target is None:mode+=f' · magnet {capture_distance(edge,cam.scale):.0f} units'
        self.snap_text.set(f"{mode} | X {obj['x']:.1f}  Y {obj['y']:.1f}  Z {obj['offset']:.1f}")
    def rotate_placement(self,delta):
        if self.tool.get()!='Place':return
        rotate_preview(self,delta,self.rotate_axis.get());self.place_angle_label.set(rotation_label(self,self.asset.id if self.asset else None));self.refresh_ghost();self.canvas.focus_set()
    def placement_candidate(self,sx,sy,alt=False):
        if not self.cell() or not self.asset:return None,None
        try:
            z=float(self.plane.get())
            if not math.isfinite(z) or abs(z)>100000:return None,None
            x,y=self.plane_pick(sx,sy,z)
            if not all(map(math.isfinite,(x,y))):return None,None
            o=dict(base=self.asset.id,offset=z+(128. if self.asset.typ=='LIGH' else 0.),angle=self.placement_angle,**preview_shape(self,self.asset.id))
            if getattr(self,"reference_group",None):
                grid=0 if alt else self.snap_settings()[0];target=None
                if not alt and self.kit_fit.get() and getattr(self,'reference_prefab',None) and len(self.reference_group)<=128 and len(self.reference_group)*len(self.cell()['objects'])<=32768:
                    from reference_scene import group_objects
                    from ftt.construction.room_kit_snap import fit_assembly,category
                    raw=dict(o,x=x,y=y)
                    try:
                        items=group_objects(self,raw,'interior')
                        fitted,target=fit_assembly(raw,items,self.cell()['objects'],self.mesh_bounds,lambda b:category(self.app.game_master,b),extent=self.extent())
                        if target is not None:group_objects(self,fitted,'interior');o=fitted;x,y=o['x'],o['y']
                    except ValueError:target=None
                if target is None:x,y=snapped(x,grid),snapped(y,grid)
            else:
                # Fit raw cursor coordinates before coarse grid snapping. A
                # successful kit fit takes priority over ordinary XY magnets.
                fitted=None
                if not alt and self.kit_fit.get():
                    from ftt.construction.room_kit_snap import fit_piece,category
                    fitted,target=fit_piece(dict(o,x=x,y=y),self.cell()['objects'],self.mesh_bounds,lambda b:category(self.app.game_master,b),extent=self.extent())
                    if target is not None:o=fitted;x,y=o['x'],o['y']
                if fitted is None or target is None:x,y,target=(x,y,None) if alt else self.resolve_snap(o,x,y)
            if not (0<=x<self.extent() and 0<=y<self.extent()):return None,None
            return dict(o,x=x,y=y),target
        except (ValueError,ZeroDivisionError,OverflowError):return None,None
    def clear_ghost(self):
        old=self.ghost;self.ghost=None;self.ghost_target=None;self.ghost_pointer=None;self.clear_snap_hint()
        if old and hasattr(self,'canvas') and not self.closing:self.schedule()
    def refresh_ghost(self):
        if not hasattr(self,'canvas') or self.closing:return
        o,target=self.placement_candidate(*self.ghost_pointer,self.placement_alt) if self.ghost_pointer and self.tool.get()=='Place' else (None,None)
        old=(self.ghost,self.ghost_target);self.ghost=o;self.ghost_target=target
        if o and not self.placement_alt and (any(self.snap_settings()) or target is not None):self.show_snap_hint(o,o['x'],o['y'],target)
        else:
            self.clear_snap_hint()
            if o and self.placement_alt:self.snap_text.set('Alt · snapping temporarily disabled')
        if old!=(self.ghost,self.ghost_target):self.schedule()
    def hover_snap(self,e):
        if self.embedded and self.app.locations.npcs.active():return
        if self.drag or self.held or self.tool.get()!='Place' or not self.asset:return
        self.ghost_pointer=(e.x,e.y);self.refresh_ghost_at_event(e)
    def refresh_ghost_at_event(self,e):
        self.placement_alt=self.alt_down(e);self.refresh_ghost()
    def scrub_start(self,e,key):
        o=self.obj()
        if not o or self.drag or len(self.selection_keys())>1:return
        self.app.snapshot_scene('Adjust interior '+key);self.drag=('scrub',key,e.x_root,copy.deepcopy(o));return 'break'
    def scrub_move(self,e):
        if not self.drag or self.drag[0]!='scrub':return
        o=self.obj()
        if not o:return 'break'
        _,key,start,old=self.drag;value=scrub_value(key,old.get(key,0),e.x_root-start,e.state,self.extent())
        previous=dict(o);o[key]=value if e.x_root!=start else old.get(key,0)
        try:validate(self.app.world);self.app.validate_door_transforms()
        except ValueError:o.clear();o.update(previous);return 'break'
        self.refresh_transform();self.schedule();return 'break'
    def scrub_end(self,e=None):
        if not self.drag or self.drag[0]!='scrub':return
        self.drag=None;self.app.finish_edit();self.app.dirty=True;self.refresh();return 'break'
    def begin_geck(self,e,kind,forced=None):
        items=self.selected_items()
        if not items or self.drag:return False
        self.clear_ghost();self.drag=('geck',dict(kind=kind,start=(e.x,e.y),old=[copy.deepcopy(o) for o in items],anchor=dict(self.selection_anchor()),mode=None,started=False,forced=forced))
        return True
    def geck_transform(self,e):
        from object_gestures import gesture_mode,transform_values,absolute_group_values
        g=self.drag[1];items=self.selected_items()
        if [o['slot'] for o in items]!=[o['slot'] for o in g['old']]:return
        alt=self.alt_down(e);mode=gesture_mode(g['kind'],self.held,alt)
        if g['forced'] is not None:mode=(g['forced'][0],g['forced'][1],alt)
        dx,dy=e.x-g['start'][0],e.y-g['start'][1]
        if not g['started'] and math.hypot(dx,dy)<3:return
        if g['started'] and g['mode']!=mode:
            g.update(start=(e.x,e.y),old=[copy.deepcopy(o) for o in items],anchor=dict(self.selection_anchor()),mode=mode);return
        g['mode']=mode;grid,edge=self.snap_settings();anchor=g['anchor'];target=None
        values=transform_values(self.camera,anchor,dx,dy,g['kind'],mode,grid,self.rotation_step())
        if not values:return
        if len(items)==1 and g['kind']=='move' and not mode[1] and not alt and edge and mode[0]!='z':
            raw=transform_values(self.camera,anchor,dx,dy,g['kind'],mode,0,0);axis='xy'.index(mode[0]) if mode[0] in ('x','y') else None
            x,y,target=self.resolve_snap(items[0],raw.get('x',anchor['x']),raw.get('y',anchor['y']),axis)
            if axis!=1:values['x']=x
            if axis!=0:values['y']=y
        new=absolute_group_values(g['old'],anchor,values) if len(items)>1 else [dict(g['old'][0],**values)]
        before=[dict(o) for o in items]
        if not g['started']:self.app.snapshot_scene('Interior group transform' if len(items)>1 else 'Interior object gesture');g['started']=True
        for o,n in zip(items,new):o.update(n)
        try:validate(self.app.world);self.app.validate_door_transforms()
        except ValueError:
            for o,n in zip(items,before):o.clear();o.update(n)
            self.info.set('Transform outside editable limits or invalid door connection');return
        self.refresh_transform();self.schedule()
        if len(items)==1 and g['kind']=='move' and not mode[1] and not alt and (grid or edge):self.show_snap_hint(items[0],items[0]['x'],items[0]['y'],target)
        else:self.clear_snap_hint()
    def right_press(self,e):
        self.camera_keys.cancel_coast()
        from world_asset_edit import start_right
        start_right(self,e)
        if self.held.intersection({"shift","space","v","x","y","z"}) or self.drag:self._asset_right=None
        self.canvas.focus_set()
        if self.drag:return 'break'
        if self.app.geck_enabled.get() and self.tool.get() in ('Select','Move','Rotate','Scale') and not self.held.intersection({'shift','space','v'}) and self.begin_geck(e,'rotate'):return 'break'
        self.start_camera(e,'orbit');return 'break'
    def right_move(self,e):
        from world_asset_edit import move_right
        if move_right(self,e):return "break"
        if self.drag and self.drag[0]=='geck' and self.drag[1]['kind']=='rotate':self.geck_transform(e)
        else:self.camera_move(e)
        return 'break'
    def right_release(self,e):
        from world_asset_edit import end_right,interior_menu
        click=end_right(self,e)
        if self.drag and self.drag[0]=='geck' and self.drag[1]['kind']=='rotate':self.release(e)
        elif self.drag and self.drag[0]=='orbit':self.drag=None
        if click:interior_menu(self,e)
        return 'break'
    def click(self,e):
        self.camera_keys.cancel_coast()
        if self.tool.get()=='NavPaint':
            if not self.drag:
                self.canvas.focus_set()
                from ftt.navigation.interior_nav_brush import begin
                begin(self,e)
            return 'break'
        if self.embedded and self.app.locations.npcs.click(e,self):return "break"
        self.canvas.focus_set();c=self.cell()
        if not c or self.drag:return
        if self.app.geck_enabled.get() and self.held.intersection({'shift','space','v'}) and not (getattr(e,'state',0)&4):
            self.drag=('geck_camera',e.x,e.y);self.clear_ghost();return 'break'
        try:
            mode=self.tool.get();z=float(self.plane.get());x,y=self.plane_pick(e.x,e.y,z)
            if not math.isfinite(z):raise ValueError('Placement Z must be finite')
            grid,_=self.snap_settings()
            if self.alt_down(e):grid=0
            if mode=='Place' and self.asset:
                candidate,target=self.placement_candidate(e.x,e.y,self.alt_down(e))
                if candidate is None:self.info.set('Placement outside the editable interior or invalid height');return
                if getattr(self,'reference_group',None):
                    from reference_scene import place_group
                    try:place_group(self,candidate,'interior')
                    except ValueError as exc:self.info.set(str(exc))
                    self.hover_snap(e);return 'break'
                def fn():
                    slot=free_slot(c['objects'],MAX_OBJECTS);c['objects'].append(dict(slot=slot,**candidate));self.select_many((slot,))
                if self.commit('Place interior asset',fn):self.record_used(candidate['base'])
                self.hover_snap(e)
            elif mode=='Arrival':
                if grid:x,y=snapped(x,grid),snapped(y,grid)
                self.commit('Move interior arrival',lambda:c.update(spawn=[x,y,z+8,0.]))
            else:
                if mode in ('Move','Rotate','Scale') and self.start_gizmo(e,mode):return
                i=self.pick_object(e.x,e.y);slot=c['objects'][i]['slot'] if i is not None and 0<=i<len(c['objects']) else None
                keys=self.selection_keys()
                if getattr(e,'state',0)&4:
                    if slot is not None:self.select_many(tuple(k for k in keys if k!=slot) if slot in keys else (*keys,slot),slot);self.refresh()
                    return 'break'
                if slot not in keys:self.select_many((slot,) if slot is not None else ())
                self.refresh();o=self.obj()
                if o and ((len(self.selection_keys())>1 and mode in ('Move','Rotate','Scale')) or (mode=='Select' and self.app.geck_enabled.get())):
                    if mode=='Rotate':self.begin_geck(e,'rotate',(self.rotate_axis.get().lower(),False))
                    elif mode=='Scale':self.begin_geck(e,'move',(None,True))
                    elif mode in ('Move','Select'):self.begin_geck(e,'move')
                    return 'break' 
                if mode=='Move' and o:
                    self.app.snapshot_scene('Move interior object');px,py=self.plane_pick(e.x,e.y,o['offset']);self.drag=('object',o['x']-px,o['y']-py,copy.deepcopy(o))
                elif mode in ('Rotate','Scale') and o:self.begin_gizmo(e,mode,None)
        except (ValueError,OverflowError) as ex:self.app.error(ex)
    def start_gizmo(self,e,mode):
        o=self.selection_anchor()
        if not o:return False
        if mode=='Move':
            options=[(segment_distance(e.x,e.y,a,b),key,v) for key,(a,b,v,col) in axis_handles(self.camera,o,o['offset']).items() if math.hypot(e.x-a[0],e.y-a[1])>10 and math.hypot(*v)>self.camera.scale*.07]
            if options:
                dist,key,vec=min(options)
                if dist<MOVE_HANDLE_HIT:self.begin_gizmo(e,key,vec);return True
        else:
            x,y=self.camera.project(o['x'],o['y'],o['offset'])[:2]
            if abs(math.hypot(e.x-x,e.y-y)-30)<12:self.begin_gizmo(e,mode,None);return True
        return False
    def begin_gizmo(self,e,kind,vector):
        if len(self.selection_keys())>1:
            return self.begin_geck(e,'rotate' if kind=='Rotate' else 'move',(kind.lower() if kind in ('X','Y','Z') else self.rotate_axis.get().lower() if kind=='Rotate' else None,kind=='Scale'))
        self.app.snapshot_scene('Interior '+kind+' transform');self.drag=('gizmo',kind,(e.x,e.y),copy.deepcopy(self.obj()),vector,self.rotate_axis.get())
    def move_gizmo(self,e):
        _,kind,start,old,vector,axis=self.drag;o=self.obj()
        if not o:return
        dx,dy=e.x-start[0],e.y-start[1];grid,_=self.snap_settings();alt=self.alt_down(e)
        if alt:grid=0
        new=dict(old);target=None
        if kind in 'XYZ':
            delta=axis_delta(vector,dx,dy);key={'X':'x','Y':'y','Z':'offset'}[kind];new[key]=old[key]+delta
            if kind=='Z':new[key]=max(-100000,min(100000,snapped(new[key],grid)))
            elif not alt:
                new['x'],new['y'],target=self.resolve_snap(new,new['x'],new['y'],'XY'.index(kind))
            for k in ('x','y'):new[k]=max(0,min(self.extent()-.01,new[k]))
        elif kind=='Rotate':
            key=AXES[axis];new[key]=snapped(old.get(key,0)+dx*.7,0 if alt else self.rotation_step())%360
        elif kind=='Scale':new['scale']=max(.01,min(10,old['scale']*math.exp(max(-10,min(10,(dx-dy)/100)))))
        if dx==dy==0:new=dict(old)
        previous=dict(o);o.update(new)
        try:validate(self.app.world);self.app.validate_door_transforms()
        except ValueError:o.clear();o.update(previous);return
        self.refresh_transform()
        if kind in 'XYZ' and not alt and any(self.snap_settings()):self.show_snap_hint(o,o['x'],o['y'],target)
        else:self.clear_snap_hint()
        self.schedule()
    def move(self,e):
        if self._nav_brush:
            from ftt.navigation.interior_nav_brush import segment
            segment(self,e);return 'break'
        if self.drag and self.drag[0]=='geck_camera':
            from scene_camera_gestures import geck_step
            geck_step(self.camera,self.held,self.drag[1:],e,128*self.camera.extent/EXTENT);self.drag=('geck_camera',e.x,e.y);self.schedule();return
        if self.drag and self.drag[0]=='geck':
            if self.drag[1]['kind']!='rotate' or self.drag[1]['forced'] is not None:self.geck_transform(e)
            return
        if self.drag and self.drag[0]=='gizmo':return self.move_gizmo(e)
        if not self.drag or self.drag[0]!='object':return
        o=self.obj();_,dx,dy,old=self.drag
        if not o:return
        x,y=self.plane_pick(e.x,e.y,o['offset']);x+=dx;y+=dy
        x,y,target=(x,y,None) if self.alt_down(e) else self.resolve_snap(o,x,y)
        o.update(x=max(0,min(self.extent()-.01,x)),y=max(0,min(self.extent()-.01,y)));self.refresh_transform()
        if any(self.snap_settings()) and not self.alt_down(e):self.show_snap_hint(o,o['x'],o['y'],target)
        else:self.clear_snap_hint()
        self.schedule()
    def release(self,e):
        if self._nav_brush:
            from ftt.navigation.interior_nav_brush import end
            end(self,e);return 'break'
        if self.drag and self.drag[0]=='geck':
            started=self.drag[1]['started'];self.drag=None
            if started:self.app.finish_edit();self.app.dirty=True;self.refresh()
            return
        if self.drag and self.drag[0] in ('object','gizmo'):
            try:
                validate(self.app.world)
                from ftt.travel.door_network import validate as validate_network
                validate_network(self.app.world,self.app.game_master)
            except ValueError as ex:
                if self.obj():self.obj().update(self.drag[3])
                self.app.error(ex)
            self.app.finish_edit();self.app.dirty=True;self.refresh()
        self.drag=None
    def apply_transform(self):
        o=self.obj()
        if o and len(self.selection_keys())==1 and self.commit('Interior transform',lambda:o.update({k:float(v.get()) for k,v in self.vars.items()})):self.canvas.focus_set()
    def snap_floor(self):
        c=self.cell();o=self.obj()
        if not c or not o:self.info.set('Select an interior object to snap to a floor.');return
        if self.drag or len(self.selection_keys())>1:return
        mesh=self.app.mesh_for(o['base'],True)
        if not mesh:self.info.set('Selected model is loading or unavailable; try again when its preview is ready.');return
        neighbors=[];waiting=False;missing=0
        for other in c['objects']:
            if other is o:continue
            e=self.app.game_master.entries.get(other['base']);is_floor=bool(e and interior_category(e) in ('Floors','Stairs & ramps'))
            m=self.app.mesh_cache.get(other['base'],(None,''))[0]
            if not m and is_floor and other['base'] not in self.app.mesh_cache:
                m=self.app.mesh_for(other['base'],True);waiting|=m is None
            if not m:missing+=1
            neighbors.append((other,m,is_floor))
        if waiting:self.info.set('Floor models are loading. Click Snap to floor again when ready.');return
        result=floor_alignment(o,mesh,neighbors)
        if result is None:self.info.set('No overlapping, usable floor surface found. Move the object over a floor piece and try again.');return
        z,support,overlaps=result
        if abs(z-o['offset'])>1e-5 and not self.commit('Snap interior object to floor',lambda:o.update(offset=z)):return
        floor=next(x for x in c['objects'] if x['slot']==support);entry=self.app.game_master.entries.get(floor['base']);name=entry.edid if entry else str(support)
        msg=f'Floor aligned: {name} · Z {z:.2f}'
        if overlaps:msg+=f' · Possible overlap with {len(overlaps)} other object(s)'
        if missing:msg+=f' · {missing} unavailable model(s) not checked'
        self.info.set(msg);self.canvas.focus_set()
    def delete_object(self):
        if self.tool.get()=='NavPaint':return 'break'
        c=self.cell();items=self.selected_items()
        if items and not self.drag:
            from ftt.gameplay.script_references import require_not_targeted
            try:require_not_targeted(self.app.world,items)
            except ValueError as exc:self.app.error(exc);return
            def fn():
                for o in items:c['objects'].remove(o)
                self.select_many(())
            self.commit('Delete interior objects',fn)
    def duplicate(self):
        if self.tool.get()=='NavPaint':return 'break'
        c=self.cell();o=self.obj()
        if not o or self.drag:return
        items=self.selected_items();grid,edge=self.snap_settings();delta=grid or 128
        if len(items)==1 and edge:
            box=local_box(self.mesh_bounds(o['base']),o)
            if box:delta=box[0][1]-box[0][0] or delta
        if max(v['x'] for v in items)+delta>=self.extent():delta=-delta
        try:self.add_copies(1,delta,0,0)
        except ValueError as e:self.info.set(str(e))
    def history(self,redo):
        from ftt.navigation.interior_nav_brush import cancel
        cancel(self)
        if self.drag:
            if self.drag[0]=='scrub':self.scrub_end()
            elif self.drag[0] in ('object','gizmo','geck'):self.release(None)
            else:self.drag=None
        self.app.redo_action() if redo else self.app.undo_action();self.refresh()
    def copy_coc(self):
        c=self.cell()
        if c:self.clipboard_clear();self.clipboard_append('coc '+c['edid']);self.info.set('Copied: coc '+c['edid'])
    def door_pairs(self):
        from ftt.travel.door_network import pairs
        return pairs(self.app.world)
    def connect_door(self):
        from ftt.travel.door_network import is_door
        if len(self.selection_keys())>1:self.info.set('Select one door to edit its connection.');return
        return self.app.open_door_network((self.cell_slot,self.obj_slot) if is_door(self.app.game_master,self.obj()) else None,parent=self)
    def door_double_click(self,e):
        if self.tool.get()=='NavPaint':return self.click(e)
        if self.embedded and self.app.locations.npcs.active():return "break"
        if self.tool.get()!='Select':return
        from ftt.travel.door_network import is_door
        cell=self.cell()
        if not cell:return
        i=self.pick_object(e.x,e.y)
        if i is not None and i<len(cell['objects']) and is_door(self.app.game_master,cell['objects'][i]):
            self.select_many((cell['objects'][i]['slot'],));self.refresh();self.connect_door();return 'break'
    def link_dialog(self):
        if len(self.selection_keys())>1:return
        return self.app.open_travel(self.cell_slot,self.obj_slot,parent=self)
    def unlink(self):
        o=self.obj()
        from ftt.travel.door_network import disconnect
        if len(self.selection_keys())>1:return
        if o and (o.get('link') or (self.cell_slot,self.obj_slot) in self.door_pairs()):self.commit('Unlink interior door',lambda:disconnect(self.app.world,(self.cell_slot,self.obj_slot)))
    @timed("Interior redraw")
    def draw(self):
        if self.redraw_id is not None:self.after_cancel(self.redraw_id)
        self.redraw_id=None
        if self.embedded and not self.winfo_ismapped():return
        c=self.canvas;cam=self.camera;c.delete('all');cam.width=max(1,c.winfo_width());cam.height=max(1,c.winfo_height());cell=self.cell();self.scene=[];self.proxies=[];self.handles={}
        from graphics import Presentation
        if not hasattr(self,"presentation"):self.presentation=Presentation(c,self.schedule,"Project interior")
        if not cell:self.presentation.close();return
        try:z=float(self.plane.get());z=z if math.isfinite(z) else 0
        except ValueError:z=0
        from ftt.navigation.interior_nav_overlay import overlay_rows,draw_gl,software_faces
        nav_rows,nav_cache=overlay_rows(self,cell)
        cut_z=self.cut_z();sel=self.selection_anchor();selected=set(self.selection_keys());budget=14000;faces=[];r=self.app.renderer if self.app.use_gl.get() else None
        for i,o in layers.rows(cell):
            mesh=self.app.scene_mesh_for(o['base'],o['slot']==self.obj_slot)
            if mesh:self.scene.append((mesh,(o['x'],o['y'],o['offset'],o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0)),i))
            elif cut_z is None or o['offset']<=cut_z:self.proxies.append((i,*cam.project(o['x'],o['y'],o['offset'])[:2]))
        from ftt.construction.assembly_preview import preview_rows,draw_gl as draw_assembly_gl,draw_overlay as draw_assembly_overlay
        anchor=self.ghost;group_active=bool(getattr(self,'reference_group',None));group_rows,group_error=preview_rows(self,anchor);ghost=None if group_active else anchor;gm=self.app.mesh_for(ghost['base'],True) if ghost else None
        from lighting import sources,configure,marker,lookup
        lights=sources(self.app.game_master,[o for _,o in layers.rows(cell)],lambda o:o['offset'],ghost)
        light_status=''
        rendered=False;self.npc_models_rendered=False;native=self.presentation.start(r)
        npc_rows=self.app.locations.npcs.prepare_models(self.app.world,(self.app.world.world_slot,self.cell_slot),cam,enabled=bool(r),cut_z=cut_z) if self.embedded else []
        def readback():
            self.photo=tk.PhotoImage(master=c,data=r.image(cam.width,cam.height),format='PPM');item=c.create_image(0,0,image=self.photo,anchor='nw');c.tag_lower(item)
        if r:
            try:
                r.begin(cam,wire=self.wire.get())
                light_status=configure(r,cam,lights,ambient=cell['ambient']/255.,enabled=self.light_preview.get())
                try:
                    r.clip_ceiling(cut_z)
                    for mesh,t,i in self.scene:r.draw(mesh,t,selected=cell['objects'][i]['slot'] in selected)
                    for key,mesh,t,b in npc_rows:r.draw(mesh,t)
                    draw_gl(r,nav_cache,self.wire.get())
                finally:r.clip_ceiling()
                if ghost:ghost_gl(r,gm,ghost,ghost['offset'])
                if group_rows:draw_assembly_gl(r,group_rows)
                if not native:readback()
                rendered=True;self.npc_models_rendered=True
            except Exception:self.presentation.software()
        if not rendered:self.presentation.software()
        grid,_=self.snap_settings();step=grid or (128 if cam.zoom>=8 else 512)
        while step*cam.scale<12:step*=2
        # Only draw grid lines intersecting the visible region of the construction plane.
        corners=[self.plane_pick(x,y,z) for x,y in ((0,0),(cam.width,0),(0,cam.height),(cam.width,cam.height))]
        lo=[max(0,math.floor(min(p[i] for p in corners)/step)*step) for i in (0,1)];hi=[min(self.extent(),math.ceil(max(p[i] for p in corners)/step)*step) for i in (0,1)]
        for axis in (0,1):
            for n in range(lo[axis],hi[axis]+1,step):
                a=(n,0,z) if axis==0 else (0,n,z);b=(n,self.extent(),z) if axis==0 else (self.extent(),n,z)
                p=cam.project(*a);q=cam.project(*b);c.create_line(*p[:2],*q[:2],fill='#415461' if grid else '#35444e',dash=(2,5))
        if not rendered:
            old=self.scene;self.scene=[]
            for mesh,t,i in old:
                o=cell['objects'][i];vertices=world_vertices(mesh,o,o['offset'])
                if cut_z is not None and all(v[2]>cut_z for v in vertices):continue
                fs=projected_faces(mesh,vertices,cam,budget,o['slot'] in selected,cut_z=cut_z);budget-=len(fs)
                if fs:faces.extend((depth,tri,col,i) for depth,tri,col in fs)
                elif (cut_z is None or o['offset']<=cut_z) and (cut_z is None or len(mesh.faces)>budget):self.proxies.append((i,*cam.project(o['x'],o['y'],o['offset'])[:2]))
            faces.extend(software_faces(nav_rows,cam,cut_z))
            for _,tri,col,i in sorted(faces,key=lambda t:t[0],reverse=True):
                if i is None:c.create_polygon(*[v for p in tri for v in p[:2]],fill=col,outline=col,stipple='gray50',tags='navmesh-overlay')
                else:c.create_polygon(*[v for p in tri for v in p[:2]],fill='' if self.wire.get() else col,outline=col if self.wire.get() else '',tags=f'obj:{i}')
        for i,x,y in self.proxies:c.create_rectangle(x-5,y-5,x+5,y+5,fill='#e0ad68' if cell['objects'][i]['slot'] in selected else '#9faebb',tags=f'obj:{i}')
        x,y=cam.project(*cell['spawn'][:3])[:2];c.create_oval(x-6,y-6,x+6,y+6,outline=ACC,width=2);c.create_text(x+10,y-9,text='Arrival',fill=ACC,anchor='w')
        if sel:
            for o in self.selected_items()[:128]:
                draw_selection_bounds(c,cam,self.mesh_bounds(o['base']),o,o['offset'])
                sx,sy=cam.project(o['x'],o['y'],o['offset'])[:2];c.create_oval(sx-7,sy-7,sx+7,sy+7,outline='#ffcf80',width=2)
            x,y=cam.project(sel['x'],sel['y'],sel['offset'])[:2];c.create_oval(x-7,y-7,x+7,y+7,outline='#ffcf80',width=2)
            if self.tool.get()=='Move':
                self.handles=axis_handles(cam,sel,sel['offset'])
                for name,(a,b,v,col) in self.handles.items():
                    if math.hypot(*v)<=cam.scale*.07:continue
                    draw_move_handle(c,name,a,b,col,tags='interior_gizmo')
            elif self.tool.get() in ('Rotate','Scale'):
                col={'X':'#f17676','Y':'#79d09c','Z':'#79b7f2'}[self.rotate_axis.get()] if self.tool.get()=='Rotate' else '#ffcf80'
                c.create_oval(x-30,y-30,x+30,y+30,outline=col,width=3,tags='interior_gizmo');c.create_text(x,y-41,text='Rotate '+self.rotate_axis.get()+' · drag' if self.tool.get()=='Rotate' else 'Scale · drag',fill=col,tags='interior_gizmo')
        for i,o in layers.rows(cell):
            l=lookup(self.app.game_master,o['base'])
            if l and (cut_z is None or o['offset']<=cut_z):marker(c,cam,o,l,(o['x'],o['y'],o['offset']),tag=f'obj:{i}',selected=o['slot'] in selected)
        if ghost and lookup(self.app.game_master,ghost['base']):marker(c,cam,ghost,lookup(self.app.game_master,ghost['base']),(ghost['x'],ghost['y'],ghost['offset']),tag='placement_ghost',ghost=True)
        elif ghost:ghost_overlay(c,cam,gm,ghost,ghost['offset'],GREEN if self.ghost_target is not None else BLUE,software=not rendered)
        from ftt.actors.actor_placement import marker as actor_marker,is_actor_id
        entries=getattr(self.app.game_master,"entries",{})
        for i,o in layers.rows(cell):
            if is_actor_id(o["base"]) and (cut_z is None or o["offset"]<=cut_z):actor_marker(c,cam,entries.get(o["base"]),(o["x"],o["y"],o["offset"]),f"obj:{i}",o["slot"] in selected)
        if ghost and is_actor_id(ghost["base"]):actor_marker(c,cam,entries.get(ghost["base"]),(ghost["x"],ghost["y"],ghost["offset"]),"placement_ghost",ghost=True)
        if group_active:draw_assembly_overlay(c,cam,group_rows,group_error,software=not rendered)
        if self.show_door_markers.get():
            from ftt.travel.door_network import is_door,name,endpoint_landing
            from multiworld import endpoint
            from ftt.travel.landing_visual import draw_marker
            linked=self.door_pairs()
            for i,o in layers.rows(cell):
                if not is_door(self.app.game_master,o) or (cut_z is not None and o['offset']>cut_z):continue
                x,y=cam.project(o['x'],o['y'],o['offset'])[:2];peer=linked.get((cell['slot'],o['slot']));cross=endpoint(self.app.world,(cell['slot'],o['slot']));col='#91d9ae' if peer or cross or o.get('link') or o.get('original_home_link') else '#e8c081';tag='door-index:'+str(i)
                if 0<x<cam.width and 0<y<cam.height:
                    c.create_rectangle(x-6,y-9,x+6,y+9,outline=col,width=2,tags=tag);c.create_text(x+10,y-9,anchor='w',text='↔ '+name(self.app.world,peer[0][0]) if peer else '↔ '+cross[0] if cross else '↔ '+__import__('ftt.travel.travel_endpoints', fromlist=["*"]).home_name(self.app.world,self.app.game_master,o['original_home_link']) if o.get('original_home_link') else '↔ Exterior (legacy)' if o.get('link') else 'Unlinked door',fill=col,tags=tag)
                    arr=cross[1] if cross else endpoint_landing(self.app.world,(cell['slot'],o['slot']))
                    if arr:
                        draw_marker(c,cam.project,(o['x'],o['y'],o['offset']),arr)
                        if nav_rows and nav_cache.get('diagnostics') and not nav_cache['stale']:
                            from ftt.navigation.interior_nav_brush import landing_warning
                            warning=landing_warning(nav_cache,arr)
                            if warning:
                                px,py=cam.project(*arr[:3])[:2]
                                c.create_oval(px-10,py-10,px+10,py+10,outline='#ff8847',width=3,tags='nav-landing-warning')
                                c.create_text(px+12,py-10,text=warning,anchor='sw',fill='#ffad80',tags='nav-landing-warning')
        if nav_rows and nav_cache.get('diagnostics') and not self._nav_brush:
            _,sizes,main,invalid=nav_cache['diagnostics'];outside=sum(sizes)-(sizes[main] if main is not None else 0)
            c.create_text(10,46,anchor='nw',fill='#d3a1ff',text=f'{len(sizes)} regions | {outside} triangles outside largest region (purple) | {len(invalid)} invalid triangles (orange)')
        if nav_rows:c.create_text(10,28,anchor='nw',fill='#f4c080' if nav_cache['stale'] else '#83dca6',text=('STALE draft — regenerate after geometry edits  |  ' if nav_cache['stale'] else '')+'Navmesh: green walkable  |  red blocked  |  gold preferred')
        self.draw_snap_hint()
        from ftt.construction.construction_tools_ui import overlay
        overlay(self)
        if self.embedded:self.app.locations.npcs.draw(c,self)
        c.create_text(10,10,anchor='nw',fill=FG,text=f"Interior · {self.presentation.status if rendered else 'Software'} · guide plane Z {z:g} (not exported)"+(f" · cutaway Z {cut_z:g}" if cut_z is not None else "")+(" · "+light_status if light_status else ""))
        if rendered:
            try:self.presentation.finish(cam.width,cam.height,readback)
            except Exception:self.presentation.software();self.app.status.set('Interior presentation failed; retry using readback.');self.schedule()
    def mesh_ready(self,base):
        if self.asset and (self.asset.id==base or self.asset.id not in self.app.mesh_cache and self.asset.id not in self.app.mesh_pending and self.asset.id not in self.app.mesh_deferred):self.preview_link.show(self.preview,self.asset)
        if self.gallery and self.gallery.winfo_exists():self.gallery.mesh_ready(base)
        if self.preview_link.asset and self.preview_link.asset.id==base:self.preview_link.refresh_popup()
        c=self.cell()
        if self.ghost and (self.ghost['base']==base or any(o['base']==base for o in (getattr(self,'reference_group',None) or ())) or (c and any(o['base']==base for o in c['objects']))):self.refresh_ghost();self.schedule()
        elif c and any(o['base']==base for o in c['objects']):self.schedule()


class InteriorEditor(InteriorEditorBase, EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.build_editor(app)

class EmbeddedInteriorEditor(InteriorEditorBase, tk.Frame):
    def __init__(self,app):
        super().__init__(app);self.build_editor(app,embedded=True)
        # A frame is not normally a Tk bindtag for its descendants. Add it
        # before the root tag so editor shortcuts stay local to this workspace.
        def attach(w):
            tags=list(w.bindtags())
            if str(self) not in tags:
                index=tags.index(str(app)) if str(app) in tags else len(tags)-1
                tags.insert(index,str(self));w.bindtags(tuple(tags))
            for child in w.winfo_children():
                if child.winfo_toplevel() is app:attach(child)
        attach(self)
        self.bind('<Unmap>',lambda e:self.clear_keys() if e.widget is self else None,add='+')
        self.bind('<Map>',lambda e:self.schedule() if e.widget is self else None,add='+')
    def lift(self,*args):
        # Existing modeless callers can bring this editor forward as before.
        self.app.locations.show_interior(self);self.app.lift()
    def geometry(self,*args):return self.app.geometry(*args)
