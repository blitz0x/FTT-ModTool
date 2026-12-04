from __future__ import annotations
import construction_layers as layers
from construction_layers_ui import open_layers
from world_capacity import MAX_EXTERIOR_OBJECTS, decode_generated_door, expand_terrain
from branding import PRODUCT_NAME, CURRENT_GAME
from window_policy import EditorWindow,enable_maximize,dark_titlebar
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from pathlib import Path
import json, math, threading, queue, time, os, sys, copy
from dataclasses import replace, dataclass
from asset_browser import Catalog, CATEGORIES, PAGE_SIZE
from session import atomic_text, encode, encode_session, stamp, read_session, AUTOSAVE_INTERVAL, write_project, write_recovery, backup_recovery
from multiworld import project_content
from core import World, Master, export, export_archive, BASE_TYPES
from dlc import load_data
from mo2 import Connection, active_game
from mo2_instance import discover, organizer_pids, close_organizer, owned_legacy, require_closed, configured_executables, select_executable, validate_executable
from viewport import TerrainView
from road_ui import RoadUI
from water_ui import WaterUI
from water import wet_polygons
from ftt.construction.prefab_ui import PrefabUI
from meshes import MeshLibrary
from mesh_view import Preview, axis_delta, segment_distance, MOVE_HANDLE_HIT
from concurrent.futures import ThreadPoolExecutor
from scene_mesh_cache import SceneMeshCache
from preferences import settings_path, read_settings, remember_master, update_settings
from diagnostics import log, session_path, open_folder
from scatter import ScatterSettings, ScatterStroke, SCATTER_TYPES
from ui_icons import icon
from tooltips import Tooltips, TIPS
from hotkeys import tool_tip, show_reference, alt_pressed
from geck_controls import GeckControls
from brush_slider import BrushSlider
from terrain_sculpt import SCULPT_TOOLS, BRUSH_TOOLS, dab as sculpt_dab
from landscape import dab, paint_ids, swatch, vertex_color, MAX_LAYERS
from dataclasses import asdict
from placement import reset_rotation, rotate_preview, preview_shape, exterior_snap, ghost_label
from ftt.construction.construction import AXES, snapped, copies, rotate_vertex, pivot, transform_group, group_copies

from design_ui import BG, PANEL, FG, MUTED, ACC, configure_theme, section, PublicShell
from preview_link import PreviewLink
from asset_visuals import SelectionVisual,entry_for
from ftt.travel.generated_door_edit import GeneratedDoorEdit
from startup_status import StartupStatus
from processing import processing, busy, track_future
from diagnostics import VERSION
from graphics import GraphicsPolicy, native_supported, settings_dialog
from hitch_monitor import monitor, timed, LoopProbe, interacting, editor_priority, mark_editor_priority
from edit_history import clone, clone_world, clone_session, FieldHistory, TerrainStrokeHistory, RecordRegistryHistory, ProjectFieldsHistory
@dataclass(frozen=True)
class ExportSelectionHistory:
    exclusions: list

@dataclass(frozen=True)
class OriginalAreasHistory:
    areas: dict

@dataclass(frozen=True)
class NarrativeHistory:
    narrative: dict
    appearances: dict
    exclusions: list | None = None

@dataclass(frozen=True)
class CharacterEntryHistory:
    collection: str
    key: str
    entry: object

@dataclass(frozen=True)
class SceneHistory:
    # Only scene data affected by placement/manipulation, never embedded assets or LAND.
    scenes: dict
    cross_links: list

class App(tk.Tk, RoadUI, PrefabUI, WaterUI, GeckControls, GeneratedDoorEdit):
    def __init__(self, preferences_path=None):
        super().__init__(); enable_maximize(self); self.withdraw(); self.title(f'{PRODUCT_NAME} {VERSION} | World Builder'); self.geometry('1240x790'); self.minsize(1100,650); self.configure(bg=BG);self.redraw_timer=None
        self.style=configure_theme(self)
        self.bind('<Map>',lambda e:dark_titlebar(self) if e.widget is self else None,add='+')
        self.loading=StartupStatus(self,relay=True);self.loading.set('settings','Loading','Reading preferences and initializing editor state.')
        self.init_roads();self.interior_window=None;self.travel_window=None
        self.preferences_path=Path(preferences_path) if preferences_path is not None else settings_path(); self.master_loading=False; self.world=__import__('ftt.projects.project_start', fromlist=["*"]).blank_world(); self.game_master=None; self.project=None; self.dirty=False; self.events=queue.Queue(); self.asset_results=[]; self.pending=None; self.undo=[]; self.redo=[]; self.history_pending=None; self.selected=None; self.mapbox=None; self.view=TerrainView(); self.camera_drag=None; self.stroke=False; self.flatten_height=None;self.sculpt_anchor=None
        self.mesh_master=None; self.mesh_library=None; self.mesh_cache=SceneMeshCache(); self.mesh_deferred=set(); self.mesh_pending=set();self.land_cache={};self.land_pending=set();self.view.land_for=self.land_for;self.view.npc_models=lambda w,cam:self.locations.npcs.prepare_models(w,(w.world_slot,-1),cam);self.mesh_epoch=0;self.mesh_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='NIF');self.view.mesh_for=lambda base:self.scene_mesh_for(base,base==getattr(self,'priority_mesh_base',None) or (self.tool.get()=='Place' and self.pending is not None and self.pending.id==base));self.transform_drag=None;self.group_drag=None;self.group_grab=(0,0)
        from ftt.records.record_index_service import RecordIndexService
        self.record_index_service=RecordIndexService();self.direct_character_window=None

        self.name=tk.StringVar(); self.edid=tk.StringVar(); self.size=tk.StringVar(); self.seed=tk.StringVar(); self.relief=tk.StringVar(); self.mode=tk.StringVar(value='3D terrain'); self.wire=tk.BooleanVar(value=False); self.tool=tk.StringVar(value='Select'); self.brush=tk.StringVar(value='8'); self.strength=tk.StringVar(value='4'); self.status=tk.StringVar(value='Select the game Data folder to enable plugin export.'); self.master_status=tk.StringVar(value='No master loaded'); self.info=tk.StringVar(value=''); self.query=tk.StringVar(); self.kind=tk.StringVar(value='Search all'); self.route_text=tk.StringVar(value='Console arrival marker (no vanilla changes)'); self.obj_info=tk.StringVar(value='No object selected'); self.texture_text=tk.StringVar(value='Automatic vanilla ground texture'); self.catalog=None; self.catalog_master=None; self.asset_page=0; self.asset_matches=[]; self.show_helpers=tk.BooleanVar(value=False); self.asset_count=tk.StringVar(value='Choose a category or search'); self.asset_detail=tk.StringVar(value='Select an asset to see its details'); self.auto_status=tk.StringVar(value='Autosave ready');self.asset_activity=tk.StringVar(value=''); self.session_path=self.preferences_path.with_name('session.ftt'); self._recovery_stamp=None; self.last_session=None; self._saved_session_state=None; self.autosave_idle_skips=0; self._saved_project_content=None; self.project_stamp=None; self.auto_timer=None
        prefs=read_settings(self.preferences_path); self.favorites=self.read_ids(prefs.get('favorite_assets')); self.recent=self.read_ids(prefs.get('recent_assets'))
        self.light_preview=tk.BooleanVar(value=bool(prefs.get('light_preview',True)));self.night_lighting=tk.BooleanVar(value=bool(prefs.get('night_lighting',False)));self.placement_angle=0.;self.placement_point=None;self.placement_alt=False;self.rotate_axis=tk.StringVar(value='Z');self.grid_snap=tk.BooleanVar(value=bool(prefs.get('grid_snap',False)));self.angle_snap=tk.BooleanVar(value=bool(prefs.get('angle_snap',False)));self.grid_step=tk.StringVar(value=str(prefs.get('grid_step','128')));self.angle_step=tk.StringVar(value=str(prefs.get('angle_step','15')));self.surface_snap=tk.BooleanVar(value=bool(prefs.get('surface_snap',False)));self.edge_snap=tk.BooleanVar(value=bool(prefs.get('edge_snap',False)));self.edge_step=tk.StringVar(value=str(prefs.get('edge_step',32)))
        self.paint_palette=self.read_ids(prefs.get('paint_palette'));self.paint_material=prefs.get('paint_material',0) if type(prefs.get('paint_material',0)) is int else 0;self.paint_previous=None;self.paint_label=tk.StringVar(value='Choose a paint material');self.paint_colors={};self.view.paint_colors=self.paint_colors
        self.scatter_ids=self.read_ids(prefs.get('scatter_assets'));self.scatter_settings=ScatterSettings();self.scatter_stroke=None;self.scatter_saved=False
        try:
            candidate=ScatterSettings(**prefs.get('scatter_settings',{}));candidate.validate();self.scatter_settings=candidate
        except (TypeError,ValueError):pass
        self.scatter_radius=tk.IntVar(self,value=8);self.scatter_power=tk.IntVar(self,value=4)
        for var,key,legacy,lo,hi in ((self.scatter_radius,'scatter_radius','brush_radius',1,64),(self.scatter_power,'scatter_power','brush_power',1,20)):
            try:var.set(max(lo,min(hi,int(prefs.get(key,prefs.get(legacy,var.get()))))))
            except (ValueError,TypeError):pass
        for var,key,lo,hi in ((self.brush,'brush_radius',1,64),(self.strength,'brush_power',1,20)):
            try:var.set(str(max(lo,min(hi,int(prefs.get(key,var.get()))))))
            except (ValueError,TypeError):pass
        self.renderer=None;self.renderer_error='';self.gallery=None;self.brush_p=None;self.water_hover_point=None;self.drawing_scene_overlays=False;self.view.overlay_hook=self.draw_scene_overlays
        self.use_gl=tk.BooleanVar(value=prefs.get('use_gl',True) and os.environ.get('NVF_SOFTWARE')!='1');self.use_textures=tk.BooleanVar(value=prefs.get('use_textures',True));self.land_textured=tk.BooleanVar(value=prefs.get('land_textured',True));self.land_status=tk.StringVar(value='Select Data folder for terrain textures');self.render_label=tk.StringVar(value='Software');self.native_allowed=native_supported();self.use_direct=tk.BooleanVar(value=self.native_allowed and (prefs.get('native_presentation',False) is True or os.environ.get('NVF_EXPERIMENTAL_NATIVE')=='1'));self.graphics_policy=GraphicsPolicy(self)
        self.loading.set('settings','Done')
        self.loading.set('graphics','Loading','Initializing OpenGL renderer.' if self.use_gl.get() else 'Using software renderer.')
        log.info("Renderer request: OpenGL=%s; native presentation supported=%s",self.use_gl.get(),self.native_allowed)
        if self.use_gl.get():self.initialize_renderer()
        self.loading.set('graphics','Warning' if self.renderer_error else 'Done',self.render_label.get())
        self.loading.set('interface','Loading','Building editor controls and workspaces.')
        self.tooltips=Tooltips(self);self.setup_geck(prefs);self.build();self.install_geck(); self.configure_direct()
        from workflows import Workflows,WORKFLOWS,HOME
        self.startup_recovery_note=''
        self.workflows=Workflows(self,self.focus_view.pan)
        from location_workspace import LocationWorkspace
        self.locations=LocationWorkspace(self,self.focus_view.pan);self.locations.show_bar()
        start=prefs.get('startup_workflow',HOME) if prefs.get('remember_workflow',True) else HOME
        self.workflows.select(start if start in WORKFLOWS else HOME,remember=False)
        self.loading.set('interface','Done')
        self.loading.set('world','Loading','Drawing initial world.')
        self.loading.set('session','Loading','Restoring the previous session, if present.')
        has_session=self.session_path.exists() or self.session_path.with_name('session.json').exists()
        if has_session:
            self.restore_session()
            state=self.auto_status.get()
            if state.startswith('Recovery failed'):self.startup_recovery_note='Recovery could not be read. Previous recovery data was retained. Use File → Recover saved session… to inspect a saved or previous recovery copy, or open your last named project.'
            elif 'project file missing' in state:self.startup_recovery_note='Recovered your last session, but its project file is missing. Save to restore the file, or open another project.'
            elif 'project changed on disk' in state:self.startup_recovery_note='Recovered your last session. The project file changed outside ModTool; review before replacing it.'
            elif 'conversion pending' in state:self.startup_recovery_note='Legacy recovery was retained. Save the project to complete conversion.'
        else:self.sync(draw=False)
        self.locations.load_tabs(fresh=not has_session or self.auto_status.get().startswith('Recovery failed'))
        self.request_redraw()
        self.loading.set('world','Done' if self.workflows.active=='World Builder' else 'Skipped','First preview queued after recovery.' if self.workflows.active=='World Builder' else 'Exterior preview deferred until World Builder is opened.')
        self.loading.set('session','Warning' if self.auto_status.get().startswith('Recovery failed') else 'Done' if has_session else 'Skipped',self.auto_status.get() if has_session else 'No previous session.')
        self.refresh_assets();self.poll_timer=self.after(100,self.poll);self._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL;self.auto_timer=self.after(AUTOSAVE_INTERVAL*1000,self.autosave_tick);self.protocol('WM_DELETE_WINDOW',self.close)
        self.loading.editor_ready();self.deiconify();self.maximize_window();self.restore_master()
        if self.workflows.active=='World Builder' and not (self.locations.visible_interior() or self.locations.visible_original()):self.canvas.focus_set()
        if self.master_loading:self.loading.show(automatic=True)
        self.autosave_deferred=None;self.hitch_probe=LoopProbe(self)
        # Handoff only after the editor (and background-loading details, if any)
        # is laid out and painted. The supervisor remains responsive until here.
        self.update_idletasks();self.loading.bridge.finish()
    @property
    def selected(self):return self._selected
    @selected.setter
    def selected(self,index):
        if index is not None and hasattr(self,"world") and (not 0<=index<len(self.world.objects) or not layers.editable(self.world,self.world.objects[index])):index=None
        self.generated_selection=None;self._selected=index;self.selection=set() if index is None else {index}
    def select_many(self,indices,primary=None):
        self.generated_selection=None;self.selection={i for i in indices if 0<=i<len(self.world.objects) and layers.editable(self.world,self.world.objects[i])}
        self._selected=primary if primary in self.selection else min(self.selection,default=None)
    def selected_indices(self):return sorted(i for i in self.selection if 0<=i<len(self.world.objects) and layers.editable(self.world,self.world.objects[i]))
    def selected_items(self):return [self.world.objects[i] for i in self.selected_indices()]
    def selection_pivot(self):return pivot(self.world,self.selected_items())
    def toggle_selection(self,index):
        if index is None:return
        ids=self.selection^{index};self.select_many(ids,index if index in ids else None)
    def all_objects(self,e=None):
        indices=(i for i,_ in self.view.region.rows(self.world)) if self.mode.get()=='3D terrain' and self.view.region.active(self.world) else range(len(self.world.objects))
        self.select_many(indices);self.refresh_objects();self.redraw();return 'break'
    def clear_selection(self,e=None):
        self.selected=None;self.refresh_objects();self.redraw();return 'break'
    def maximize_window(self):
        try:
            if sys.platform=='win32':self.state('zoomed')
            else:self.attributes('-zoomed',True)
        except tk.TclError:pass
    def request_redraw(self):
        if self.redraw_timer is None:self.redraw_timer=self.after(16,self.redraw)
    def graphics_settings(self):return settings_dialog(self)
    def graphics_details(self):
        r=self.renderer;v=self.view
        lines=[f'Active viewport: {v.active_backend}',f'OpenGL requested: {self.use_gl.get()}',f'Native presentation requested: {self.use_direct.get()}',f'Native surface active: {bool(v.direct and v.direct.visible)}']
        lines.append('Terrain: '+self.land_status.get())
        if r:lines.append(f'Landscape repeat: 256 units; anisotropic filter: {r.land_anisotropy:g}×')
        if v.direct_error:lines.append('Native fallback reason: '+v.direct_error)
        if r:lines.extend([f'Vendor: {r.vendor}',f'Renderer: {r.driver}',f'OpenGL version: {r.version}',f'GPU buffers: {len(r.buffers)} cached meshes' if r.vbo else 'GPU buffers unavailable; using client arrays',f'Render target: {v.camera.width} × {v.camera.height}'])
        if r:lines.append(f'GPU texture cache: {len(r.textures)} entries / {sum(r.texture_sizes.values())/1048576:.1f} MiB estimated • {r.texture_uploads:,} uploads / {r.texture_evictions:,} evictions')
        if v.gpu_error or self.renderer_error:lines.append('Fallback reason: '+(v.gpu_error or self.renderer_error))
        lines.append(f'Last terrain dab: {v.sculpt_ms:.1f} ms / {v.sculpt_vertices:,} changed vertices; terrain picking: {v.sculpt_pick_ms:.1f} ms')
        lines.append(f'Last viewport frame: {v.frame_ms:.1f} ms (render-time estimate, not continuous FPS)')
        if v.gpu_stats:
            a,b,c,d,n=v.gpu_stats;lines.extend([f'Terrain/scene preparation: {a:.1f} ms',f'OpenGL submission: {b:.1f} ms',f'GPU sync/readback: {c:.1f} ms',f'Tk image transfer: {d:.1f} ms',f'Native present (blit + overlays + swap): {v.present_ms:.1f} ms',f'Triangles submitted: {n:,}'])
        lines.extend(['','Other visible viewports:',*self.graphics_policy.summary()])
        lines.extend(['','Recent timing samples (50 ms+ callbacks / 75 ms+ dispatch delay):',*monitor.summary()])
        lines.append(f'Scene mesh cache: {len(self.mesh_cache)} entries · {self.mesh_cache.geometry:,} vertices + faces · {self.mesh_cache.texture_bytes/1024**2:.1f} MiB diffuse data · {len(self.mesh_deferred)} deferred')
        lines.append(f'Unchanged periodic autosaves skipped: {self.autosave_idle_skips:,}')
        lines.append('Session diagnostics: '+str(session_path()))
        messagebox.showinfo('Graphics diagnostics','\n'.join(lines),parent=self)
    def create_debug_dump(self):
        from debug_dump import capture
        return capture(self,self)
    def compact_project_storage(self):
        from project_store import compact,is_container
        from background_publish import run_job
        if not self.project or not is_container(self.project):
            messagebox.showinfo('Project storage','Save or open a converted .ftt project first.',parent=self);return
        if not self.character_save_ready():return
        self._finish_narrative_autosave(wait=True)
        if stamp(self.project)!=self.project_stamp:
            self.error('Project changed on disk; reopen or save before compacting.');return
        if not messagebox.askyesno('Compact project storage','Reclaim unused space in the saved project file? This does not remove active assets or unsaved edits. Compaction may require temporary disk space comparable to the project size.',parent=self):return
        try:
            path=Path(self.project);expected=self.project_stamp
            def job(control):
                control.stage('Reclaiming unused database pages…',commit=True)
                return compact(path,expected=expected)
            before,after=run_job(self,self,'Compacting project storage…',job)
            self.project_stamp=stamp(path)
            self.queue_project_autosave()
            messagebox.showinfo('Storage compacted',f'Before: {before/1048576:.1f} MiB\nAfter: {after/1048576:.1f} MiB',parent=self)
        except Exception as exc:self.error(exc)
    def open_diagnostics(self):
        try:open_folder()
        except OSError as exc:self.error(exc)
    def button(self,parent,text,command,**kw):
        im=icon(self,text)
        if im:kw.setdefault('image',im);kw.setdefault('compound','left')
        button=ttk.Button(parent,text=text,command=command,**kw)
        if im or text in TIPS:self.tooltips.attach(button,TIPS.get(text,text))
        return button
    def brush_settings_changed(self,e=None):
        try:update_settings(self.preferences_path,brush_radius=int(self.brush.get()),brush_power=int(self.strength.get()))
        except (OSError,ValueError):pass
    def brush_slider(self,parent,label,var,maximum):
        f=parent
        caption=tk.StringVar();ttk.Label(f,textvariable=caption).pack(side='left',padx=(1,3))
        def changed(*_):
            try:
                v=int(var.get());caption.set(f'{label}: {v}'+(f' ({v*128:,} units)' if label=='Radius' else ''))
                if hasattr(self,'canvas'):self.brush_outline(self.brush_p)
            except ValueError:pass
        scale=BrushSlider(f,var,maximum,on_commit=self.brush_settings_changed,label=label)
        scale.configure(width=round(78*scale.unit));scale.pack(side='left');var.trace_add('write',changed);changed()
        return scale
    def build(self):
        self.shell=PublicShell(self); self.shell.build()
        from community_license_ui import add_notice
        foot=self.status_footer=ttk.Frame(self,padding=(12,6)); foot.pack(side='bottom',fill='x')
        self.license_footer, self.license_link = add_notice(self,foot)
        ttk.Button(foot,textvariable=self.loading.button_text,command=self.loading.show).pack(side='right',padx=(12,0)); ttk.Label(foot,textvariable=self.auto_status,foreground=MUTED).pack(side='right',padx=(12,0)); ttk.Label(foot,textvariable=self.asset_activity,foreground=ACC).pack(side='right',padx=(8,0))
        self.status_label=ttk.Label(foot,textvariable=self.status,foreground=ACC);self.status_label.pack(side='left',fill='x',expand=True)
        self.tooltips.attach(self.status_label,self.status.get(),title='Current status')
        self.status.trace_add('write',lambda *_:setattr(self.status_label,'tooltip_text',self.status.get()))
        pan=ttk.Panedwindow(self,orient='horizontal'); pan.pack(fill='both',expand=True,padx=4,pady=(0,4)); left_outer=ttk.Frame(pan); center=ttk.Frame(pan); right=ttk.Frame(pan,width=350,padding=4);right.pack_propagate(False); pan.add(left_outer,weight=0); pan.add(center,weight=4); pan.add(right,weight=0)
        from world_inspector_ui import InspectorTabs
        self.inspector=InspectorTabs(left_outer);self.inspector.pack(fill='both',expand=True)
        left=self.inspector.content
        def heading(p,t): section(p,t).pack(anchor='w',pady=(8,6))
        def field(p,label,var): ttk.Label(p,text=label).pack(anchor='w',pady=(5,0)); ttk.Entry(p,textvariable=var,width=25).pack(fill='x')
        from transform_fields_ui import build_transform_inspector
        self.inline_vars={k:tk.StringVar(self) for k in ('x','y','offset','angle_x','angle_y','angle','scale')};self.inline_drag=None
        self.inline_fields,self.inline_apply=build_transform_inspector(self,left,self,self.inline_vars,self.apply_inline_transform,offset_label='Ground offset')
        ttk.Label(left,textvariable=self.obj_info,wraplength=205,foreground=MUTED).pack(anchor='w',pady=3)
        self.ground_button=self.button(left,'Snap to ground',self.snap_ground);self.ground_button.pack(fill='x',pady=2)
        self.door_button=self.button(left,'Travel & connections',self.connect_selected_door);self.door_button.pack(fill='x',pady=2)
        self.follow_button=self.button(left,'Open linked location',lambda:self.locations.follow_selected());self.follow_button.pack(fill='x',pady=2)
        from selection_copy_ui import build as build_place_copy
        self.place_copy_button=build_place_copy(self,left)
        left=self.inspector.location_content
        ttk.Label(left,text='Location settings',style='Section.TLabel').pack(anchor='w')
        self.exterior_label=tk.StringVar(self,value='');ttk.Label(left,textvariable=self.exterior_label,style='Hint.TLabel',wraplength=205).pack(anchor='w',pady=(3,0))
        ttk.Label(left,text='Set up the landscape and travel connections for this world.',style='Hint.TLabel',wraplength=205).pack(anchor='w',pady=(2,4))
        heading(left,'WORLDSPACE'); self.button(left,'Cell planner…',self.open_cell_planner).pack(fill='x',pady=(0,4)); field(left,'Display name',self.name); field(left,'Editor ID',self.edid); field(left,'Size (width x height, 1–64)',self.size); field(left,'Seed',self.seed); field(left,'Relief (0–3000 units)',self.relief); self.button(left,'Generate terrain (replace)',self.generate).pack(fill='x',pady=(8,2)); self.button(left,'Heightmaps & generation…',self.open_heightmap_tools).pack(fill='x',pady=(0,2)); self.button(left,'Expand terrain (keep edits)',self.expand_world).pack(fill='x',pady=(0,8)); self.button(left,'Choose ground texture',self.texture_dialog).pack(fill='x'); ttk.Label(left,textvariable=self.texture_text,wraplength=205,foreground=MUTED).pack(anchor='w',pady=5)
        self.button(left,'Environment records…',lambda:__import__('ftt.projects.project_record_ui', fromlist=["*"]).open_environment(self)).pack(fill='x',pady=4)
        heading(left,'OBJECT MOVEMENT');ground=ttk.Checkbutton(left,text='Snap moved objects to ground',variable=self.surface_snap,command=self.save_construction_prefs);ground.pack(anchor='w');self.tooltips.attach(ground,'Horizontal moves snap objects to terrain height. Leave off to retain elevated placement; Alt temporarily bypasses snapping.');
        heading(left,'TRAVEL'); ttk.Label(left,textvariable=self.route_text,wraplength=205).pack(anchor='w'); self.button(left,'Travel & connections',self.open_door_network).pack(fill='x',pady=4); self.button(left,'World entry & exit',self.open_arrival).pack(fill='x',pady=(0,4)); heading(left,'WORLD DETAILS'); ttk.Label(left,textvariable=self.info,wraplength=205,justify='left',foreground=MUTED).pack(anchor='w')
        from scene_toolbar import FlowBar, build_world_toolbar
        modebar=FlowBar(center);modebar.pack(fill='x')
        from scene_toolbar import build_view_controls,build_construction,build_camera_controls
        self.show_door_markers=tk.BooleanVar(value=True)
        _,(self.undo_button,self.redo_button)=build_view_controls(modebar,self,self.open_game_preview,(
            ('Roads',self.road_show,self.road_preview,'Show road paths in the editor.'),
            ('Lighting',self.light_preview,self.toggle_lighting,'Preview placed lights.'),
            ('Night',self.night_lighting,self.toggle_lighting,'Dim exterior ambient light to inspect placed lights. Preview only.'),
            ('Wireframe',self.wire,self.redraw,'Show mesh edges instead of shaded surfaces.'),
            ('Doors',self.show_door_markers,self.redraw,'Show door and travel connection markers.'),
        ),self.undo_action,self.redo_action,mode=self.mode)
        self.region_button=self.button(modebar.group(),'Cell planner…',self.open_cell_planner,width=0,style='Compact.TButton');self.region_button.pack(side='left',padx=1)
        self.region_clear_button=self.button(modebar.group(),'Show all references',self.clear_region,width=0,style='Compact.TButton');self.region_clear_button.pack(side='left',padx=1);self.region_clear_button.state(['disabled'])
        self.tooltips.attach(self.region_clear_button,'Turn off regional reference isolation. No project data changes.')
        self.button(modebar.group(),'Layers…',lambda:open_layers(self),width=0,style='Compact.TButton').pack(side='left',padx=1)
        self.update_history()
        for keys,action in (('<Control-z>',self.undo_action),('<Control-y>',self.redo_action),('<Control-Shift-Z>',self.redo_action)):
            self.bind(keys,lambda e,a=action:self.history_shortcut(e,a))
        self.undo_button.bind('<Enter>',lambda e:self.status.set('Undo last world edit • Ctrl+Z'),add='+')
        self.redo_button.bind('<Enter>',lambda e:self.status.set('Redo last undone edit • Ctrl+Y / Ctrl+Shift+Z'),add='+')
        def select_tool():
            name=self.tool.get()
            if name=='Place':self.activate_tool_hotkey('Place');return
            if name in ('Paint','Erase'):self.paint_dialog()
            elif name=='Road':self.road_dialog()
            self.canvas.focus_set()
        tools,self.tool_buttons,brushbar=build_world_toolbar(center,self,self.tool,select_tool,TIPS,on_terrain_close=self.reset_height_view);tools.pack(fill='x',pady=(1,0))
        self.tool_hint=tk.StringVar();self.active_tool_text=tk.StringVar()
        terrain_drawer=brushbar.terrain_drawer
        radius_group=terrain_drawer.group(False);power_group=terrain_drawer.group(False)
        brushbar.break_before(radius_group)
        self.radius_slider=self.brush_slider(radius_group,'Radius',self.brush,64)
        self.power_slider=self.brush_slider(power_group,'Power',self.strength,20)
        self.ramp_heading=tk.StringVar(value='0');self.ramp_grade=tk.StringVar(value='10');self.terrace_step=tk.StringVar(value='128')
        ramp_group=terrain_drawer.group(False);terrace_group=terrain_drawer.group(False)
        for group,label,var,values in ((ramp_group,'Heading ° (0=N)',self.ramp_heading,('0','45','90','135','180','225','270','315')),(ramp_group,'Grade %',self.ramp_grade,('-100','-50','-25','-10','0','10','25','50','100')),(terrace_group,'Step (units)',self.terrace_step,('32','64','128','256','512','1024','2048'))):
            ttk.Label(group,text=label).pack(side='left',padx=(4,2));ttk.Combobox(group,textvariable=var,values=values,width=5,state='readonly').pack(side='left',padx=2)
        def update_tool_controls(*_):
            name=self.tool.get();self.active_tool_text.set('Active: '+name)
            self.tool_hint.set(tool_tip(name,TIPS.get(name,name+' tool')))
            brush=name in BRUSH_TOOLS
            terrain_drawer.visible(radius_group,brush);terrain_drawer.visible(power_group,brush);terrain_drawer.visible(ramp_group,name=='Ramp');terrain_drawer.visible(terrace_group,name=='Terrace')
        self.tool.trace_add('write',update_tool_controls);update_tool_controls()
        camera_tools=FlowBar(center);camera_tools.pack(fill='x')
        build_camera_controls(camera_tools,self,self.fit_view,self.focus_object,self.focus_arrival,self.toggle_top_view,self.open_door_network,self.open_navigation,camera=lambda:self.view.camera,redraw=self.request_redraw)
        camera_group=terrain_drawer.group()
        ttk.Label(camera_group,text='Height exaggeration').pack(side='left',padx=(4,2))
        self.height_view=tk.StringVar(value='1×');self.view.camera.exaggeration=1;hbox=ttk.Combobox(camera_group,textvariable=self.height_view,values=['1×','2×','4×'],state='readonly',width=4);hbox.pack(side='left',padx=2);hbox.bind('<<ComboboxSelected>>',self.change_height);self.tooltips.attach(hbox,'Terrain height exaggeration in the editor preview.')
        for label,action in [('Heightmaps',self.open_heightmap_tools)]:
            self.button(terrain_drawer.group(),label,action,width=0,style='Compact.TButton').pack(side='left',padx=1)
        build_construction(camera_tools,self,self.rotate_axis,self.grid_snap,self.grid_step,self.angle_snap,self.angle_step,self.redraw,self.save_construction_prefs)
        from scene_toolbar import add_edge_snap
        add_edge_snap(camera_tools,self,self.edge_snap,self.edge_step,self.save_construction_prefs)
        camera_tools.scene_menu.add_command(label="Rotate preview (R)",command=lambda:self.rotate_placement(self.snap_step(self.angle_step) if self.angle_snap.get() else 15))
        self.button(self.inspector.content,"Rotate preview (R)",lambda:self.rotate_placement(self.snap_step(self.angle_step) if self.angle_snap.get() else 15)).pack(fill="x",pady=2)
        self.canvas=tk.Canvas(center,bg='#10151b',highlightthickness=0); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:self.request_redraw()); self.canvas.bind('<Button-1>',self.click); self.canvas.bind('<Double-Button-1>',self.travel_marker_click); self.canvas.bind('<B1-Motion>',self.drag); self.canvas.bind('<Motion>',self.hover); self.canvas.bind('<ButtonRelease-1>',self.end_stroke); self.canvas.bind('<Button-3>',lambda e:self.camera_start(e,'orbit')); self.canvas.bind('<B3-Motion>',self.camera_motion); self.canvas.bind('<ButtonRelease-3>',self.camera_end); self.canvas.bind('<Button-2>',lambda e:self.camera_start(e,'pan')); self.canvas.bind('<B2-Motion>',self.camera_motion); self.canvas.bind('<ButtonRelease-2>',self.camera_end); self.canvas.bind('<MouseWheel>',self.zoom_view); self.canvas.bind('<Button-4>',self.zoom_view); self.canvas.bind('<Button-5>',self.zoom_view); self.canvas.bind('<Leave>',self.clear_brush);  self.mode.trace_add('write',lambda *_: (setattr(self,'placement_point',None),self.request_redraw() if getattr(self,'_restoring_view',False) else self.redraw()));self.tool.trace_add('write',self.placement_tool_changed)
        right_outer=right
        self.right_tabs=ttk.Notebook(right,style='World.TNotebook');self.right_tabs.pack(fill='both',expand=True);asset_panel=ttk.Frame(self.right_tabs,padding=4);self.placed_panel=ttk.Frame(self.right_tabs,padding=4);self.right_tabs.add(asset_panel,text='Asset library');self.right_tabs.add(self.placed_panel,text='Placed objects');self.paint_panel=ttk.Frame(self.right_tabs,padding=8);self.right_tabs.add(self.paint_panel,text='Terrain');self.build_paint_panel();right=asset_panel
        self.right_tabs.bind('<<NotebookTabChanged>>',self.road_tab_changed,add='+')
        from world_library_ui import build_world_library
        build_world_library(self,right,self,CATEGORIES,self.view.renderer)
        self.query.trace_add('write',lambda *_:self.refresh_assets());self.kind.trace_add('write',lambda *_:self.refresh_assets());right=self.placed_panel
        from placed_objects_ui import PlacedObjects,object_actions,selection_actions
        self.placed_objects=PlacedObjects(right,self,self.object_select,self.focus_object,multiple=True);self.objects=self.placed_objects.list
        from world_asset_edit import list_context
        self.objects.bind('<Button-3>',lambda e:list_context(self,e,'exterior'))
        self.transform_button=self.button(self.inspector.content,'Edit transform…',self.transform);self.transform_button.pack(fill='x',pady=2)
        self.object_actions=object_actions(right,self,self.focus_object,self.placed_visual,self.duplicate_object,self.delete_object)
        self.array_button=self.button(self.inspector.content,'Linear array…',self.array_dialog);self.array_button.pack(fill='x',pady=2)
        self.capture_button=self.button(self.inspector.content,'Save selection as prefab',self.prefab_capture);self.capture_button.pack(fill='x',pady=2)
        from ftt.construction.construction_tools_ui import build as build_precision
        build_precision(self,self.inspector.content,self)
        self.build_prefabs()
        self.build_water_panel()
        self.selection_bar=selection_actions(right,self,self.all_objects,self.clear_selection)
        from hotkeys import bind_scene_history
        for widget in (self.canvas,self.objects):
            bind_scene_history(widget, self.undo_action, self.redo_action)
            widget.bind('<Control-d>',lambda e:(self.duplicate_object(),'break')[1]);widget.bind('<Delete>',lambda e:((self.road_remove() if e.widget is self.canvas and self.tool.get()=='Road' and self.road_current() else self.delete_object()),'break')[1]);widget.bind('<Control-a>',self.all_objects);widget.bind('<Escape>',lambda e:'break' if self.placement_key(e) else self.prefab_cancel() if self.tool.get()=='Prefab' else self.road_cancel() if self.tool.get()=='Road' else self.exit_focus_or_clear(e))
        self.placed_objects.bind_actions(self.object_actions,self.selection_bar,busy=self.camera_keyboard_busy)
        self.inspector.bind_children()
        from focus_view import FocusView
        self.focus_view=FocusView(self,pan,left_outer,center,right_outer,tools,brushbar)
    def select_workflow(self,name,remember=True):
        return self.workflows.select(name,remember)
    def open_character_browser(self):
        return self.workflows.browse_characters()
    def exit_focus_or_clear(self,e=None):
        if self.stroke or self.camera_drag or self.transform_drag:return 'break'
        if self.focus_view.active and not self.focus_view.busy():self.focus_view.exit();return 'break'
        if self.tool.get()!='Select':self.tool.set('Select');return 'break'
        return self.clear_selection(e)
    def toggle_focus_view(self):
        if self.workflows.travel_visible():return 'break'
        if self.workflows.active!='World Builder':
            if not self.select_workflow('World Builder'):return 'break'
            self.update_idletasks()
        if self.locations.empty_active():return 'break'
        if self.locations.visible_original():
            return self.locations.original_editor.focus.toggle() if self.locations.original_editor else 'break'
        if self.locations.visible_interior():
            self.interior_window.toggle_fullscreen();return 'break'
        return self.focus_view.toggle()
    def prewarm_records(self):
        from ftt.records.record_index_service import default_paths
        try:
            paths=default_paths(Path(self.game_master.path).parent,self.preferences_path)
            self.loading.track_records(self.record_index_service.request(paths),len(paths))
        except (OSError,ValueError) as exc:
            log.warning('Record index preload: %s',exc);self.loading.set('records','Failed',str(exc))
    def open_records(self):
        if not self.require_master():return
        win=getattr(self,'record_window',None)
        if win is not None and win.winfo_exists():win.lift();return win
        from ftt.records.record_ui import RecordStudio
        self.record_window=RecordStudio(self);return self.record_window
    def open_asset_studio(self):
        win=self.open_records()
        if win is not None:
            win.typ.set('Paintable assets');win.focus_search();win.status.set('Choose an asset and open Asset Studio.')
        return win
    def open_sky(self):
        from sky_ui import SkyStudio
        win=getattr(self,'sky_window',None)
        if win is not None and win.winfo_exists():win.lift();win.focus_set();return
        self.sky_window=SkyStudio(self);return self.sky_window
    def open_navigation(self):
        if self.locations.empty_active():self.status.set('Create or open a location first.');return None
        if self.workflows.active=='World Builder' and self.locations.visible_original():self.status.set('Original location navmesh editing is not yet supported.');return None
        from ftt.navigation.navigation_ui import NavigationEditor
        self.end_stroke();self.finish_edit()
        win=getattr(self,'navigation_window',None)
        if win and win.winfo_exists():win.lift();return win
        self.navigation_window=NavigationEditor(self);return self.navigation_window
    def open_game_preview(self):
        if self.locations.empty_active():self.status.set('Create or open a location first.');return None
        if self.workflows.active=='World Builder' and self.locations.visible_original():
            return self.locations.original_editor.open_game_preview() if self.locations.original_editor else None
        from game_preview import open_game_preview
        return open_game_preview(self,self.interior_window if self.workflows.active=='World Builder' and self.locations.visible_interior() else None)
    def open_door_network(self,source=None,parent=None,use_selection=True):
        if not self.require_master():return
        if use_selection and not self.workflows.travel_visible() and source is None and parent is None and self.workflows.active=='World Builder' and self.locations.visible_original():
            return self.locations.original_editor.connections()
        if self.travel_window and self.travel_window.winfo_exists():
            self.travel_window.lift()
            if source is not None and not self.travel_window.select_source(source):return None
            return self.travel_window
        from ftt.travel.door_network import is_door
        if use_selection and not self.workflows.travel_visible() and source is None and parent is None and self.locations.visible_interior() and self.workflows.active=='World Builder':
            parent=self.interior_window
            if len(parent.selection_keys())==1 and is_door(self.game_master,parent.obj()):source=(parent.cell_slot,parent.obj_slot)
        if use_selection and not self.workflows.travel_visible() and source is None and parent is None and self.selected is not None and 0<=self.selected<len(self.world.objects):
            o=self.world.objects[self.selected]
            if is_door(self.game_master,o):source=(-1,o['slot'])
        self.end_stroke();self.finish_edit()
        return self.workflows.show_travel(source,parent)
    def open_arrival(self,slot=None):
        if self.workflows.active=='World Builder' and self.locations.visible_original() and not self.workflows.travel_visible() and slot is None:
            editor=self.locations.original_editor
            if editor and not editor.gate_rows:return editor.new_gate()
        win=self.open_door_network()
        if win and hasattr(win,'show_vanilla'):
            win.show_vanilla()
            if slot is not None:win.vanilla.choose_slot(slot)
        return win
    def connect_selected_door(self):
        if (o:=self.generated_object()):
            slot=o['slot'];return self.open_arrival(slot-1000000) if slot>=1000000 else self.open_travel(*decode_generated_door(slot))
        from ftt.travel.door_network import is_door
        o=self.world.objects[self.selected] if self.selected is not None else None
        if not is_door(self.game_master,o):self.status.set('Select a placed door first, or open Travel to browse all project doors.');return
        return self.open_door_network((-1,o['slot']))
    def focus_door(self,key):
        from ftt.travel.door_network import resolve
        o=resolve(self.world,key)
        if not o:return
        if key[0]==-1:
            if not self.locations.open((self.world.world_slot,-1)):return
            self.selected=self.world.objects.index(o);self.tool.set('Select');self.refresh_objects();self.right_tabs.select(self.placed_panel);self.focus_object();self.lift();self.canvas.focus_set()
        else:
            win=self.open_interiors(key[0])
            if win:win.cell_slot=key[0];win.select_many((key[1],));win.tool.set('Select');win.refresh();win.focus_object();win.lift();win.canvas.focus_set()
    def open_travel(self,cell_slot=None,door_slot=None,parent=None):
        # Existing generated-entrance markers open the relevant tab of Travel.
        win=self.open_door_network((cell_slot,door_slot) if cell_slot is not None and door_slot is not None else None,parent)
        if win:win.show_generated(cell_slot,door_slot)
        return win
    def open_interiors(self,slot=None):
        return self.locations.open_interiors(slot)
    def initialize_renderer(self):
        try:
            if not self.renderer:
                from native_gl import Renderer
                log.info('Initializing offscreen OpenGL renderer')
                self.renderer=Renderer()
                log.info('OpenGL ready: %s | %s | GL %s',self.renderer.vendor,self.renderer.driver,self.renderer.version)
            self.renderer.textured=self.use_textures.get();self.view.renderer=self.renderer;self.render_label.set(self.renderer.backend+' | '+self.renderer.driver);self.renderer_error=''
        except Exception as e:
            log.exception('OpenGL initialization failed; using software')
            self.renderer_error=str(e);self.view.renderer=None;self.use_gl.set(False);self.render_label.set('Software fallback: '+str(e)[:100])
    def configure_direct(self):
        v=self.view
        if not self.native_allowed:self.use_direct.set(False)
        if v.direct and (not self.use_direct.get() or not v.renderer):v.direct.close();v.direct=None
        v.direct_error=''
        if self.native_allowed and self.use_direct.get() and v.renderer and not v.direct and hasattr(self,'workflows') and self.workflows.active=='World Builder' and not self.workflows.travel_visible() and not (self.locations.visible_interior() or self.locations.visible_original()):
            try:
                from direct_view import DirectView
                log.info("Initializing experimental native surface")
                v.direct=DirectView(self.canvas,v.renderer,self.request_redraw)
                log.info("Experimental native surface created")
            except Exception as e:
                log.exception("Native surface initialization failed");v.direct_error=str(e)
    def switch_renderer(self):
        if os.environ.get('NVF_SOFTWARE')=='1':self.use_gl.set(False)
        if self.use_gl.get():self.initialize_renderer()
        else:self.view.renderer=None;self.view.gpu_error='';self.render_label.set('Software (shaded)')
        self.configure_direct();self.graphics_policy.changed();self.update_preview(self.current_asset());self.preview_link.refresh_popup();self.redraw()
        if self.gallery and self.gallery.winfo_exists():self.gallery.refresh()
        try:
            if os.environ.get('NVF_SOFTWARE')!='1':update_settings(self.preferences_path,use_gl=self.use_gl.get(),use_textures=self.use_textures.get(),use_direct=False,native_presentation=self.use_direct.get())
        except OSError:pass
    def open_gallery(self):
        if getattr(self,'locations',None) and self.locations.visible_original():
            scene=self.locations.original_editor.scene
            if hasattr(scene,'open_gallery'):return scene.open_gallery()
            self.status.set('Return to Edit objects to browse placeable assets.');return
        from gallery import Gallery
        if self.gallery and self.gallery.winfo_exists():self.gallery.lift();self.gallery.refresh();return
        self.gallery=Gallery(self)
    def error(self,e): messagebox.showerror(PRODUCT_NAME,str(e),parent=self)
    def refresh_project_assets(self):
        """Rebuild catalogs only when project definitions change, not on every edit."""
        if not self.game_master or not hasattr(self.game_master,'entries'):return
        from world_records import attach
        base=getattr(self.game_master,'_project_base',self.game_master)
        from ftt.actors.actor_placement import catalog as actor_catalog
        actors=actor_catalog(self.world.record_registry)
        has_overlay=bool(self.world.custom_records or actors)
        sig=encode(self.world.custom_records)+str(sorted((n,e.typ,e.edid) for n,e in actors.items()))
        if self.game_master is base and not has_overlay and getattr(self,'_custom_asset_base',None) is not base:
            self._custom_asset_base=base;self._custom_asset_sig=sig;return
        if getattr(self,'_custom_asset_base',None) is base and getattr(self,'_custom_asset_sig',None)==sig and has_overlay==(self.game_master is not base):return
        self.game_master=attach(self.world,base);self._custom_asset_base=base;self._custom_asset_sig=sig
        self.pending=None;self.placement_point=None
        self.ensure_mesh_library();self.catalog_master=None;self.refresh_assets()
        win=self.interior_window
        if win and win.winfo_exists():
            from interior_assets import InteriorCatalog
            win.catalog=InteriorCatalog.cached(self.game_master);win.search_reset();win.refresh()
        original=getattr(getattr(self,'locations',None),'original_editor',None)
        if original and original.winfo_exists() and getattr(original,'scene',None) and hasattr(original.scene,'refresh_catalog'):
            if getattr(original.game_source,'_project_base',original.game_source) is base:
                original.game_source=self.game_master;original.scene.refresh_catalog()
    @busy('Adding custom object to project…')
    def import_custom_object(self,patch,index,edit):
        from world_records import import_object
        if not self.require_master():raise ValueError('Load the game Data folder first.')
        self.end_stroke();self.finish_edit();self.settings()
        base,item=import_object(self.world,self.game_master,patch,index,edit)
        self.snapshot_fields('Add / update custom object',('custom_records',));self.world.custom_records[str(base)]=item
        self.finish_edit();self.refresh_project_assets();self.refresh_objects()
        self.query.set('');self.kind.set('Custom objects');self.refresh_assets()
        i=next((i for i,e in enumerate(self.asset_matches) if e.id==base),None)
        if i is not None:
            self.asset_page=i//PAGE_SIZE;self.render_asset_page();self.assets.selection_set(i%PAGE_SIZE);self.assets.see(i%PAGE_SIZE);self.asset_selected()
        self.queue_project_autosave();self.request_redraw();self.status.set('Custom object added to this world. Select Place to use it.');return base
    def remove_custom_object(self,base):
        from world_records import entries_used
        if base in entries_used(self.world):raise ValueError('This custom object is still placed in the world. Remove its placed instances first.')
        if str(base) not in self.world.custom_records:return False
        identity=self.world.record_registry.get('patch',{}).get('identity')
        if identity and self.world.custom_records[str(base)]['origin'].startswith(identity+':'):raise ValueError('Remove this project record in Record Studio instead.')
        if str(base) in self.world.narrative.get('object_events',{}):raise ValueError('Clear attached object events in Gameplay Studio before removing this activator.')
        if "variant_token" in self.world.custom_records[str(base)]:raise ValueError("Manage project variants from Asset Studio; ordinary record removal would orphan its resources.")
        self.snapshot_fields('Remove custom object',('custom_records',));del self.world.custom_records[str(base)];self.finish_edit();self.refresh_project_assets();self.refresh_objects();self.queue_project_autosave();self.request_redraw();return True
    def sync(self,draw=True):
        records=getattr(self,'record_window',None)
        if records is not None and records.winfo_exists():records.reconcile_project()
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        w=self.world
        from paged_terrain import page_world
        page_world(w)
        if hasattr(self,'locations'):
            self.locations.refresh()
            d=self.interior_window
            if d and d.winfo_exists():d.refresh()
        if hasattr(self,'exterior_label'):self.exterior_label.set(f'{w.name} · {1+len(w.other_worlds)} exterior(s) in project')
        try:self.refresh_project_assets()
        except (ValueError,TypeError,KeyError) as e:
            self.game_master=getattr(self.game_master,'_project_base',self.game_master);self.catalog_master=None;self.pending=None;self.refresh_assets();self.status.set('Custom objects need attention: '+str(e))
        for var,val in [(self.name,w.name),(self.edid,w.edid),(self.size,w.size if w.size_y is None else f'{w.size} x {w.height_cells}'),(self.seed,w.seed),(self.relief,w.relief)]: var.set(str(val))
        self.refresh_travel_summary(); self.texture_text.set(f'LTEX {w.texture:08X}' if w.texture else 'Automatic vanilla ground texture'); self.refresh_objects(); self.refresh_paint_panel(); self.refresh_water_panel()
        if draw:self.redraw()
        elif self.view.world_token!=id(w):self.view.reset(w)
    def open_project_explorer(self):
        # Legacy callers now route to the embedded Home contents.
        return self.workflows.explorer(self.workflows.home_tab)
    def prepare_location_change(self):
        # Bound editors use local slot IDs: do not let them edit a different exterior.
        if hasattr(self,'locations'):
            if self.locations.busy():self.status.set('Finish the active editing gesture first.');return False
            if self.locations.visible_original() and self.locations.original_editor and not self.locations.original_editor.confirm_leave():return False
            self.locations.capture()
        travel=getattr(self,'travel_window',None)
        if travel and travel.winfo_exists() and not travel.close():return False
        road=getattr(self,'road_window',None)
        if road and road.winfo_exists():
            self.road_cancel()
            if self.road_window:return False
        for key in ('game_preview_window','navigation_window','interior_navigation_window','interior_window','water_window','heightmap_window'):
            win=getattr(self,key,None)
            if win and win.winfo_exists():
                if key=='interior_window' and getattr(win,'embedded',False):win.close(save=False)
                elif hasattr(win,'close'):win.close()
                else:win.destroy()
                if win.winfo_exists():return False
                setattr(self,key,None)
        return True
    def activate_exterior(self,w):
        # The same viewport is reused; its geometry/selection caches belong to the previous world.
        if not hasattr(self,'exterior_cameras'):self.exterior_cameras={}
        cam=self.view.camera;keys=('yaw','pitch','zoom','x','y','z','exaggeration')
        self.exterior_cameras[self.world.world_slot]={k:getattr(cam,k) for k in keys}
        from paged_terrain import PagedTerrain
        if isinstance(self.world.heights,PagedTerrain):self.world.heights.release_cache()
        self.world=w;
        # Tool traces may redraw and commit history before sync completes.
        # Update identity fields first so settings() cannot rename this world.
        self.name.set(w.name);self.edid.set(w.edid)
        if hasattr(self,'locations'):
            self.locations.hide_original();self.locations.active=(w.world_slot,-1);self.locations.refresh()
        self.selected=None;self.pending=None;self.placement_point=None;self.brush_p=None
        self.view.reset(w)
        for k,v in self.exterior_cameras.get(w.world_slot,{}).items():
            if k in keys and isinstance(v,(int,float)) and math.isfinite(v):setattr(self.view.camera,k,v)
        self.view.camera.set_free_pitch(self.free_orbit.get());self.tool.set('Select');self.sync_height_view();self.sync();self.status.set('Editing exterior: '+w.name)
    def switch_exterior(self,slot):
        if slot==self.world.world_slot:return True
        if not self.prepare_location_change():return False
        from multiworld import switch
        self.end_stroke();self.finish_edit();self.settings()
        try:
            with processing(self,'Opening exterior…'):w=switch(self.world,slot);self.activate_exterior(w);return True
        except Exception as exc:self.error(exc);return False
    def settings(self): self.world.name=self.name.get(); self.world.edid=self.edid.get()
    @staticmethod
    def read_ids(value):
        return list(dict.fromkeys(v for v in value if type(v) is int and 0<=v<=0xffffffff)) if isinstance(value,list) else []
    def session_data(self):
        self.settings()
        from world_allocation import ensure
        ensure(self.world,strict=False)
        cam=self.view.camera
        return dict(version=1,world=self.world.__dict__,project=str(self.project) if self.project else None,project_stamp=self.project_stamp,
                    exterior_cameras=getattr(self,'exterior_cameras',{}),
                    draft={k:getattr(self,k).get() for k in ('size','seed','relief')},
                    brush=dict(radius=self.brush.get(),power=self.strength.get()),
                    view=dict(mode=self.mode.get(),wire=self.wire.get(),roads=self.road_show.get(),water_visible=self.water_visible.get(),water_grid=self.water_grid.get(),camera={k:getattr(cam,k) for k in ('yaw','pitch','zoom','x','y','z','exaggeration')}),
                    assets=dict(category=self.kind.get(),query=self.query.get(),helpers=self.show_helpers.get()))
    @timed("Restore project session")
    def restore_session(self):
        source=self.session_path if self.session_path.exists() else self.session_path.with_name('session.json')
        if not source.exists():return
        legacy=source!=self.session_path
        try:
            d,raw=read_session(source,paged_terrain=True);self._recovery_stamp=stamp(self.session_path);w=World(**d['world']);(w if w.other_worlds else replace(w,name='Recovery',edid='Recovery')).validate()
            from paged_terrain import release_world_caches
            release_world_caches(w)
            project=Path(d['project']) if d.get('project') else None
            expected=d.get('project_stamp'); self.exterior_cameras={int(k):v for k,v in d.get('exterior_cameras',{}).items() if str(k).isdigit() and isinstance(v,dict)}; self.world=w;self.project=project;self.project_stamp=expected
            if project and stamp(project)==expected:
                try:
                    disk=World.load(project,paged_terrain=True);disk_content=project_content(disk.__dict__);live_content=project_content(w.__dict__)
                    self._saved_project_content=live_content if live_content==disk_content else disk_content
                    # Detach the baseline before any interactive edits.
                    if live_content==disk_content:self._saved_project_content=project_content(clone_world(w.__dict__))
                    if legacy and not __import__('project_store').is_container(project):
                        disk.validate()
                        self.project=__import__('project_store').migrate(project,disk.__dict__,expected=expected);self.project_stamp=stamp(self.project)
                except (OSError,ValueError,TypeError) as exc:
                    self._saved_project_content=None;log.warning('Legacy migration deferred: %s',exc)
                    if legacy:self.project_stamp=None
            self.sync(draw=False)
            for k in ('size','seed','relief'):
                if k in d.get('draft',{}):getattr(self,k).set(str(d['draft'][k]))
            for var,k,hi in ((self.brush,'radius',64),(self.strength,'power',20)):
                try:var.set(str(max(1,min(hi,int(d.get('brush',{}).get(k,var.get()))))))
                except (ValueError,TypeError):pass
            v=d.get('view',{});cam=v.get('camera',{});self.road_show.set(bool(v.get('roads',False)));self.water_visible.set(bool(v.get('water_visible',True)));self.water_grid.set(bool(v.get('water_grid',False)))
            for k in ('yaw','pitch','zoom','x','y','z','exaggeration'):
                if isinstance(cam.get(k),(int,float)) and math.isfinite(cam[k]):setattr(self.view.camera,k,cam[k])
            self._restoring_view=True
            c=self.view.camera;c.pitch=max(15,min(85,c.pitch));c.zoom=max(.45,min(2048,c.zoom));self.sync_height_view();self.wire.set(bool(v.get('wire',False)));self.mode.set(v.get('mode') if v.get('mode') in ('Map','3D terrain') else '3D terrain')
            a=d.get('assets',{});self.kind.set(a.get('category') if a.get('category') in CATEGORIES else 'Search all');self.query.set(str(a.get('query','')));self.show_helpers.set(bool(a.get('helpers',False)))
            self._saved_session_state=None if legacy else clone_session(d);self.last_session=None;self.auto_status.set('Recovered last session' + (' • project file missing' if project and not project.is_file() else ' • project changed on disk' if project and stamp(project)!=expected else ''))
            if self.project and self.project.is_file():self.remember_recent_project()
            if legacy:
                # Commit the converted recovery once so the next startup opens
                # the new project, not the obsolete legacy session. Never erase
                # the legacy recovery if this write fails.
                try:
                    current=self.session_data();write_recovery(self.session_path,current,expected=self._recovery_stamp);self._recovery_stamp=stamp(self.session_path);self._saved_session_state=clone_session(current)
                    if self.project!=project:self.status.set(f'Converted to {self.project}; original JSON retained')
                except (OSError,ValueError,TypeError) as exc:
                    self.auto_status.set('Legacy recovery retained • conversion pending');self.status.set(str(exc))
        except Exception as e:
            # Preserve unreadable recovery data instead of overwriting it silently.
            try:
                backup=source.with_name(f'session.unreadable.{time.time_ns()}{source.suffix}');os.replace(source,backup)
            except (OSError,UnicodeError):
                self.session_path=self.session_path.with_name('session.new.ftt')
            self._recovery_stamp=stamp(self.session_path)
            self.world=__import__('ftt.projects.project_start', fromlist=["*"]).blank_world();self.project=None;self.project_stamp=None;self._saved_project_content=None;self._saved_session_state=None;self.sync(draw=False);self.auto_status.set('Recovery failed; previous data retained');self.status.set(f'Recovery failed: {e}')
        finally:
            self._restoring_view=False
            self.request_redraw()
    @timed("Autosave change check")
    def recovery_changed(self):
        """Compare live project data without JSON encoding, hashing or compressing it.
        Camera and browsing state are saved alongside edits or on explicit save/close.
        The independent snapshot catches direct in-place mutations too.
        """
        previous=self._saved_session_state
        if previous is None or stamp(self.session_path)!=self._recovery_stamp:return True
        self.settings()
        draft={k:getattr(self,k).get() for k in ('size','seed','relief')}
        expected=previous['draft'] if self.world.world_slot==previous['world']['world_slot'] else {k:str(getattr(self.world,k)) for k in draft}
        content=project_content(self.world.__dict__)
        return ((self.project and stamp(self.project)==self.project_stamp and content!=self._saved_project_content) or
                content!=project_content(previous['world']) or
                (str(self.project) if self.project else None)!=previous['project'] or draft!=expected)
    def _write_recovery(self, current, world_text=None, project_written=False, note=''):
        # One independent snapshot is sufficient for both comparison baselines.
        # Strings (including large embedded textures) are immutable and shared.
        snapshot=clone_session(current)
        if project_written:self._saved_project_content=project_content(snapshot['world'])
        if current!=self._saved_session_state or stamp(self.session_path)!=self._recovery_stamp:
            with processing(self,'Saving recovery session…'):
                write_recovery(self.session_path,current,self._saved_session_state,expected=self._recovery_stamp)
            self._recovery_stamp=stamp(self.session_path);self.last_session=None
            self.auto_status.set('Autosaved '+time.strftime('%H:%M:%S')+note)
        elif note:self.auto_status.set('Recovery saved'+note)
        self._saved_session_state=snapshot

    @timed("Detach autosave snapshot")
    def _start_narrative_autosave(self):
        from narrative_persistence import write_snapshot
        if getattr(self,'_narrative_save_future',None) is not None:return
        # Detach mutable containers before the worker runs. Large embedded
        # base64 strings are immutable and shared rather than duplicated.
        snapshot=clone_session(self.session_data())
        self._narrative_autosave_pending=False
        if snapshot==self._saved_session_state and stamp(self.session_path)==self._recovery_stamp and not (self.project and stamp(self.project)==self.project_stamp and project_content(snapshot['world'])!=self._saved_project_content):return
        if not hasattr(self,'_narrative_save_executor'):
            self._narrative_save_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='ProjectSave')
        self._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL
        self._narrative_save_future=self._narrative_save_executor.submit(write_snapshot,snapshot,self.session_path,self._saved_project_content,self._saved_session_state,self._recovery_stamp)
        self.auto_status.set('Autosaving project in background…')

    def _finish_narrative_autosave(self,wait=False):
        future=getattr(self,'_narrative_save_future',None)
        if future is None or (not wait and not future.done()):return
        self._narrative_save_future=None
        # Cool down after completion (including failure), not merely submission.
        self._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL
        try:
            snapshot,recovery_stamp,written,note,error=future.result()
            if written:
                self.project_stamp=snapshot['project_stamp']
                self._saved_project_content=project_content(snapshot['world'])
            if error is not None:
                raise OSError(error)
            self._saved_session_state=snapshot;self._recovery_stamp=recovery_stamp;self.last_session=None
            self.auto_status.set('Changes pending • autosave scheduled' if getattr(self,'_narrative_autosave_pending',False) else 'Autosaved '+time.strftime('%H:%M:%S')+note)
            if note:self.status.set('Project autosave'+note)
        except Exception as exc:
            # Keep the prior baseline so the next save retries. Never report
            # success if the recovery file could not be written.
            self._narrative_autosave_pending=True
            self.auto_status.set('Autosave failed • changes pending');self.status.set(str(exc));log.exception('Background project save failed')

    @timed("Autosave")
    def autosave(self):
        self._finish_narrative_autosave(wait=True)
        try:
            current=self.session_data()
            if current==self._saved_session_state and stamp(self.session_path)==self._recovery_stamp and not (self.project and stamp(self.project)==self.project_stamp and project_content(current['world'])!=self._saved_project_content):self._narrative_autosave_pending=False;return True
            world_text=None;note='';written=False
            if self.project and project_content(current['world'])!=self._saved_project_content:
                try:
                    self.world.validate()
                    if stamp(self.project)!=self.project_stamp:note=' • project changed on disk'
                    else:
                        with processing(self,'Autosaving project…'):
                            write_project(self.project,current['world'],expected=self.project_stamp,previous_content=self._saved_project_content)
                            self.project_stamp=stamp(self.project);written=True
                except (ValueError,OSError) as e:note=' • recovery only';self.status.set(f'Project autosave deferred: {e}')
            self._write_recovery(self.session_data(),world_text,written,note)
            self._narrative_autosave_pending=False
            return True
        except (OSError,ValueError,TypeError) as e:
            self.auto_status.set('Autosave failed');self.status.set(f'Autosave failed: {e}');return False
        finally:
            self._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL
    def queue_project_autosave(self):
        # Metadata edits are already in memory and undoable. Let the existing
        # periodic autosave coalesce them, and explicit save/close still flushes.
        self._narrative_autosave_pending=True
        mark_editor_priority(self)
        self.auto_status.set('Changes pending • autosave scheduled')

    def autosave_tick(self):
        self.auto_timer=None
        self._finish_narrative_autosave()
        # Check the cheap monotonic deadline before inspecting or cloning any
        # project data. An edit never resets the deadline or starts a save.
        now=time.monotonic()
        remaining=getattr(self,'_next_autosave_check',0)-now
        if remaining>0:
            self.auto_timer=self.after(max(1,math.ceil(remaining*1000)),self.autosave_tick);return
        if getattr(self,'_narrative_save_future',None) is not None:
            self.auto_timer=self.after(2000,self.autosave_tick);return
        # Busy retries do not compare, detach, validate or write the project.
        if getattr(self,"_publish_busy",False) or interacting(self) or editor_priority(self) or getattr(self,'history_pending',None) is not None:
            self.auto_timer=self.after(2000,self.autosave_tick);return
        self._next_autosave_check=now+AUTOSAVE_INTERVAL
        if not self.recovery_changed():
            if getattr(self,'_narrative_autosave_pending',False):
                self._narrative_autosave_pending=False;self.auto_status.set('Autosave up to date')
            self.autosave_idle_skips+=1;self.autosave_deferred=None
        else:
            self.autosave_deferred=None
            self._start_narrative_autosave()
        self.auto_timer=self.after(AUTOSAVE_INTERVAL*1000,self.autosave_tick)
    def confirm(self):
        return messagebox.askyesno('Replace project?','Start or open a different project? The current session will be retained as the previous recovery snapshot. Use Save to keep a named copy.',parent=self)
    def character_save_ready(self):
        if getattr(self,"_publish_busy",False):
            self.status.set("Publishing in progress; wait for completion or cancel staging.");return False
        owner=getattr(self,'pending_character_save',None)
        if owner is None:return True
        self.status.set('Character assets are being saved. Finish or cancel the Workshop save first.')
        try:owner.lift()
        except tk.TclError:pass
        return False
    def save_world_allocations_for_publish(self):
        """Do not publish new FormIDs that could disappear on restart."""
        from world_allocation import ensure
        ensure(self.world)
        table=self.world.world_allocations
        if not table:return True
        saved=(self._saved_project_content or {}).get('shared',{}).get('world_allocations',{})
        if self.project and stamp(self.project)==self.project_stamp and saved==table:return True
        return self.save()

    def publish_ready(self):
        if not self.character_save_ready():return False
        records=getattr(self,'record_window',None)
        if records is not None and records.winfo_exists():
            records.properties.stash()
            if records.properties.drafts:
                records.lift();records.status.set('Save or discard property drafts before publishing.');return False
        studio=getattr(self,"gameplay_studio",None)
        if studio is not None and studio.winfo_exists() and (studio.dirty() or studio.attachment_pending()):
            studio.status.set("Save or discard your script draft before publishing.");studio.lift();self.status.set("Gameplay Studio has unsaved script edits.");return False
        explorer=getattr(self.workflows,"home_explorer",None)
        if explorer is not None and getattr(explorer,"rebuild_future",None) is not None:
            self.status.set("Finish or cancel the character asset rebuild before publishing.");return False
        return True
    def close_direct_character(self):
        win=self.direct_character_window
        if win is not None and win.winfo_exists():
            win.close()
            if win.winfo_exists():return False
        self.direct_character_window=None
        return True
    def leave_project(self,confirm_replace=True):
        if not self.character_save_ready():return False
        records=getattr(self,'record_window',None)
        if records is not None and records.winfo_exists() and not records.close():return False
        if confirm_replace and not self.confirm():return False
        if not self.close_gameplay_studio():return False
        self.locations.remember_tabs()
        if not self.close_direct_character():return False
        if not self.prepare_location_change():return False
        self.workflows.cancel_browser()
        travel=self.workflows.travel_connections
        if travel is not None and travel.winfo_exists():
            for child in travel.winfo_children():
                if isinstance(child,tk.Toplevel):child.destroy()
            travel.signature=None
        explorer=self.workflows.home_explorer
        if explorer is not None and explorer.winfo_exists():
            explorer.cancel_pending()
            for child in explorer.winfo_children():
                if isinstance(child,tk.Toplevel):child.destroy()
            explorer.signature=None
        if not self.autosave():self.error('Could not save recovery. Current project was not replaced.');return False
        try:backup_recovery(self.session_path,self.session_path.with_name('session.previous.ftt'))
        except OSError as e:self.error(e);return False
        for win in (getattr(self,'problems_window',None),getattr(self.shell,'palette',None),getattr(self,'project_navigator',None),getattr(self,'task_guide',None),getattr(self,'task_tutorial',None),getattr(self,'sound_studio',None),getattr(self,'texture_pack_window',None)):
            if win is not None and win.winfo_exists():win.destroy()
        if hasattr(self,'navigation_history'):self.navigation_history.reset()
        return True
    def new(self):
        from workflow_wizards import NewProjectDialog
        return NewProjectDialog.open(self)
    def new_named_project(self,name,folder):
        from ftt.projects.project_start import project_path,blank_world,is_pristine
        from project_store import write
        try:
            p=project_path(name,folder)
            if p.exists():raise ValueError('A project with this name already exists. Choose a different name or folder.')
            candidate=blank_world(name.strip());candidate.validate()
            if not self.leave_project(confirm_replace=bool(self.project) or not is_pristine(self.world)):return False
            write(p,candidate.__dict__,expected=None)
            self.world=candidate;self.project=p;self.project_stamp=stamp(p);self._saved_project_content=project_content(clone_world(candidate.__dict__))
            self.locations.reset();self.exterior_cameras={};self.clear_history();self.selected=None;self.pending=None;self.tool.set('Select');self.sync();self.locations.load_tabs(fresh=True)
            self.select_workflow('Home');self.remember_recent_project();self.finish_project_open('Created '+p.stem);return True
        except (OSError,ValueError) as exc:
            self.error(exc);return False
    @timed("Open project")
    def open_project(self, path=None):
        p=path if path is not None else filedialog.askopenfilename(filetypes=[('FTT projects','*.ftt *.nvfw.json'),('FTT project','*.ftt'),('Legacy JSON','*.json')]);
        if p:
            try:
                p=Path(p).resolve()
                with processing(self,'Reading and validating project…'):w,loaded_stamp=self.read_project(p)
                if not self.leave_project():return
                # Reuse the validated world unless the current-project flush or
                # an external editor changed the selected file meanwhile.
                with processing(self,'Opening project…'):
                    if stamp(p)!=loaded_stamp:w,loaded_stamp=self.read_project(p)
                    from project_store import is_container,migrate
                    if not is_container(p):
                        p=migrate(p,w.__dict__,expected=loaded_stamp);loaded_stamp=stamp(p)
                    self.world=w;self.locations.reset();self.exterior_cameras={};self.project=p;self.project_stamp=loaded_stamp;self._saved_project_content=project_content(clone_world(w.__dict__));self.clear_history();self.selected=None;self.pending=None;self.tool.set('Select');self.sync(draw=False);self.locations.load_tabs();self.request_redraw();self.remember_recent_project();self.finish_project_open(f'Opened {p}')
            except Exception as e:self.error(e)
    def finish_project_open(self, label):
        if self.autosave():
            self.startup_recovery_note='';self.status.set(label)
        else:
            self.startup_recovery_note='The named project is available, but session recovery could not be updated. Save your project and review the autosave error before closing.'
            self.status.set(label+' • recovery save failed')
        self.workflows.refresh()

    def remember_recent_project(self):
        if self.project:
            from startup_paths import remember_project
            try:
                remember_project(self.preferences_path,self.project)
                from ftt.projects.saved_projects import register
                register(self.preferences_path,self.project)
            except (OSError,ValueError):log.warning('Could not update recent projects',exc_info=True)
    @staticmethod
    def read_project(path):
        before=stamp(path);w=World.load(path,paged_terrain=True);w.validate()
        from paged_terrain import release_world_caches
        release_world_caches(w);after=stamp(path)
        if before is None or before!=after:raise OSError('Project changed while reading; please reopen it.')
        return w,after
    def save(self):
        if not self.character_save_ready():return False
        from ftt.projects.project_start import default_folder
        folder=default_folder(self.preferences_path)
        p=self.project or filedialog.asksaveasfilename(defaultextension='.ftt',filetypes=[('FTT project','*.ftt')],initialdir=str(folder) if folder.is_dir() else str(folder.parent));
        if not p:return False
        from background_publish import run_job,PublishCancelled
        from narrative_persistence import write_explicit
        try:
            self._finish_narrative_autosave(wait=True)
            self.settings();__import__("world_allocation").ensure(self.world,strict=False);p=Path(p).resolve();disk_stamp=stamp(p)
            from project_store import is_container
            legacy=bool(self.project and disk_stamp is not None and not is_container(p))
            unchanged=bool(self.project and not legacy and disk_stamp==self.project_stamp and disk_stamp is not None and project_content(self.world.__dict__)==self._saved_project_content)
            if self.project and disk_stamp!=self.project_stamp:
                if not messagebox.askyesno('File changed','The project changed on disk. Replace it with your current editor session?',parent=self):return False
            self.locations.remember_tabs()
            snapshot=clone_session(self.session_data())
            prior=self._saved_project_content if self._saved_project_content and disk_stamp==self.project_stamp else None
            previous=self._saved_session_state;recovery=self.session_path;recovery_stamp=self._recovery_stamp
            if unchanged and snapshot==previous and stamp(recovery)==recovery_stamp:
                self.remember_recent_project();self.status.set(f'Project already saved: {p}');return True
            def job(control):
                return write_explicit(snapshot,p,disk_stamp,prior,recovery,previous,recovery_stamp,legacy=legacy,unchanged=unchanged,control=control)
            saved,new_stamp,error=run_job(self,self,'Saving project…',job)
            self.project=Path(saved['project']);self.project_stamp=saved['project_stamp']
            self._saved_project_content=project_content(saved['world'])
            self.remember_recent_project()
            if error is not None:
                self._narrative_autosave_pending=True;self.auto_status.set('Recovery save failed • changes pending')
                self.error('Named project saved, but recovery could not be updated: '+error);return False
            self._saved_session_state=saved;self._recovery_stamp=new_stamp;self.last_session=None;self.startup_recovery_note=''
            pending=project_content(self.world.__dict__)!=self._saved_project_content
            self._narrative_autosave_pending=pending
            self.auto_status.set('Changes pending • autosave scheduled' if pending else 'Saved '+time.strftime('%H:%M:%S'))
            self.status.set(f'Project already saved: {self.project}' if unchanged else f'Saved {self.project}');return True
        except PublishCancelled:return False
        except Exception as e:self.error(e);return False
        finally:self._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL
    def close_gameplay_studio(self):
        studio=getattr(self,"gameplay_studio",None)
        if studio is not None and studio.winfo_exists():
            studio.close()
            if studio.winfo_exists():return False
        return True
    def close(self):
        if not self.character_save_ready():return False
        if not self.close_gameplay_studio():return False
        if not self.road_can_discard():return
        if self.locations.visible_original() and self.locations.original_editor and not self.locations.original_editor.confirm_leave():return
        if not self.close_direct_character():return
        travel=getattr(self,'travel_window',None)
        if travel is not None and travel.winfo_exists() and not travel.close():return
        records=getattr(self,'record_window',None)
        if records is not None and records.winfo_exists() and not records.close():return
        sky=getattr(self,'sky_window',None)
        if sky is not None and sky.winfo_exists() and not sky.close():return
        self.end_stroke()
        nav=getattr(self,'navigation_window',None)
        if nav and nav.winfo_exists():nav.end()
        self.locations.remember_tabs()
        if self.autosave():self.destroy()
        elif messagebox.askyesno('Autosave failed','Recovery could not be written. Exit anyway and risk losing changes?',parent=self):self.destroy()
    def restore_master(self):
        prefs=read_settings(self.preferences_path);saved=prefs.get('data_dir') or prefs.get('master_path')
        if isinstance(saved,str) and saved:
            p=Path(saved)
            try:valid=p.is_file() or (p.is_dir() and any(x.name.lower()=='falloutnv.esm' for x in p.iterdir()))
            except (OSError,ValueError):valid=False
            if valid:self.start_master_load(saved,automatic=True)
            else:
                self.master_status.set('Data folder moved or missing');self.status.set('Remembered Data folder not found. Select Data folder again.')
                self.loading.set('master','Failed','Remembered Data folder not found. Select Data folder again.')
                self.loading.set('assets','Skipped','Game data unavailable.');self.loading.set('records','Skipped','Game data unavailable.')
        else:
            self.loading.set('master','Skipped','No Data folder configured.');self.loading.set('assets','Skipped','Select Data folder to browse game assets.');self.loading.set('records','Skipped','Select Data folder to enable character editing.')
    def destroy(self):
        developer=getattr(self,'developer_diagnostics_window',None)
        if developer is not None and developer.winfo_exists():developer.shutdown()
        self.road_cancel_preview_job()
        self._finish_narrative_autosave(wait=True)
        if hasattr(self,'_narrative_save_executor'):self._narrative_save_executor.shutdown(wait=True)
        if hasattr(self,'locations'):self.locations.cancel_resume();self.locations.close_reference();self.locations.npcs.models.close()
        if hasattr(self,'workflows'):self.workflows.cancel_browser()
        if hasattr(self,'nvforever_console'):self.nvforever_console.shutdown()
        if hasattr(self,'processing_monitor'):self.processing_monitor.close()
        if hasattr(self,'hitch_probe'):self.hitch_probe.close()
        if hasattr(self,'loading'):self.loading.hide()
        if hasattr(self,'focus_view'):self.focus_view.close()
        original=getattr(getattr(self,'locations',None),'original_editor',None)
        if original:original.focus.close()
        travel=getattr(self,'travel_window',None)
        if travel is not None and travel.winfo_exists():travel.close(force=True)
        preview=getattr(self,'game_preview_window',None)
        if preview is not None and preview.winfo_exists():preview.destroy()
        navigation=getattr(self,'navigation_window',None)
        if navigation is not None and navigation.winfo_exists():navigation.close()
        indoor_nav=getattr(self,'interior_navigation_window',None)
        if indoor_nav is not None and indoor_nav.winfo_exists():indoor_nav.close()
        if hasattr(self,'tooltips'):self.tooltips.hide()
        sky=getattr(self,'sky_window',None)
        if sky is not None and sky.winfo_exists():
            if sky.timer is not None:sky.after_cancel(sky.timer);sky.timer=None
            sky.destroy()
        if self.redraw_timer is not None:self.after_cancel(self.redraw_timer);self.redraw_timer=None
        if getattr(self,'poll_timer',None) is not None:
            self.after_cancel(self.poll_timer); self.poll_timer=None
        if getattr(self,'auto_timer',None) is not None:
            self.after_cancel(self.auto_timer);self.auto_timer=None
        if self.gallery and self.gallery.winfo_exists():self.gallery.destroy()
        if hasattr(self,'preview_link'):self.preview_link.close()
        material=getattr(self,'pbr_window',None)
        if material is not None and material.winfo_exists():material.destroy()
        if self.interior_window and self.interior_window.winfo_exists():
            if self.interior_window.redraw_id is not None:self.interior_window.after_cancel(self.interior_window.redraw_id)
            self.interior_window.destroy();self.interior_window=None
        self.mesh_executor.shutdown(wait=False,cancel_futures=True)
        if self.view.direct:self.view.direct.close();self.view.direct=None
        if hasattr(self,'graphics_policy'):self.graphics_policy.close()
        if self.renderer:
            try:self.renderer.close()
            except Exception:pass
            self.renderer=None
        if hasattr(self,'locations'):self.locations.cancel_resume()
        super().destroy()
    def load_master(self):
        if self.master_loading:return
        prefs=read_settings(self.preferences_path);saved=prefs.get('data_dir') or prefs.get('master_path')
        from startup_paths import game_data_folder, detected_game_folders
        p=game_data_folder(saved)
        if p is None:p=next(iter(detected_game_folders()),None)
        initial={'initialdir':str(p)} if p else {}
        chosen=filedialog.askdirectory(title=f'Select {CURRENT_GAME.name} game or Data folder',parent=self,**initial)
        if chosen:
            data=game_data_folder(chosen)
            if data is None:
                messagebox.showerror('Game folder not found','Choose the Fallout: New Vegas installation or its Data folder. The Data folder must contain FalloutNV.esm.',parent=self)
                return
            self.start_master_load(str(data))
    def start_master_load(self,p,automatic=False,profile_paths=None,profile_connection=None):
        if not self.character_save_ready():return False
        if self.master_loading:return
        if not self.close_direct_character():return
        if not self.prepare_location_change():return
        if hasattr(self,'workflows'):self.workflows.cancel_browser()
        self.master_loading=True
        self.loading.future=None;self.loading.set('assets','Pending');self.loading.set('records','Pending');self.loading.set('master','Loading','Finding game plugin files…')
        for button in self.master_buttons:button.state(['disabled'])
        self.master_status.set('Indexing Data…'); self.status.set('Reading active MO2 profile locations (read-only)' if profile_paths is not None else 'Reading game and official DLC records (read-only)')
        from multiworld import project_edid
        profile_world=project_edid(self.world).casefold();events=self.events
        def job():
            try:
                master=load_data(p,profile_paths,report=lambda detail:events.put(('master_progress',detail,automatic)))
                if profile_connection is not None:master.location_profile_check=(p,profile_connection,profile_world,tuple(Path(f).resolve() for f in profile_paths))
                from interior_assets import InteriorCatalog
                events.put(('master_progress','Indexing interior asset library…',automatic))
                try:InteriorCatalog.cached(master)  # Build off the UI thread during game-data loading.
                except Exception:log.exception("Interior catalog prewarm failed; retry on opening editor")
                events.put(('master',master,automatic))
            except Exception as e:events.put(('error',str(e),automatic))
        threading.Thread(target=job,daemon=True).start()
    @timed("Background result delivery",lambda self:f"queued={self.events.qsize()}")
    def poll(self):
        # Bound work per event-loop turn; individual heavy results may still exceed the budget.
        start=time.perf_counter();processed=0
        try:
            while processed==0 or time.perf_counter()-start<.012:
                processed+=1
                kind,value,automatic=self.events.get_nowait()
                if kind=='master_progress':
                    self.loading.set('master','Loading',value);continue
                if kind=='land_texture':
                    epoch,tex,result=value
                    if epoch==self.mesh_epoch:
                        self.land_pending.discard(tex);self.land_cache[tex]=result
                        if len(self.land_cache)>24:self.land_cache.pop(next(iter(self.land_cache)))
                        self.request_redraw()
                    continue
                if kind=='mesh':
                    epoch,base,mesh,msg=value
                    if epoch==self.mesh_epoch:
                        self.mesh_pending.discard(base);self.store_mesh(base,mesh,msg)
                        a=self.current_asset()
                        if a and (a.id==base or a.id not in self.mesh_cache and a.id not in self.mesh_pending and a.id not in self.mesh_deferred):self.update_preview(a)
                        if self.gallery and self.gallery.winfo_exists():self.gallery.mesh_ready(base)
                        if self.preview_link.asset and self.preview_link.asset.id==base:self.preview_link.refresh_popup()
                        from world_gates import generated_exterior_objects
                        if any(o['base']==base for o in self.world.objects) or any(o['base']==base for o in generated_exterior_objects(self.world)) or (self.pending and self.pending.id==base and self.tool.get()=='Place'):self.request_redraw()
                        if self.interior_window and self.interior_window.winfo_exists():self.interior_window.mesh_ready(base)
                        if getattr(self,'locations',None) and self.locations.visible_original():
                            scene=self.locations.original_editor.scene
                            if hasattr(scene,'preview_link') and scene.preview_link:
                                if scene.gallery and scene.gallery.winfo_exists():scene.gallery.mesh_ready(base)
                                if scene.asset and scene.asset.id==base:scene.preview_link.refresh_popup()
                            if any(o['base']==base for o in scene.refs) or (getattr(scene,'asset',None) and scene.asset.id==base) or (getattr(scene,'ghost',None) and scene.ghost['base']==base):scene.schedule()
                    continue
                self.master_loading=False
                for button in self.master_buttons:button.state(['!disabled'])
                if kind=='master':
                    self.game_master=value;
                    self.loading.set('master','Warning' if value.dlc_errors else 'Done', '; '.join(value.dlc_errors) if value.dlc_errors else f'{len(value.loaded_masters)} master(s) loaded.')
                    self.loading.set('assets','Loading','Refreshing project assets, terrain, and the world preview.')
                    try:self.refresh_project_assets()
                    except (ValueError,TypeError,KeyError) as e:log.warning("Custom objects need attention: %s",e)
                    self.refresh_paint_panel();self.view.invalidate_terrain(); self.ensure_mesh_library(); self.pending=None; self.master_status.set(f'{len(value.loaded_masters)} masters / {len(value.entries):,}'); self.refresh_assets(); self.refresh_objects(); self.redraw(); self.status.set(f'Loaded {value.path}'+(' · MO2 profile locations active' if getattr(value,'location_profile',False) else ''))
                    try:update_settings(self.preferences_path,master_path=str(value.path),data_dir=str(getattr(value,'data_dir',value.path.parent)))
                    except OSError as e:self.status.set(f'Loaded master, but could not save its path: {e}')
                    self.loading.set('assets','Done',f'{len(value.entries):,} game entries available.')
                    self.locations.master_ready()
                    self.prewarm_records()
                    if value.dlc_errors:self.status.set('Some DLC skipped (see Game & NVForever setup): '+ '; '.join(value.dlc_errors));log.warning('DLC: '+'; '.join(value.dlc_errors))
                else:
                    self.master_status.set(f'{len(self.game_master.entries):,} records indexed' if self.game_master else 'Master load failed')
                    self.status.set(f'Master load failed: {value}. Use Data folder to retry.')
                    self.loading.set('master','Failed',value);self.loading.set('assets','Skipped','New game data not loaded.');self.loading.set('records','Skipped','New game data not loaded.')
                    if not automatic:self.error(value)
        except queue.Empty:pass
        self._finish_narrative_autosave()
        self.loading.tick()
        if hasattr(self,'workflows') and (self.workflows.active!='World Builder' or self.workflows.travel_visible()) and not getattr(self,'_publish_busy',False) and not interacting(self) and not editor_priority(self):
            # Explicit commits refresh immediately; idle polling is only a fallback.
            now=time.monotonic()
            if now>=getattr(self,'_next_workflow_refresh',0):
                self._next_workflow_refresh=now+.5;self.workflows.refresh()
        if hasattr(self,'asset_activity'):
            count=len(self.mesh_pending)+len(self.land_pending)
            text=f'Loading {count} asset(s)…' if count else ''
            if self.asset_activity.get()!=text:self.asset_activity.set(text)
        self.poll_timer=self.after(16 if not self.events.empty() else 100,self.poll)
    def require_master(self):
        if self.master_loading:
            self.status.set('FalloutNV.esm is still indexing. Wait for the record count.')
            return False
        if self.game_master is None:
            self.error('Select the game Data folder first')
            return False
        return True
    HISTORY_LIMIT=50
    @timed("Structural undo capture")
    def history_state(self):
        # Structural fallback only. Immutable asset strings are shared, not encoded.
        self.settings()
        return clone_world(self.world.__dict__)
    def update_history(self):
        from scene_toolbar import refresh_history_controls
        refresh_history_controls(self)
    def clear_history(self):
        self.end_stroke(commit=False);self.history_pending=None;self.undo.clear();self.redo.clear();self.update_history()
    @timed("Scene undo capture")
    def scene_history_state(self,slots):
        fields=('objects','interiors','door_links','route','extra_gates','arrival')
        scenes={}
        for slot in slots:
            data=self.world.__dict__ if slot==self.world.world_slot else self.world.other_worlds[str(slot)]
            scenes[slot]=copy.deepcopy({k:data[k] for k in fields})
        return SceneHistory(scenes,copy.deepcopy(self.world.cross_links))
    def snapshot_scene(self,label='Scene edit',slot=None):
        self.finish_edit()
        slots={self.world.world_slot} if slot is None else {self.world.world_slot,slot}
        self.history_pending=(label,self.scene_history_state(slots))
    @timed("Scoped undo capture")
    def snapshot_fields(self,label,fields=(),shared=()):
        self.finish_edit();self.settings()
        self.history_pending=(label,FieldHistory.capture(self.world,self.world.world_slot,fields,shared))
    def snapshot_project_fields(self,label,locations,shared=()):
        self.finish_edit();self.settings()
        self.history_pending=(label,ProjectFieldsHistory.capture(self.world,locations,shared))
    def commit_scoped_world(self,label,candidate):
        self.finish_edit();self.settings()
        self.history_pending=(label,ProjectFieldsHistory.difference(self.world,candidate))
        self.world=candidate;self.finish_edit()
    def snapshot_terrain_stroke(self,label,field):
        self.finish_edit()
        self.history_pending=(label,TerrainStrokeHistory(self.world.world_slot,field,{}))
    def snapshot(self,label='World edit'):
        self.finish_edit()
        self.history_pending=(label,self.history_state())
    def commit_record_registry(self,candidate):
        self.finish_edit()
        before=RecordRegistryHistory.capture(self.world)
        after=RecordRegistryHistory.capture(candidate)
        if before==after:return False
        after.swap(self.world)
        self.undo.append(('Edit project records',before));del self.undo[:-self.HISTORY_LIMIT];self.redo.clear()
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self.update_history();self.queue_project_autosave()
        return True

    @timed("NPC/quest commit and history")
    def commit_narrative(self,narrative,appearances,label,*,exclusions=None):
        self.finish_edit()
        w=self.world
        if w.narrative==narrative and w.project_characters==appearances and (exclusions is None or w.export_exclusions==exclusions):return False
        # Only these two project-global collections can be changed by the
        # narrative editor (including appearance migration/deletion).
        before=NarrativeHistory(copy.deepcopy(w.narrative),copy.deepcopy(w.project_characters),list(w.export_exclusions) if exclusions is not None else None)
        w.narrative=narrative;w.project_characters=appearances
        if exclusions is not None:w.export_exclusions=list(exclusions)
        self.undo.append((label,before));del self.undo[:-self.HISTORY_LIMIT];self.redo.clear()
        scene_changed=(before.narrative or {}).get('npcs',{})!=narrative.get('npcs',{}) or before.appearances!=appearances
        self._narrative_changed(scene_changed);return True

    def _narrative_changed(self,scene_changed=True):
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self._narrative_autosave_pending=True
        self.update_history();self.queue_project_autosave()
        if scene_changed and hasattr(self,'locations'):
            self.locations.refresh();self.locations.npcs.redraw()

    @timed("Character project commit and history")
    def commit_character_entry(self,collection,key,entry,label):
        # Only this project entry changes. Avoid serializing and compressing all
        # embedded textures, fitted outfits and terrain twice per character save.
        if collection not in ('project_characters','shared_bodies'):raise ValueError('Invalid character collection')
        self.finish_edit()
        entries=getattr(self.world,collection);before=entries.get(key)
        if before==entry:return False
        saved=CharacterEntryHistory(collection,key,copy.deepcopy(before))
        updated=dict(entries)
        if entry is None:updated.pop(key,None)
        else:updated[key]=entry
        setattr(self.world,collection,updated)
        self.undo.append((label,saved));del self.undo[:-self.HISTORY_LIMIT];self.redo.clear()
        self._character_entry_changed();return True
    def _character_entry_changed(self):
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self.update_history();self.queue_project_autosave()
        if hasattr(self,'locations'):
            self.locations.refresh();self.locations.npcs.redraw()

    def commit_export_selection(self,exclusions):
        from ftt.projects.project_start import implicit_exclusions
        exclusions=list(dict.fromkeys([*exclusions,*sorted(implicit_exclusions(self.world))]))
        self.finish_edit();before=list(self.world.export_exclusions)
        if before==exclusions:return
        self.world.export_exclusions=list(exclusions)
        self.undo.append(('Change export inclusion',ExportSelectionHistory(before)));del self.undo[:-self.HISTORY_LIMIT];self.redo.clear()
        self._export_selection_changed()
    def _export_selection_changed(self):
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self._narrative_autosave_pending=True;self.update_history();self.queue_project_autosave();self.workflows.refresh()
    def confirm_export_selection(self,parent):
        from ftt.narrative.voice_rights import review_audio
        if not self.world.export_exclusions:return review_audio(self.world,parent,messagebox.askyesno)
        from export_selection import plan
        from background_publish import run_project_check,PublishCancelled
        try:selected,warnings,errors=run_project_check(parent,self,"Checking export dependencies…",plan)
        except PublishCancelled:return False
        if errors:messagebox.showerror('Export dependencies','\n'.join(errors),parent=parent);return False
        if warnings and not messagebox.askyesno('Selective mod export','\n\n'.join(warnings)+'\n\nPublish selected content?',parent=parent):return False
        return review_audio(selected,parent,messagebox.askyesno)

    def set_original_area_included(self,cid,included):
        """Only original-area membership changes, never terrain or actor data."""
        from original_locations import include,exclude
        self.finish_edit()
        before=OriginalAreasHistory(copy.deepcopy(self.world.original_areas))
        changed=include(self.world,self.game_master,cid) if included else exclude(self.world,cid)
        if not changed:return False
        label='Add original location to project' if included else 'Remove original location from list'
        self.undo.append((label,before));del self.undo[:-self.HISTORY_LIMIT]
        self.redo.clear();self._original_area_changed();return True
    def _original_area_changed(self):
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self.update_history();self.queue_project_autosave()
        if getattr(self,'locations',None):self.locations.refresh()
        if getattr(self,'workflows',None):self.workflows.refresh()

    def validate_door_transforms(self):
        from ftt.travel.door_network import validate
        validate(self.world)
        from ftt.travel.original_home_links import validate as validate_home
        validate_home(self.world)
        from multiworld import validate_cross
        if self.world.cross_links:validate_cross(self.world)
    def prune_door_links(self):
        from ftt.travel.door_network import prune
        n=prune(self.world)
        from multiworld import prune as prune_cross
        if self.world.cross_links:prune_cross(self.world)
        return n
    @timed("World edit commit")
    def finish_edit(self):
        if self.history_pending is None:return
        label,before=self.history_pending;self.history_pending=None
        if isinstance(before,TerrainStrokeHistory):
            if not before.finish(self.world):return
        elif isinstance(before,(FieldHistory,ProjectFieldsHistory)):
            if not before.changed(self.world):return
        elif isinstance(before,SceneHistory):
            self.prune_door_links();self.refresh_travel_summary()
            # Compare live fields without creating a second detached scene.
            from edit_history import local
            if before.cross_links==self.world.cross_links and all(all(local(self.world,slot)[k]==v for k,v in fields.items()) for slot,fields in before.scenes.items()):return
        else:
            self.prune_door_links();self.refresh_travel_summary();self.settings()
            if before==self.world.__dict__:return
        # No-op gestures do not consume history or discard redo.
        self.workspace_revision=getattr(self,'workspace_revision',0)+1
        self.undo.append((label,before));del self.undo[:-self.HISTORY_LIMIT]
        if hasattr(self,'locations') and not isinstance(before,TerrainStrokeHistory) and not (isinstance(before,FieldHistory) and not before.shared and set(before.fields)<= {'paint','heights','water','roads','texture','navigation'}):self.locations.refresh()
        self.redo.clear();self.update_history();self.queue_project_autosave()
    def history_shortcut(self,event,action):
        # Do not undo world edits while typing in a field or interacting with a modal dialog.
        from hotkeys import is_text_input
        if is_text_input(event.widget):
            # A readonly selector is not a text editor.
            if event.widget.winfo_class()!='TCombobox' or not event.widget.instate(['readonly']):return
        ref=getattr(getattr(self,'locations',None),'reference',None)
        if ref is not None and str(event.widget).startswith(str(ref)+'.'):return 'break'
        grab=self.grab_current()
        if grab is not None and grab.winfo_toplevel() is not self:return
        action();return 'break'
    def restore_history(self,source,dest,verb):
        self.end_stroke()
        if not source:
            self.status.set('Nothing to '+verb.lower());return
        label,data=source[-1]
        if isinstance(data,(RecordRegistryHistory,ProjectFieldsHistory)):
            current=data.swap(self.world);source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            self.workspace_revision=getattr(self,'workspace_revision',0)+1
            self.sync()
            if isinstance(data,ProjectFieldsHistory) and 'original_areas' in data.shared:self.workflows.refresh()
            self.update_history();self.queue_project_autosave();self.status.set(f'{verb}: {label}');return
        if isinstance(data,(FieldHistory,TerrainStrokeHistory)):
            road_history=isinstance(data,FieldHistory) and 'roads' in data.fields and data.slot==self.world.world_slot and self.road_window is not None
            if road_history and not self.road_can_discard():return
            current=data.swap(self.world)
            if road_history:self.road_reset_draft()
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            self.workspace_revision=getattr(self,'workspace_revision',0)+1
            fields={data.field} if isinstance(data,TerrainStrokeHistory) else set(data.fields)
            if fields & {'paint','heights','texture','roads'} and data.slot==self.world.world_slot:self.view.invalidate_terrain()
            if 'size' in fields and data.slot==self.world.world_slot:self.view.reset(self.world)
            # Terrain-only history avoids rebuilding the asset catalog and tabs.
            if not getattr(data,'shared',{}) and fields <= {'paint','heights','water','texture','roads','navigation'}:
                if data.slot==self.world.world_slot:
                    self.refresh_paint_panel();self.refresh_water_panel()
                    self.texture_text.set(f'LTEX {self.world.texture:08X}' if self.world.texture else 'Automatic vanilla ground texture')
                    self.request_redraw()
            else:self.sync()
            self.update_history();self.queue_project_autosave();self.status.set(f'{verb}: {label}');return
        if isinstance(data,SceneHistory):
            current=self.scene_history_state(data.scenes)
            for slot,fields in data.scenes.items():
                target=self.world.__dict__ if slot==self.world.world_slot else self.world.other_worlds[str(slot)]
                target.update(copy.deepcopy(fields))
            self.world.cross_links=copy.deepcopy(data.cross_links)
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            self.workspace_revision=getattr(self,'workspace_revision',0)+1
            self.selected=None;self.generated_selection=None
            self.refresh_travel_summary();self.update_history();self.queue_project_autosave()
            self.refresh_objects();self.locations.refresh()
            win=self.interior_window
            if win and win.winfo_exists():win.reconcile_workspace()
            self.request_redraw();self.status.set(f'{verb}: {label}');return
        if isinstance(data,NarrativeHistory):
            w=self.world;current=NarrativeHistory(copy.deepcopy(w.narrative),copy.deepcopy(w.project_characters),list(w.export_exclusions) if data.exclusions is not None else None)
            w.narrative=copy.deepcopy(data.narrative);w.project_characters=copy.deepcopy(data.appearances)
            if data.exclusions is not None:w.export_exclusions=list(data.exclusions)
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            scene_changed=(current.narrative or {}).get('npcs',{})!=(w.narrative or {}).get('npcs',{}) or current.appearances!=w.project_characters
            self._narrative_changed(scene_changed);self.workflows.refresh();self.status.set(f'{verb}: {label}');return
        if isinstance(data,CharacterEntryHistory):
            entries=getattr(self.world,data.collection);current=CharacterEntryHistory(data.collection,data.key,copy.deepcopy(entries.get(data.key)))
            updated=dict(entries)
            if data.entry is None:updated.pop(data.key,None)
            else:updated[data.key]=copy.deepcopy(data.entry)
            setattr(self.world,data.collection,updated)
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            self._character_entry_changed();self.status.set(f'{verb}: {label}');return
        if isinstance(data,ExportSelectionHistory):
            current=ExportSelectionHistory(list(self.world.export_exclusions));self.world.export_exclusions=list(data.exclusions)
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT];self._export_selection_changed();self.status.set(f'{verb}: {label}');return
        if isinstance(data,OriginalAreasHistory):
            current=OriginalAreasHistory(copy.deepcopy(self.world.original_areas))
            self.world.original_areas=copy.deepcopy(data.areas)
            source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
            self._original_area_changed();self.status.set(f'{verb}: {label}')
            if self.locations.visible_original() and self.locations.original_editor:self.locations.original_editor.reconcile()
            return
        current=self.history_state()
        restored=World(**clone_world(data))
        restored.runtime_results=self.world.runtime_results
        from world_allocation import preserve_history
        preserve_history(restored,self.world)
        old_size=self.world.dimensions;old_slot=self.world.world_slot
        if restored.world_slot!=old_slot:
            if self.grab_current() not in (None,self):
                self.status.set('Finish the active dialog before undoing an edit in another exterior.');return
            focus=self.focus_get()
            if focus and focus.winfo_toplevel() in tuple(getattr(self,k,None) for k in ('travel_window','interior_window','game_preview_window','navigation_window','interior_navigation_window')):
                self.status.set('Use World Builder Undo to change exterior.');return
            if not self.prepare_location_change():return
        if restored.world_slot!=old_slot and str(restored.world_slot) in self.world.other_worlds:
            from multiworld import switch
            current=clone_world(switch(self.world,restored.world_slot).__dict__)
        source.pop();dest.append((label,current));del dest[:-self.HISTORY_LIMIT]
        self.world=restored;self.selected=None;self.brush_p=None
        self.view.invalidate_terrain()
        # Keep the camera in place for normal edits; reframe only if map dimensions change.
        if old_size==restored.dimensions and old_slot==restored.world_slot:self.view.world_token=id(restored)
        else:self.view.reset(restored)
        self.sync();self.update_history();self.queue_project_autosave();self.status.set(f'{verb}: {label}')
        if self.workflows.active=='World Builder' and not self.workflows.travel_visible() and (self.locations.empty_active() or self.locations.empty.winfo_ismapped()):self.locations.resume()
        if self.locations.visible_original() and self.locations.original_editor:self.locations.original_editor.reconcile()
    def undo_action(self):self.restore_history(self.undo,self.redo,'Undo')
    def redo_action(self):self.restore_history(self.redo,self.undo,'Redo')
    def open_heightmap_tools(self):
        from terrain_heightmaps_ui import open_tools
        return open_tools(self)
    def open_cell_planner(self):
        from cell_planner_ui import open_planner
        return open_planner(self)
    def clear_region(self):
        self.view.region.clear();self.status.set('Showing all exterior references.');self.redraw()
    def expand_world(self):
        try:
            from world_capacity import parse_dimensions
            size,size_y=parse_dimensions(self.size.get())
            if self.road_window is not None and not self.road_can_discard():return
            candidate=expand_terrain(self.world,size,size_y)
            if not messagebox.askyesno('Expand terrain',f'Expand to {size} × {size_y} cells? Existing terrain and objects will be retained. New land extends north and east from the existing border.',parent=self):return
            self.snapshot_fields('Expand terrain',('size','size_y','heights','paint','roads')); self.world.size=candidate.size; self.world.size_y=candidate.size_y; self.world.heights=candidate.heights; self.world.paint=candidate.paint; self.world.roads=candidate.roads
            if self.road_window is not None:self.road_reset_draft()
            self.view.invalidate_terrain();self.view.reset(self.world);self.finish_edit();self.sync();self.status.set(f'Expanded to {size} × {size_y} cells; existing edits retained.')
        except Exception as e:self.error(e)
    def generate(self):
        if self.world.draft_anchor:self.status.set('Create an outdoor area first.');return
        try:
            from world_capacity import parse_dimensions
            s,sy=parse_dimensions(self.size.get()); seed=int(self.seed.get()); relief=int(self.relief.get()); self.settings(); nw=World(self.world.name,self.world.edid,s,seed,relief,size_y=None if s==sy else sy,texture=self.world.texture,route=copy.deepcopy(self.world.route),extra_gates=copy.deepcopy(self.world.extra_gates),arrival=copy.deepcopy(self.world.arrival),interiors=copy.deepcopy(self.world.interiors),custom_records=copy.deepcopy(self.world.custom_records),door_links=copy.deepcopy([l for l in self.world.door_links if l['a'][0]!=-1 and l['b'][0]!=-1]),world_slot=self.world.world_slot,other_worlds=self.world.other_worlds,cross_links=self.world.cross_links,next_world_slot=self.world.next_world_slot,world_allocations=self.world.world_allocations,project_characters=self.world.project_characters,shared_bodies=self.world.shared_bodies,narrative=self.world.narrative,original_areas=self.world.original_areas,export_exclusions=list(self.world.export_exclusions),runtime_results=self.world.runtime_results,pbr_materials=self.world.pbr_materials,variant_assets=self.world.variant_assets,global_textures=self.world.global_textures,texture_packs=self.world.texture_packs,record_registry=self.world.record_registry,environment=copy.deepcopy(self.world.environment),navi_export=self.world.navi_export)
            if (self.world.objects or self.world.paint or self.world.roads or self.world.water or self.world.navigation.get('cells')) and not messagebox.askyesno('Regenerate','Regenerating removes placed objects, landscape paint, water, saved roads and navigation meshes. Continue?',parent=self):return
            from interiors import validate as validate_interiors
            validate_interiors(nw)
            from ftt.travel.arrival import validate as validate_arrival
            validate_arrival(nw)
            from world_gates import validate_extra
            validate_extra(nw)
            self.snapshot('Generate terrain'); self.world=nw; self.prune_door_links(); self.selected=None; self.sync(); self.status.set('Terrain generated')
        except Exception as e:self.error(e)
    def refresh_assets(self):
        self.asset_page=0;self.asset_matches=[]
        if self.game_master:
            if self.catalog_master is not self.game_master:self.catalog=Catalog(self.game_master);self.catalog_master=self.game_master
            self.asset_matches=self.catalog.search(self.query.get(),self.kind.get(),self.show_helpers.get(),self.favorites,self.recent)
        self.render_asset_page()
    def render_asset_page(self):
        total=len(self.asset_matches);pages=max(1,(total+PAGE_SIZE-1)//PAGE_SIZE);self.asset_page=max(0,min(pages-1,self.asset_page));start=self.asset_page*PAGE_SIZE;self.asset_results=self.asset_matches[start:start+PAGE_SIZE];self.assets.delete(0,'end')
        for e in self.asset_results:self.assets.insert('end',(e.name+' — '+e.edid if e.name and e.name!=e.edid else e.edid or e.name or f'{e.typ} {e.id:08X}')+(f' [{e.source[:-4] if e.source.lower().endswith((".esm",".esp")) else e.source}]' if getattr(e,'source','FalloutNV.esm')!='FalloutNV.esm' else ''))
        if not self.game_master:msg='Select the Data folder to browse assets.'
        elif self.kind.get()=='Search all' and not self.query.get().strip():msg='Choose a category or enter a search term.'
        elif total:msg=f'{start+1:,}–{start+len(self.asset_results):,} of {total:,} assets'
        else:msg='No matching assets.'
        self.asset_count.set(msg);self.page_label.configure(text=f'{self.asset_page+1} / {pages}' if total else '');self.prev_page.state(['!disabled'] if self.asset_page>0 else ['disabled']);self.next_page.state(['!disabled'] if self.asset_page+1<pages else ['disabled']);self.asset_selected(follow=False)
        if self.gallery and self.gallery.winfo_exists():self.gallery.refresh()
    def turn_page(self,delta):self.asset_page+=delta;self.render_asset_page()
    def current_asset(self):
        sel=self.assets.curselection();return self.asset_results[sel[0]] if sel and sel[0]<len(self.asset_results) else None
    def ensure_mesh_library(self):
        variant_refs=(self.world.variant_assets if self.world.variant_assets else None,self.world.pbr_materials if self.world.variant_assets else None,self.world.texture_packs,self.world.global_textures)
        old_refs=getattr(self,'_variant_mesh_refs',(None,None,None,None))
        if self.game_master is self.mesh_master and all(a is b for a,b in zip(variant_refs,old_refs)):return
        self._variant_mesh_refs=variant_refs
        self.mesh_master=self.game_master;self.mesh_epoch+=1;self.mesh_cache.clear();self.mesh_deferred.clear();self.mesh_pending.clear();self.land_cache.clear();self.land_pending.clear();self.view.invalidate_terrain()
        data_dir=getattr(self.game_master,'data_dir',None)
        master_path=getattr(self.game_master,'path',None)
        if data_dir is None and master_path is not None:data_dir=Path(master_path).parent
        from texture_packs import catalog as pack_catalog
        try:sources=pack_catalog(self.world.texture_packs)
        except (ValueError,OSError) as exc:
            sources={};self.status.set(str(exc))
        self.mesh_library=MeshLibrary(data_dir,self.world.variant_assets,self.world.pbr_materials,sources,self.world.global_textures) if data_dir is not None else None
    def land_for(self,tex):
        self.ensure_mesh_library()
        if tex in self.land_cache:return self.land_cache[tex]
        path=tex if isinstance(tex,str) else getattr(self.game_master,'landscape_paths',{}).get(tex)
        if not path:return (None,None,'No diffuse texture path')
        if not self.mesh_library:return (path,None,'Load the game Data folder to preview textures')
        if tex not in self.land_pending and len(self.land_pending)<16:
            self.land_pending.add(tex);library=self.mesh_library;epoch=self.mesh_epoch;events=self.events
            def work():
                try:
                    raw=library.read_asset(path)
                    if len(raw)>24*1024*1024:raise ValueError('DDS exceeds terrain texture budget')
                    result=(path,raw,'')
                except Exception as e:result=(path,None,str(e))
                events.put(('land_texture',(epoch,tex,result),False))
            self.mesh_executor.submit(work)
        return (path,None,'Loading '+path)
    def switch_landscape(self):
        try:update_settings(self.preferences_path,land_textured=self.land_textured.get())
        except OSError:pass
        self.redraw()
    def store_mesh(self,base,mesh,msg):
        self.mesh_cache[base]=(mesh,msg);self.mesh_cache.move_to_end(base);self.mesh_deferred.discard(base)
        # Once a scene exceeds its budget, evicted models stay as selectable proxies
        # instead of generating an endless chain of parse/texture/redraw callbacks.
        while len(self.mesh_cache)>256 or (self.mesh_cache.geometry>1200000 or self.mesh_cache.texture_bytes>512*1024*1024) and len(self.mesh_cache)>1:
            old,_=self.mesh_cache.popitem(last=False);self.mesh_deferred.add(old)
    def scene_mesh_for(self,base,priority=False):
        self.ensure_mesh_library()
        if not priority and base in self.mesh_deferred and base not in self.mesh_cache:return None
        return self.mesh_for(base,True)
    def mesh_for(self,base,force=False):
        self.ensure_mesh_library()
        if base in self.mesh_cache:
            if force:self.mesh_cache.move_to_end(base)
            return self.mesh_cache[base][0]
        if not self.game_master or base in self.mesh_pending or len(self.mesh_pending)>=16:return None
        if not force and (len(self.mesh_cache)>=128 or self.mesh_cache.geometry>400000):return None
        a=self.game_master.entries.get(base)
        if not a or not a.model:self.store_mesh(base,None,'No NIF model path');return None
        if self.mesh_library is None:self.store_mesh(base,None,'Load the game Data folder to preview models');return None
        self.mesh_pending.add(base);library=self.mesh_library;epoch=self.mesh_epoch;events=self.events;model_path=a.model
        def work():
            try:mesh=library.load(model_path);msg=''
            except Exception as e:mesh=None;msg=str(e)
            events.put(('mesh',(epoch,base,mesh,msg),False))
        self.mesh_executor.submit(work);return None
    def update_preview(self,a):
        if hasattr(self,'preview_link'):self.preview_link.show(self.preview,a)
    def large_preview(self):
        return self.preview_link.open(self.current_asset())
    def asset_selected(self,e=None,follow=True):
        a=self.current_asset();self.asset_detail.set(f'{a.edid[:60]}{"…" if len(a.edid)>60 else ""}  [{a.typ} {a.id:08X}]\n{getattr(a,"source","FalloutNV.esm")}\n{("…"+a.model[-65:]) if len(a.model)>65 else (a.model or "No model path")}' if a else 'Select an asset to see its details');self.favorite_button.configure(text='Remove from favorites' if a and a.id in self.favorites else 'Add to favorites')
        if a and __import__('ftt.actors.actor_placement', fromlist=["*"]).is_actor_id(a.id):self.asset_detail.set(self.asset_detail.get()+'\nActor placement marker; actual appearance is resolved in game.')
        if a and a.typ=='LIGH':
            from lighting import description
            self.asset_detail.set(self.asset_detail.get()+"\n"+description(self.game_master,a.id))
        if a and a.typ=='DOOR':
            from ftt.travel.door_network import is_travel_door
            self.asset_detail.set(self.asset_detail.get()+('\nPlaceable door. Travel links are managed separately in Travel.' if is_travel_door(a) else '\nLocal interactive door; not a travel entrance.'))
        for b in (self.favorite_button,self.place_button):b.state(['!disabled'] if a else ['disabled'])
        self.preview_link.select(a,self.preview)
        if follow and self.gallery and self.gallery.winfo_exists():self.gallery.follow_asset(a)
    def persist_asset_lists(self):
        try:update_settings(self.preferences_path,favorite_assets=self.favorites,recent_assets=self.recent)
        except OSError as e:self.status.set(f'Could not save asset preferences: {e}')
    def toggle_favorite(self):
        a=self.current_asset()
        if a is None:return
        if a.id in self.favorites:self.favorites.remove(a.id)
        else:self.favorites.append(a.id)
        self.persist_asset_lists()
        if self.kind.get()=='Favorites':self.refresh_assets()
        else:
            self.asset_selected()
            if self.gallery and self.gallery.winfo_exists():self.gallery.refresh()
    def record_used(self,a):
        self.recent=[a.id]+[v for v in self.recent if v!=a.id];self.recent=self.recent[:100];self.persist_asset_lists()
        if self.kind.get()=='Recently used':self.refresh_assets()
    def placed_visual(self):
        from asset_visuals import open_selection_visual
        return open_selection_visual(self,self,lambda:entry_for(self,o['base']) if (o:=self.generated_object() or (self.world.objects[self.selected] if self.selected is not None and 0<=self.selected<len(self.world.objects) else None)) else None)
    def refresh_objects(self):
        if self.generated_selection is None and (set(self.selected_indices())!=self.selection or (self.selected is not None and self.selected not in self.selected_indices())):self.select_many(self.selected_indices(),self.selected)
        rows=[]
        from ftt.travel.door_network import pairs,is_door
        linked=set(pairs(self.world))|{tuple(l[s][1:]) for l in self.world.cross_links for s in ('a','b') if l[s][0]==self.world.world_slot}
        for i,o in enumerate(self.world.objects):
            if not layers.editable(self.world,o):continue
            e=self.game_master.entries.get(o['base']) if self.game_master else None;rows.append((('object',o['slot']),f'{o["slot"]:03} | {e.edid if e else hex(o["base"])}'+(f' [{layers.name(o)}]' if layers.name(o)!=layers.DEFAULT else '')+(' [linked]' if (-1,o['slot']) in linked else ' [unlinked door]' if is_door(self.game_master,o) else '')))
        from world_gates import generated_exterior_objects
        generated=list(generated_exterior_objects(self.world))
        self.generated_rows=[o['slot'] for o in generated]
        for o in generated:
            slot=o['slot'];e=self.game_master.entries.get(o['base']) if self.game_master else None
            rows.append((('gate',slot),f'{e.edid if e else hex(o["base"])} [generated entrance]'))
        if self.generated_selection in self.generated_rows:
            key=('gate',self.generated_selection);self.placed_objects.replace(rows,(key,),key);self.show_object();return
        self.generated_selection=None
        self.placed_objects.replace(rows,[('object',self.world.objects[i]['slot']) for i in self.selected_indices()],('object',self.world.objects[self.selected]['slot']) if self.selected is not None and self.selected<len(self.world.objects) else None)
        if self.selected is not None and self.selected<len(self.world.objects):self.show_object()
        else:self.obj_info.set('No object selected');self.sync_inline_transform()
        if self.selected is None:self.refresh_selection_actions()
    def refresh_selection_actions(self):
        generated=bool(self.generated_object());count=len(self.selected_indices())
        self.placed_objects.action_state(focus=generated or bool(count),preview=generated or count==1,duplicate=bool(count) and not generated,delete=bool(count) and not generated)
        from selection_copy_ui import refresh
        from ftt.travel.door_network import is_door
        o=self.world.objects[self.selected] if count==1 and self.selected is not None else None
        door=generated or is_door(self.game_master,o)
        from ftt.travel.door_network import pairs
        linked=generated or bool(door and ((-1,o['slot']) in pairs(self.world) or any((self.world.world_slot,-1,o['slot'])==tuple(l[side]) for l in self.world.cross_links for side in ('a','b'))))
        for b,enabled in ((self.ground_button,generated or count),(self.transform_button,generated or count),(self.door_button,door),(self.follow_button,linked),(self.array_button,count),(self.capture_button,count)):
            b.state(['!disabled'] if enabled else ['disabled'])
        refresh(self)
        from ftt.construction.construction_tools_ui import refresh as refresh_precision
        refresh_precision(self)
    def activate_tool_hotkey(self,name):
        if name=='Scatter':
            return self.scatter_dialog()
        if name=='Place':
            if self.current_asset():self.place_mode()
            elif self.pending:self.tool.set('Place')
            else:
                if self.tool.get()=='Place':self.tool.set('Select')
                self.right_tabs.select(0);self.status.set('Select an asset in the library first.');return
        elif name in SCULPT_TOOLS and name not in self.tool_buttons:self.tool.set(name)
        else:self.tool_buttons[name].invoke()
        self.canvas.focus_set()
    def shortcut_reference(self):show_reference(self)
    def place_mode(self):
        self.reference_group=None;self.reference_prefab=None
        self.reference_shape=None
        sel=self.assets.curselection()
        if not sel:return
        self.pending=self.asset_results[sel[0]];reset_rotation(self);self.placement_point=None;self.placement_alt=False; self.tool.set('Place');self.canvas.focus_set(); self.status.set(f'Place {self.pending.edid} · R rotate · Alt bypass snap · Esc cancel')
    @timed('Exterior tool switch')
    def placement_tool_changed(self,*_):
        mark_editor_priority(self)
        if self.tool.get()!='Road' and self.road_window is not None and self.right_tabs.select()==str(self.road_window):
            self.right_tabs.select(self.paint_panel if self.tool.get() in BRUSH_TOOLS else self.placed_panel if self.tool.get() in ('Select','Move','Rotate','Scale') else 0)
        if self.tool.get()!='Place':self.reference_group=None;self.reference_prefab=None
        if hasattr(self,'locations') and self.locations.npcs.active() and not self.locations.changing and self.tool.get()!='Select':self.locations.npcs.close()
        if self.tool.get()!='Place':self.placement_point=None
        # Toolbar layout and canvas Configure events share one settled redraw.
        if self.redraw_timer is not None:self.after_cancel(self.redraw_timer)
        self.redraw_timer=self.after(32,self.redraw)
    def toggle_lighting(self):
        try:update_settings(self.preferences_path,light_preview=self.light_preview.get(),night_lighting=self.night_lighting.get())
        except OSError as exc:self.status.set('Preview updated; could not save lighting preference: '+str(exc))
        self.request_redraw()
    def placement_candidate(self,p,alt=False):
        if not p or not self.pending:return None
        lim=self.world.size*4096-1e-4
        x,y=tuple(max(0,min(bound-1e-4,v)) for v,bound in zip(p,self.world.extent)) if alt else self.snap_xy(p)
        o=dict(base=self.pending.id,x=x,y=y,angle=self.placement_angle,offset=128. if self.pending.typ=='LIGH' else 0.,**preview_shape(self,self.pending.id))
        if not alt and not getattr(self,'reference_group',None):
            o['x'],o['y'],_=self.resolve_object_snap(o,*p)
        return o
    def rotate_placement(self,delta):
        if self.tool.get()=='Place':
            rotate_preview(self,delta or 15,self.rotate_axis.get());self.request_redraw();self.canvas.focus_set()
    def resolve_object_snap(self,o,x,y,axis_lock=None,alt=False,absolute_z=None):
        from ftt.construction.interior_snap import capture_distance
        def bounds(base):
            mesh=self.mesh_cache.get(base,(None,''))[0]
            return mesh.bounds if mesh and mesh.vertices else None
        grid=self.snap_step(self.grid_step) if self.grid_snap.get() and not alt else 0
        edge=capture_distance(self.snap_step(self.edge_step),self.view.camera.scale) if self.edge_snap.get() and not alt else 0
        return exterior_snap(self.world,o,x,y,bounds,grid,edge,axis_lock,absolute_z=absolute_z)
    def placement_key(self,e):
        if self.tool.get()=='Prefab':
            from placement import rotation_delta
            if e.keysym.lower()=='escape':self.prefab_cancel();return True
            delta=rotation_delta(e,self.angle_step.get() if self.angle_snap.get() else 0)
            if delta is not None:
                try:self.prefab_angle.set(str((self.prefab_options()[0]+delta)%360))
                except ValueError:pass
                return True
            if e.keysym.lower() in ('alt_l','alt_r'):
                self.placement_alt=True;self.prefab_preview(self.prefab_point);return True
            return False
        if self.tool.get()!='Place':return False
        k=e.keysym.lower()
        if k=='escape':self.tool.set('Select');self.placement_point=None;return True
        from placement import rotation_delta
        delta=rotation_delta(e,self.angle_step.get() if self.angle_snap.get() else 0)
        if delta is not None:
            self.rotate_placement(delta);return True
        if k in ('alt_l','alt_r'):
            self.placement_alt=True;self.request_redraw();return True
        return False
    def placement_release_key(self,e):
        if e.keysym.lower() in ('alt_l','alt_r') and self.placement_alt:
            self.placement_alt=False
            if self.tool.get()=='Prefab':self.prefab_preview(self.prefab_point)
            self.request_redraw()
    def map_ghost(self):
        self.canvas.delete('placement_ghost')
        o=self.view.ghost
        if o and self.mapbox:
            a,b,s=self.mapbox;x=a+o['x']/(self.world.size*4096)*s;y=b+s-o['y']/(self.world.height_cells*4096)*s
            self.canvas.create_oval(x-8,y-8,x+8,y+8,outline='#82c5f4',width=2,dash=(3,2),tags='placement_ghost')
            self.canvas.create_text(x+12,y-10,text=ghost_label(o),fill='#82c5f4',anchor='w',tags='placement_ghost')
    def draw_scene_overlays(self):
        """Build the complete overlay stack before the renderer presents the frame."""
        self.drawing_scene_overlays=True
        try:
            self.brush_outline(self.brush_p)
            self.water_overlay();self.water_hover(self.water_hover_point)
            self.road_preview();self.prefab_preview(self.prefab_point);self.interior_door_overlay()
            if hasattr(self,"locations"):self.locations.npcs.draw(self.canvas)
            from reference_scene import group_overlay
            group_overlay(self,self.view.ghost,"exterior")
            from ftt.construction.construction_tools_ui import overlay
            overlay(self)
        finally:self.drawing_scene_overlays=False
    def refresh_native_overlays(self):
        # Direct canvas mutations outside the draw pass must reach the native child.
        if self.view.direct and self.mode.get()=='3D terrain' and not self.drawing_scene_overlays:self.request_redraw()
    @timed("Exterior redraw",lambda self:f"{self.view.active_backend}; render={self.view.frame_ms:.1f} ms; stages={self.view.gpu_stats}; present={self.view.present_ms:.1f} ms")
    def redraw(self):
        if self.redraw_timer is not None:self.after_cancel(self.redraw_timer);self.redraw_timer=None
        if not hasattr(self,'canvas'):return
        nav=getattr(self,'navigation_window',None)
        if not self.stroke and not (nav and getattr(nav,'active',False)) and not (self.interior_window and self.interior_window.drag and self.interior_window.drag[0] in ('object','scrub','gizmo','group')):self.finish_edit()
        if hasattr(self,'workflows') and (self.workflows.active!='World Builder' or self.workflows.travel_visible() or self.locations.visible_interior() or self.locations.visible_original() or self.locations.empty_active()):
            if self.view.world_token!=id(self.world):self.view.reset(self.world)
            return
        region_active=self.mode.get()=='3D terrain' and self.view.region.active(self.world)
        if hasattr(self,'region_clear_button'):self.region_clear_button.state(['!disabled'] if region_active else ['disabled'])
        self.priority_mesh_base=self.world.objects[self.selected]['base'] if self.selected is not None and 0<=self.selected<len(self.world.objects) else None
        self.view.ghost=self.placement_candidate(self.placement_point,self.placement_alt) if self.tool.get()=='Place' else None
        if self.world.water:self.refresh_water_panel()
        c=self.canvas;c.delete('all'); w=self.world; cw=max(1,c.winfo_width()); ch=max(1,c.winfo_height()); h=w.heights; lo,hi=(v/8 for v in self.view.elevation_bounds(w));lo=int(lo);hi=int(hi);span=max(1,hi-lo)
        self.info.set(f'{w.size*w.height_cells} exterior cells\n{w.n} × {w.ny} height vertices\n{w.size*4096:,} × {w.height_cells*4096:,} game units\nElevation: {lo*8:,} – {hi*8:,}\n{len(w.objects)} placed objects\nArrival: {w.edid}_Arrival')
        def color(v,shade=1):
            t=(v-lo)/span; return '#%02x%02x%02x'%tuple(max(0,min(255,int(x*shade))) for x in (58+135*t,72+103*t,66+65*t))
        color.terrain_range=(lo,span)
        if self.mode.get()=='3D terrain':
            if self.use_direct.get() and not self.view.direct and not self.view.direct_error:self.configure_direct()
            self.mapbox=None; self.view.light_master=self.game_master;self.view.light_enabled=self.light_preview.get();self.view.light_ambient=.15 if self.night_lighting.get() else 1.;self.view.land_base=w.texture or getattr(self.game_master,'terrain_texture',0) or 0;self.view.land_textured=self.land_textured.get(); self.view.show_water=self.water_visible.get(); self.view.tool=self.tool.get(); self.view.rotate_axis=self.rotate_axis.get(); self.view.selection=set(self.selected_indices()); self.view.generated_selection=self.generated_selection; self.view.draw(c,w,self.selected,color,FG,ACC,self.wire.get()); label=self.view.active_backend+(' | '+self.renderer.driver if self.renderer and self.view.renderer and self.view.gpu_scene is not None else '');
            if self.render_label.get()!=label:self.render_label.set(label)
            from paged_terrain import PagedTerrain
            if isinstance(w.heights,PagedTerrain):
                stats=w.heights.stats();self.info.set(self.info.get()+f'\nTerrain cache: {stats["resident"]:,}/{stats["total"]:,} cells (max {stats["capacity"]})')
            self.land_status.set(getattr(self.view,'land_status','Landscape material colors') if self.view.gpu_scene is not None else 'Material colors (software viewport)')
            return
        self.view.region.clear()
        if self.view.direct:self.view.direct.hide()
        self.land_status.set('Material colors (map view)')
        margin=24; side=max(1,min(cw,ch)-2*margin); x0=(cw-side)/2;y0=(ch-side)/2; self.mapbox=(x0,y0,side); samples=min(64,max(w.n,w.ny)-1)
        from landscape import preview_weights
        for y in range(samples):
            for x in range(samples):
                iy=round(y*(w.ny-1)/samples); ix=round(x*(w.n-1)/samples); v=h[iy][ix]; c.create_rectangle(x0+x*side/samples,y0+(samples-y-1)*side/samples,x0+(x+1)*side/samples+1,y0+(samples-y)*side/samples+1,fill=vertex_color(w,ix,iy,color(v),self.paint_colors,weights=preview_weights(w,ix,iy,max(1,math.ceil((max(w.n,w.ny)-1)/samples)))),outline='')
        for i in range(w.size+1):
            t=i*side/w.size;c.create_line(x0+t,y0,x0+t,y0+side,fill='#83918a',stipple='gray50')
        for i in range(w.height_cells+1):
            t=i*side/w.height_cells;c.create_line(x0,y0+t,x0+side,y0+t,fill='#83918a',stipple='gray50')
        def pos(x,y):return x0+x/(w.size*4096)*side,y0+side-y/(w.height_cells*4096)*side
        if self.water_visible.get():
            for poly in wet_polygons(w,step=8 if w.size>4 else 4):c.create_polygon(*[v for x,y,z in poly for v in pos(x,y)],fill='#397d9d',outline='',tags='water')
        from ftt.travel.arrival import landing
        ax,ay=pos(*landing(w)[:2]);c.create_oval(ax-6,ay-6,ax+6,ay+6,fill=ACC,outline='white');c.create_text(ax+10,ay-10,text='Arrival',anchor='w',fill='white')
        for i,o in layers.rows(w):
            x,y=pos(o['x'],o['y']);c.create_rectangle(x-4,y-4,x+4,y+4,fill='#ffd78b' if i in self.selection else '#f1eee6',outline='#191e22')
        c.create_text(x0,y0-8,text='N ↑',anchor='sw',fill=FG);self.draw_scene_overlays();self.map_ghost()
    def travel_marker_click(self,event):
        if hasattr(self,"locations") and self.locations.npcs.active():return "break"
        # Preserve tool gestures; only Select mode can open a saved door marker.
        if self.tool.get()!='Select':return self.click(event)
        for item in reversed(self.canvas.find_overlapping(event.x-8,event.y-8,event.x+8,event.y+8)):
            for tag in self.canvas.gettags(item):
                if tag.startswith('gate-slot:'):self.open_arrival(int(tag.split(':')[1]));return 'break'
            if 'vanilla-gate' in self.canvas.gettags(item):self.open_arrival();return 'break'
        best=None
        for cell in self.world.interiors:
            for o in cell['objects']:
                link=o.get('link')
                if not link:continue
                x,y=link['x'],link['y']
                if self.mapbox:
                    a,b,side=self.mapbox;px=a+x/(self.world.size*4096)*side;py=b+side-y/(self.world.height_cells*4096)*side
                else:px,py,_=self.view.camera.project(x,y,self.world.height(x,y)+link['offset'])
                d=math.hypot(event.x-px,event.y-py)
                if d<=12 and (best is None or d<best[0]):best=(d,cell['slot'],o['slot'])
        if best:self.open_travel(best[1],best[2]);return 'break'
        from ftt.travel.door_network import is_door
        # Marker hit takes priority over an enclosing building's geometry.
        for item in reversed(self.canvas.find_overlapping(event.x-8,event.y-8,event.x+8,event.y+8)):
            for tag in self.canvas.gettags(item):
                if tag.startswith('door-slot:'):self.open_door_network((-1,int(tag.split(':')[1])));return 'break'
        hit=self.hit_object(event,self.coords(event))
        if hit is not None and is_door(self.game_master,self.world.objects[hit]):self.selected=hit;self.open_door_network((-1,self.world.objects[hit]['slot']));return 'break'
        return self.click(event)
    def interior_door_overlay(self):
        w=self.world;c=self.canvas
        from world_gates import gates,gate_view
        for slot,q,arr in gates(w):
            gw=gate_view(w,q,arr)
            from ftt.travel.arrival import anchor,landing
            from ftt.travel.door_network import vanilla_name
            x,y,off,_,_=anchor(gw);lx,ly,lz,la=landing(gw)
            if self.mapbox:
                a,b,side=self.mapbox;lim=w.size*4096;sx=a+x/lim*side;sy=b+side-y/w.extent[1]*side;px=a+lx/lim*side;py=b+side-ly/w.extent[1]*side
            else:
                sx,sy,_=self.view.camera.project(x,y,w.height(x,y)+off);px,py,_=self.view.camera.project(lx,ly,lz)
            if 0<sx<c.winfo_width() and 0<sy<c.winfo_height():
                from ftt.travel.landing_visual import draw_marker
                def gate_project(xx,yy,zz):
                    return (a+xx/lim*side,b+side-yy/w.extent[1]*side) if self.mapbox else self.view.camera.project(xx,yy,zz)
                draw_marker(c,gate_project,(x,y,w.height(x,y)+off),(lx,ly,lz,0,0,math.radians(la)),tag=f'gate-slot:{slot}');col='#e8c081';c.create_rectangle(sx-6,sy-9,sx+6,sy+9,outline=col,width=2,tags=('vanilla-gate',f'gate-slot:{slot}'));c.create_text(sx+10,sy+12,text='↔ '+vanilla_name(gw,self.game_master),anchor='w',fill=col,tags=('vanilla-gate',f'gate-slot:{slot}'))
        if not self.show_door_markers.get():return
        from ftt.travel.door_network import pairs,is_door,name,endpoint_landing
        from ftt.travel.landing_visual import draw_marker,transform
        def project(x,y,z):
            if self.mapbox:
                a,b,side=self.mapbox;lim=w.size*4096;return a+x/lim*side,b+side-y/w.extent[1]*side
            return self.view.camera.project(x,y,z)
        from ftt.travel.map_markers import draw as draw_map_markers
        draw_map_markers(c,project,w)
        from multiworld import endpoint
        linked=pairs(w)
        rows=layers.rows(w) if self.mapbox else self.view.frame_rows
        for _,o in rows:
            if not is_door(self.game_master,o):continue
            x,y=o['x'],o['y'];key=(-1,o['slot']);peer=linked.get(key);cross=endpoint(w,key)
            if self.mapbox:
                a,b,side=self.mapbox;sx=a+x/(w.size*4096)*side;sy=b+side-y/(w.height_cells*4096)*side
            else:sx,sy,_=self.view.camera.project(x,y,w.height(x,y)+o['offset'])
            if 0<sx<c.winfo_width() and 0<sy<c.winfo_height():
                col='#91d9ae' if peer or cross else '#e8c081';tag='door-slot:'+str(o['slot']);c.create_rectangle(sx-6,sy-9,sx+6,sy+9,outline=col,width=2,tags=('interior_door',tag));c.create_text(sx+10,sy-9,anchor='w',text=('↔ '+name(w,peer[0][0]) if peer else '↔ '+cross[0] if cross else 'Unlinked door'),fill=col,tags=('interior_door',tag))
                arr=cross[1] if cross else endpoint_landing(w,key)
                if arr:draw_marker(c,project,(x,y,w.height(x,y)+o['offset']),arr,tag='door-landing')
        for cell in w.interiors:
            for o in cell['objects']:
                l=o.get('link')
                if not l:continue
                x,y=l['x'],l['y']
                if self.mapbox:
                    a,b,side=self.mapbox;sx=a+x/(w.size*4096)*side;sy=b+side-y/(w.height_cells*4096)*side
                else:sx,sy,_=self.view.camera.project(x,y,w.height(x,y)+l['offset'])
                if 0<sx<c.winfo_width() and 0<sy<c.winfo_height():
                    c.create_rectangle(sx-5,sy-8,sx+5,sy+8,outline='#d6b4f4',width=2,tags='interior_door');c.create_text(sx+9,sy-8,anchor='w',text=l.get('label') or cell['name'],fill='#d6b4f4',tags='interior_door');z=w.height(x,y)+l['offset'];draw_marker(c,project,(x,y,z),transform(x,y,z,l['angle'],-l['distance'] if l.get('reverse_outside') else l['distance'],l.get('turn_outside',0)))
    def toggle_top_view(self):
        if self.mode.get()!='3D terrain':self.mode.set('3D terrain')
        self.view.camera.toggle_top();self.request_redraw();self.canvas.focus_set()
    def fit_view(self):
        self.view.region.clear();self.view.reset(self.world); self.mode.set('3D terrain'); self.redraw()
    def focus(self,x,y):
        self.mode.set('3D terrain'); self.view.camera.x=x; self.view.camera.y=y; self.view.camera.z=self.world.height(x,y); self.view.camera.zoom=max(1,max(self.world.dimensions)*1.2); self.redraw()
    def focus_arrival(self):
        from ftt.travel.arrival import landing
        self.focus(*landing(self.world)[:2])
    def focus_object(self):
        if len(self.selection)>1:
            items=self.selected_items();x,y,z=self.selection_pivot();self.focus(x,y);cam=self.view.camera;cam.z=z;cam.exaggeration=1;self.height_view.set('1×')
            span=max(600,*(2*math.dist((x,y,z),(o['x'],o['y'],self.world.height(o['x'],o['y'])+o['offset']))+600 for o in items));cam.zoom=max(.45,min(256,cam.extent/span*.85));self.redraw();return
        if self.selected is not None or self.generated_object():
            o=self.generated_object() or self.world.objects[self.selected]; self.focus(o['x'],o['y']); cam=self.view.camera;mesh=self.mesh_for(o['base'],True)
            cam.z=self.world.height(o['x'],o['y'])+o['offset'];cam.exaggeration=1;self.height_view.set('1×')
            if mesh:
                b=mesh.bounds;span=max(12,*(hi-lo for lo,hi in b))*o['scale'];cx,cy,cz=rotate_vertex(tuple((lo+hi)/2*o['scale'] for lo,hi in b),o.get('angle_x',0),o.get('angle_y',0),o['angle']);cam.x+=cx;cam.y+=cy;cam.z+=cz;cam.zoom=max(1,min(2048,cam.extent/span*.85))
            else:cam.zoom=max(cam.zoom,min(256,cam.extent/600))
            self.redraw()
    def sync_height_view(self):
        # Recovered cameras and location tabs cannot leave a hidden multiplier active.
        cam=self.view.camera
        if not self.focus_view.brush.terrain_drawer.opened or cam.exaggeration not in (1,2,4):cam.exaggeration=1
        self.height_view.set(f'{cam.exaggeration:g}×')
    def reset_height_view(self):
        changed=self.view.camera.exaggeration!=1
        self.view.camera.exaggeration=1;self.height_view.set('1×')
        if changed:self.request_redraw()
    def change_height(self,e=None):
        self.view.camera.exaggeration=float(self.height_view.get().rstrip('×'))
        self.sync_height_view();self.redraw()
    def camera_start(self,e,kind):
        if self.mode.get()=='3D terrain': self.camera_drag=(kind,e.x,e.y); self.clear_brush()
    def camera_motion(self,e):
        if self.camera_drag and self.mode.get()=='3D terrain':
            kind,x,y=self.camera_drag; self.camera_drag=(kind,e.x,e.y); cam=self.view.camera
            if kind=='orbit': cam.orbit(e.x-x,e.y-y)
            else: cam.pan(e.x-x,e.y-y)
            self.request_redraw()
    def camera_end(self,e=None):
        self.camera_drag=None
        if self.redraw_timer is not None:self.request_redraw()
    def zoom_view(self,e):
        if self.mode.get()!='3D terrain':return 'break'
        cam=self.view.camera; p=self.coords(e); factor=1.22 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1/1.22
        cam.zoom=max(.45,min(2048,cam.zoom*factor))
        if p:
            sx,sy,_=cam.project(*p,self.world.height(*p)); cam.pan(e.x-sx,e.y-sy)
        self.request_redraw(); return 'break'
    def coords(self,e):
        if self.mode.get()=='3D terrain':
            started=time.perf_counter();self.view.elevation_bounds(self.world);point=self.view.pick(self.world,e.x,e.y)
            if self.tool.get() in SCULPT_TOOLS:self.view.sculpt_pick_ms=(time.perf_counter()-started)*1000
            return point
        if not self.mapbox:return None
        x0,y0,s=self.mapbox; a=(e.x-x0)/s;b=1-(e.y-y0)/s
        if 0<=a<1 and 0<=b<1:return a*self.world.size*4096,b*self.world.height_cells*4096
    def brush_outline(self,p):
        self.canvas.delete('brush')
        if not p or self.tool.get() not in BRUSH_TOOLS+('Scatter',):return
        try:r=max(1,min(64,int((self.scatter_radius if self.tool.get()=='Scatter' else self.brush).get())))*128
        except ValueError:return
        points=[]; lim=self.world.size*4096
        for i in range(49):
            a=i*math.tau/48;x=max(0,min(lim,p[0]+r*math.cos(a)));y=max(0,min(self.world.extent[1],p[1]+r*math.sin(a)))
            if self.mode.get()=='3D terrain':points.extend(self.view.camera.project(x,y,self.world.height(x,y)+12)[:2])
            elif self.mapbox:
                x0,y0,s=self.mapbox;points.extend((x0+x/lim*s,y0+s-y/self.world.extent[1]*s))
        if len(points)>=4:self.canvas.create_line(*points,fill='#f2d19a',width=2,tags='brush')
    def clear_brush(self,e=None):
        old=self.brush_p;self.brush_p=None;old_water=self.water_hover_point;self.water_hover_point=None
        if self.placement_point is not None:self.placement_point=None;self.request_redraw()
        self.canvas.delete('brush');self.canvas.delete('water_hover');self.prefab_preview(None)
        if (old is not None or old_water is not None) and self.view.direct:self.request_redraw()
    def hover(self,e):
        if hasattr(self,"locations") and self.locations.npcs.active():return
        if self.camera_drag or self.transform_drag:return
        p=self.coords(e); old=self.brush_p; self.brush_p=p if self.tool.get() in BRUSH_TOOLS+('Scatter',) else None; self.brush_outline(p)
        if self.view.direct and (old is not None or self.brush_p is not None):self.request_redraw()
        if self.tool.get()=='Prefab':self.placement_alt=alt_pressed(getattr(e,'state',0));self.prefab_preview(p)
        old_water=self.water_hover_point;self.water_hover_point=p if self.tool.get() in ('Water','Dry','Sample water','Water height') else None
        self.water_hover(self.water_hover_point)
        if old_water!=self.water_hover_point:self.refresh_native_overlays()
        if self.tool.get()=='Place':
            old_candidate=self.placement_candidate(self.placement_point,self.placement_alt);self.placement_point=p;self.placement_alt=alt_pressed(getattr(e,'state',0))
            if old_candidate!=self.placement_candidate(p,self.placement_alt):self.request_redraw()
        if p:self.status.set(f'Cell {int(p[0]//4096)}, {int(p[1]//4096)}  |  X {p[0]:.0f}  Y {p[1]:.0f}  Z {self.world.height(*p):.0f}  |  {self.tool.get()}')
    def hit_object(self,e,p):
        if self.mode.get()=='3D terrain':
            hit=self.view.object_at(e.x,e.y);return hit if hit is not None and 0<=hit<len(self.world.objects) and layers.editable(self.world,self.world.objects[hit]) else None
        if not p or not self.world.objects or not self.mapbox:return None
        x,y=p;i=min((i for i,o in enumerate(self.world.objects) if layers.editable(self.world,o)),key=lambda i:math.hypot(self.world.objects[i]['x']-x,self.world.objects[i]['y']-y),default=None)
        if i is None:return None
        o=self.world.objects[i]
        return i if math.hypot(o['x']-x,o['y']-y)<max(self.world.extent)*12/self.mapbox[2] else None
    def click(self,e):
        # Picking needs the current scene; terrain brush clicks do not need to
        # synchronously flush a pending expensive render before applying a dab.
        # A deferred drag redraw can still be pending when the next press arrives.
        # Hit-test the handles actually displayed for this selection, not a frame
        # that would move those handles underneath the user's pointer.
        visible_handle = (self.tool.get()=='Move' and self.mode.get()=='3D terrain'
                          and self.selected is not None and not getattr(e,'state',0)&5
                          and self.view.tool=='Move' and self.view.world_token==id(self.world)
                          and getattr(self.view,'active_selection',set())==set(self.selected_indices())
                          and any(math.hypot(e.x-a[0],e.y-a[1])>10 and segment_distance(e.x,e.y,a,b)<MOVE_HANDLE_HIT
                                  for a,b,v,col in self.view.handles.values()))
        if self.redraw_timer is not None and not visible_handle and self.tool.get() not in BRUSH_TOOLS+('Water','Dry','Scatter'):self.redraw()
        self.canvas.focus_set();self.end_stroke()
        if hasattr(self,"locations") and self.locations.npcs.click(e):return "break"
        p=self.coords(e); tool=self.tool.get()
        if tool=='Road':self.road_pointer_down(e,p);return
        if tool in ('Water','Dry','Sample water','Water height'):self.water_click(p,tool);return
        if self.generated_click(e,p,tool):return
        if tool=='Select' or (tool in ('Move','Rotate','Scale') and getattr(e,'state',0)&5):
            hit=self.hit_object(e,p)
            for item in reversed(self.canvas.find_overlapping(e.x-4,e.y-4,e.x+4,e.y+4)):
                tags=self.canvas.gettags(item);tag=next((t for t in tags if t.startswith('door-slot:')),None)
                if tag:
                    hit=next((i for i,o in enumerate(self.world.objects) if o['slot']==int(tag.split(':')[1]) and layers.editable(self.world,o)),hit);break
            if getattr(e,'state',0)&5:self.toggle_selection(hit)
            else:self.selected=hit
            self.refresh_objects(); self.redraw();
            if self.selected is not None:self.right_tabs.select(self.placed_panel)
            return
        if tool in ('Move','Rotate','Scale') and self.mode.get()=='3D terrain' and self.selected is not None:
            o=self.world.objects[self.selected];cam=self.view.camera;cx,cy,z=self.selection_pivot();origin=cam.project(cx,cy,z)[:2]
            if tool=='Move':
                options=[(segment_distance(e.x,e.y,a,b),key,v) for key,(a,b,v,col) in self.view.handles.items() if math.hypot(e.x-a[0],e.y-a[1])>10]
                if options:
                    dist,key,vec=min(options)
                    if dist<MOVE_HANDLE_HIT:self.snapshot_scene('Move objects');self.transform_drag=(key,e.x,e.y,dict(o),vec,z);self.begin_group_drag();self.stroke=True;return
            elif abs(math.hypot(e.x-origin[0],e.y-origin[1])-30)<12 or self.hit_object(e,p) in self.selection:
                self.snapshot_scene(tool+' objects');self.transform_drag=(tool if tool=='Scale' else 'Rotate'+self.rotate_axis.get(),e.x,e.y,dict(o),origin,z);self.begin_group_drag();self.stroke=True;return
        if tool in ('Rotate','Scale'):
            hit=self.hit_object(e,p)
            if hit is not None and hit not in self.selection:self.selected=hit;self.refresh_objects();self.redraw()
            return
        if tool=='Move':
            hit=self.hit_object(e,p)
            if hit is not None and hit not in self.selection:self.selected=hit; self.refresh_objects(); self.redraw()
            if self.selected is not None and p:
                self.snapshot_scene('Move objects'); self.stroke=True;self.begin_group_drag()
                if hit is None:self.move_selected(p,alt_pressed(getattr(e,'state',0)))
                elif self.group_drag:
                    cx,cy,_=self.group_drag[2];self.group_grab=(cx-p[0],cy-p[1])
            return
        if not p:
            if tool in BRUSH_TOOLS:self.status.set('Brush must be over visible terrain. Zoom in or use Top view (T).')
            return
        x,y=self.snap_xy(p)
        if tool=='Prefab':self.prefab_place(p,alt_pressed(getattr(e,'state',0)));return
        if tool=='Place' and self.pending:
            if getattr(self,'reference_group',None):
                from reference_scene import place_group
                try:place_group(self,self.placement_candidate(p,alt_pressed(getattr(e,'state',0))),'exterior')
                except ValueError as exc:self.status.set(str(exc))
                return 'break'
            used={o['slot'] for o in self.world.objects}; slot=next((i for i in range(MAX_EXTERIOR_OBJECTS) if i not in used),None)
            if slot is None:return self.error('Object limit reached')
            candidate=self.placement_candidate(p,alt_pressed(getattr(e,'state',0)));self.snapshot_scene('Place object');self.world.objects.append(dict(slot=slot,**candidate)); self.record_used(self.pending); self.selected=len(self.world.objects)-1; self.refresh_objects(); self.redraw()
        elif tool=='Scatter':
            self.start_scatter(p)
        elif tool in ('Paint','Erase'):
            self.start_paint(p)
        elif tool in SCULPT_TOOLS:
            self.snapshot_terrain_stroke(tool+' terrain','heights'); self.stroke=True; self.flatten_height=round(self.world.height(*p)/8); self.sculpt_anchor=(*p,self.flatten_height); self.sculpt(p)
    def begin_group_drag(self):
        self.group_drag=(self.selected_indices(),[dict(o) for o in self.selected_items()],self.selection_pivot()) if len(self.selection)>1 else None
    def apply_group(self,translation=(0,0,0),rotation=(0,0,0),factor=1.,follow_ground=False,drag=False):
        ids,old,center=self.group_drag if drag and self.group_drag else (self.selected_indices(),self.selected_items(),self.selection_pivot())
        try:new=transform_group(self.world,old,center,translation,rotation,factor,follow_ground)
        except ValueError as e:self.status.set(str(e));return False
        if not drag:self.snapshot_scene('Group transform')
        previous=[dict(self.world.objects[i]) for i in ids]
        for i,o in zip(ids,new):
            self.world.objects[i].clear();self.world.objects[i].update(o)
        try:self.validate_door_transforms()
        except ValueError as e:
            for i,o in zip(ids,previous):self.world.objects[i].clear();self.world.objects[i].update(o)
            if not drag:self.history_pending=None
            self.status.set(str(e));return False
        self.show_object();self.request_redraw() if drag else self.redraw();return True
    def end_stroke(self,e=None,commit=True):
        painted=self.stroke and self.history_pending is not None and isinstance(self.history_pending[1],TerrainStrokeHistory) and self.history_pending[1].field=='paint'
        sculpted=self.view.end_sculpt()
        self.road_pointer_up()
        if hasattr(self,'geck_gesture'):self.geck_gesture=None
        self.stroke=False; self.generated_drag=None; self.flatten_height=None;self.sculpt_anchor=None;self.transform_drag=None;self.group_drag=None;self.group_grab=(0,0);self.scatter_stroke=None;self.scatter_saved=False;self.paint_previous=None;self.water_previous=None
        if commit:
            self.finish_edit()
            if painted:self.refresh_paint_panel()
            if sculpted or self.redraw_timer is not None:self.request_redraw()
    def move_selected(self,p,alt=False):
        if self.selected is None:return
        if len(self.selection)>1:
            cx,cy,_=self.group_drag[2] if self.group_drag else self.selection_pivot();x,y=self.snap_xy(tuple(v+d for v,d in zip(p,self.group_grab)),alt);self.apply_group((x-cx,y-cy,0),follow_ground=self.surface_snap.get() and not alt,drag=bool(self.group_drag));return
        o=self.world.objects[self.selected];previous=dict(o);o['x'],o['y'],_=self.resolve_object_snap(dict(o,offset=0) if self.surface_snap.get() and not alt else o,*p,alt=alt);
        if self.surface_snap.get() and not alt:o['offset']=0
        try:self.validate_door_transforms()
        except ValueError as e:o.clear();o.update(previous);self.status.set(str(e));return
        self.show_object();self.request_redraw()
    def drag(self,e):
        if hasattr(self,"locations") and self.locations.npcs.active():return "break"
        if self.tool.get()=='Road':self.road_pointer_drag(e);return
        if not self.stroke:return
        if self.generated_drag:self.drag_generated(e);return
        if self.transform_drag and self.selected is not None:
            alt=alt_pressed(getattr(e,'state',0));kind,x,y,old,vec,z=self.transform_drag;o=self.world.objects[self.selected];dx=e.x-x;dy=e.y-y;lim=self.world.size*4096-1e-4
            if self.group_drag:
                center=self.group_drag[2]
                if kind in ('X','Y','Z'):
                    i='XYZ'.index(kind);delta=axis_delta(vec,dx,dy);t=[0.,0.,0.];t[i]=self.snap_value(center[i]+delta,alt)-center[i];self.apply_group(tuple(t),follow_ground=kind!='Z' and self.surface_snap.get() and not alt,drag=True)
                elif kind.startswith('Rotate'):
                    r=[0.,0.,0.];r['XYZ'.index(kind[-1])]=snapped(dx*.7,self.snap_step(self.angle_step) if self.angle_snap.get() and not alt else 0);self.apply_group(rotation=tuple(r),drag=True)
                elif kind=='Scale':self.apply_group(factor=math.exp(max(-8,min(8,(dx-dy)/100))),drag=True)
                return
            previous=dict(o)
            if kind in ('X','Y','Z'):
                delta=axis_delta(vec,dx,dy)
                if kind in ('X','Y'):
                    x=old['x']+delta if kind=='X' else old['x'];y=old['y']+delta if kind=='Y' else old['y']
                    o['x'],o['y'],_=self.resolve_object_snap(dict(old,offset=0) if self.surface_snap.get() and not alt else old,x,y,'XY'.index(kind),alt=alt,absolute_z=None if self.surface_snap.get() and not alt else z)
                else:z=self.snap_value(z+delta,alt)
                o['offset']=0 if kind!='Z' and self.surface_snap.get() and not alt else max(-1000000,min(1000000,z-self.world.height(o['x'],o['y'])))
            elif kind.startswith('Rotate'):
                k=AXES[kind[-1]];o[k]=snapped(old.get(k,0)+dx*.7,self.snap_step(self.angle_step) if self.angle_snap.get() and not alt else 0)%360
            elif kind=='Scale':o['scale']=max(.01,min(10,old['scale']*math.exp(max(-8,min(8,(dx-dy)/100)))))
            try:self.validate_door_transforms()
            except ValueError as ex:o.clear();o.update(previous);self.status.set(str(ex));return
            self.show_object();self.request_redraw();return
        p=self.coords(e)
        if p and self.tool.get() in ('Water','Dry'):self.water_dab(p)
        elif p and self.tool.get()=='Scatter':self.paint_scatter(p)
        elif p and self.tool.get() in ('Paint','Erase'):self.paint_dab(p)
        elif p and self.tool.get() in SCULPT_TOOLS: self.sculpt(p)
        elif p and self.tool.get()=='Move':self.move_selected(p,alt_pressed(getattr(e,'state',0)))
    def save_scatter_prefs(self):
        try:update_settings(self.preferences_path,scatter_assets=self.scatter_ids,scatter_settings=asdict(self.scatter_settings),scatter_radius=self.scatter_radius.get(),scatter_power=self.scatter_power.get())
        except OSError as e:self.status.set(str(e))
    def valid_scatter_ids(self):
        if not self.game_master:return []
        return [i for i in self.scatter_ids if (e:=self.game_master.entries.get(i)) and e.typ in SCATTER_TYPES]
    def add_scatter_asset(self):
        a=self.current_asset()
        if not a or a.typ not in SCATTER_TYPES:
            self.status.set('Select a static, static collection or tree to scatter.');return
        if a.id not in self.scatter_ids:self.scatter_ids.append(a.id);self.save_scatter_prefs()
        self.status.set(f'{a.edid} in scatter palette ({len(self.scatter_ids)} assets)')
    def scatter_dialog(self):
        from ftt.construction.scatter_ui import open_scatter
        return open_scatter(self)
    def start_scatter(self,p):
        bases=self.valid_scatter_ids()
        if not bases:
            self.status.set('Add static assets or trees to the scatter palette first.');return
        self.scatter_stroke=ScatterStroke(self.world,bases,self.scatter_settings);self.scatter_saved=False;self.stroke=True;self.paint_scatter(p)
    def paint_scatter(self,p):
        if not self.scatter_stroke or self.scatter_stroke.world is not self.world:return
        batch=self.scatter_stroke.paint(p,max(1,min(64,int(self.scatter_radius.get())))*128,max(1,min(20,int(self.scatter_power.get()))))
        if batch:
            if not self.scatter_saved:self.snapshot_scene('Scatter objects');self.scatter_saved=True;self.selected=None
            self.world.objects.extend(batch);self.refresh_objects();self.brush_p=p;self.request_redraw();self.status.set(f'Scatter: +{len(batch)} objects • {len(self.world.objects)}/{MAX_EXTERIOR_OBJECTS:,} placed')
        else:self.status.set('Scatter: object limit reached' if not self.scatter_stroke.remaining else 'Scatter: no additional valid positions')
    @timed("Terrain sculpt dab")
    def sculpt(self,p):
        try:
            started=time.perf_counter();changed_bounds=[]
            journal=self.history_pending[1] if self.history_pending else None
            count=sculpt_dab(self.world,p,self.tool.get(),int(self.brush.get()),int(self.strength.get()),
                anchor=self.sculpt_anchor,heading=float(self.ramp_heading.get()),grade=float(self.ramp_grade.get()),
                terrace=float(self.terrace_step.get()),remember=journal.remember if isinstance(journal,TerrainStrokeHistory) else None,changed_bounds=changed_bounds)
        except ValueError as exc:self.status.set(str(exc));return
        if count:
            if self.stroke:
                r=max(1,min(64,int(self.brush.get())));x,y=(v/128 for v in p)
                self.view.sculpt_changed(self.world,changed_bounds,(math.floor(x-r),math.floor(y-r),math.ceil(x+r),math.ceil(y+r)))
            else:self.view.invalidate_terrain()
            self.request_redraw()
        self.view.sculpt_ms=(time.perf_counter()-started)*1000;self.view.sculpt_vertices=count
        self.brush_p=p
    def object_select(self,e=None):
        sel=self.placed_objects.selection();generated=[key[1] for key in sel if key[0]=='gate']
        if generated:
            self.select_generated(generated[-1]);return
        indices={('object',o['slot']):i for i,o in enumerate(self.world.objects)}
        self.select_many([indices[k] for k in sel if k in indices],indices.get(self.placed_objects.active()));self.refresh_objects();self.redraw()
    def show_object(self):
        self.sync_inline_transform();self.refresh_selection_actions()
        o=self.generated_object()
        if o:
            self.obj_info.set(f'Generated entrance (linked)\nX {o["x"]:.1f} Y {o["y"]:.1f}\nGround offset {o["offset"]:.1f}\nRotation Z {o["angle"]:.1f}°\nMove or Rotate; edit connection in Travel.');return
        if self.selected is None:self.obj_info.set('No object selected');return
        if len(self.selection)>1:
            x,y,z=self.selection_pivot();self.obj_info.set(f'{len(self.selection)} objects selected\nGroup pivot: X {x:.0f} Y {y:.0f} Z {z:.0f}\nTransforms affect the entire selection');return
        from selection_copy_ui import name
        o=self.world.objects[self.selected];self.obj_info.set(f'{name(self.game_master,o)}\nX {o["x"]:.0f}  Y {o["y"]:.0f}\nZ {self.world.height(o["x"],o["y"])+o["offset"]:.0f}  Offset {o["offset"]:.0f}\nRotation X {o.get("angle_x",0):.1f}° Y {o.get("angle_y",0):.1f}° Z {o["angle"]:.1f}°\nScale {o["scale"]:.2f}')
        from lighting import description
        light_info=description(self.game_master,o['base'])
        if light_info:self.obj_info.set(self.obj_info.get()+"\n"+light_info)
    def snap_ground(self):
        if (o:=self.generated_object()):
            self.snapshot_scene('Snap entrance to ground');self.apply_generated(o['slot'],dict(o,offset=0));return
        if self.selected is None:return
        self.snapshot_scene('Snap to ground');
        for o in self.selected_items():o['offset']=0
        self.show_object();self.redraw()
    def save_construction_prefs(self,e=None):
        update_settings(self.preferences_path,grid_snap=self.grid_snap.get(),angle_snap=self.angle_snap.get(),grid_step=self.grid_step.get(),angle_step=self.angle_step.get(),surface_snap=self.surface_snap.get(),edge_snap=self.edge_snap.get(),edge_step=self.edge_step.get());self.request_redraw()
    @staticmethod
    def snap_step(var):
        try:
            n=float(var.get());return n if math.isfinite(n) and n>0 else 0
        except ValueError:return 0
    def snap_value(self,v,alt=False):return snapped(v,self.snap_step(self.grid_step)) if self.grid_snap.get() and not alt else v
    def snap_xy(self,p,alt=False):
        lim=self.world.size*4096-1e-4
        return tuple(max(0,min(bound-1e-4,self.snap_value(v,alt))) for v,bound in zip(p,self.world.extent))
    def add_copies(self,count,dx,dy,dz,turn=0,follow_ground=True):
        if self.selected is None:return False
        multiple=len(self.selection)>1
        new=group_copies(self.world,self.selected_items(),count,dx,dy,dz,turn,follow_ground) if multiple else copies(self.world,self.world.objects[self.selected],count,dx,dy,dz,turn,follow_ground)
        self.snapshot_scene('Duplicate objects' if count==1 else 'Linear array');start=len(self.world.objects);self.world.objects.extend(new)
        if multiple:self.select_many(range(start,len(self.world.objects)))
        else:self.selected=len(self.world.objects)-1
        self.refresh_objects();self.redraw();self.status.set(f'Created {len(new)} object copies');return True
    def duplicate_object(self):
        if self.generated_object():self.status.set('Create another entrance in Travel.');return
        if self.selected is None:return
        o=self.world.objects[self.selected];step=self.snap_step(self.grid_step) if self.grid_snap.get() else 128;step=step or 128
        dx=step if max(i['x'] for i in self.selected_items())+step<self.world.size*4096 else -step
        try:self.add_copies(1,dx,0,0,follow_ground=len(self.selection)==1)
        except ValueError as e:self.error(e)
    def array_dialog(self):
        from ftt.construction.assembly_ui import array_dialog
        return array_dialog(self,self,ground=True)
    def delete_object(self):
        if self.generated_object():self.status.set('Remove generated entrances through Travel to disconnect both doors.');return
        if self.selected is None:return
        from ftt.gameplay.script_references import require_not_targeted
        try:require_not_targeted(self.world,[o for i,o in enumerate(self.world.objects) if i in self.selection])
        except ValueError as exc:self.error(exc);return
        self.snapshot_scene('Delete objects');self.world.objects[:]=[o for i,o in enumerate(self.world.objects) if i not in self.selection];self.prune_door_links();self.selected=None;self.refresh_objects();self.redraw()
    def group_transform_dialog(self):
        d=EditorWindow(self);d.title('Group transform');d.configure(bg=BG);d.grab_set();vs=[]
        for i,(label,value) in enumerate([('Move X','0'),('Move Y','0'),('Move Z','0'),('Rotate X (°)','0'),('Rotate Y (°)','0'),('Rotate Z (°)','0'),('Scale multiplier','1')]):
            ttk.Label(d,text=label).grid(row=i,column=0,padx=10,pady=5,sticky='w');v=tk.StringVar(value=value);vs.append(v);ttk.Entry(d,textvariable=v).grid(row=i,column=1,padx=10)
        ttk.Label(d,text='Relative to the center of the selection. Preserves absolute elevation unless moved vertically.',wraplength=310).grid(row=7,columnspan=2,pady=5)
        def apply():
            try:
                v=[float(i.get()) for i in vs]
                if self.apply_group(tuple(v[:3]),tuple(v[3:6]),v[6]):d.destroy()
                else:self.error(self.status.get())
            except (ValueError,OverflowError) as e:self.error(e)
        self.button(d,'Apply',apply).grid(row=8,columnspan=2,pady=8)
    def inline_object(self):
        if self.generated_selection is not None or len(self.selection)!=1 or self.selected is None or not 0<=self.selected<len(self.world.objects):return None
        return self.world.objects[self.selected]
    def sync_inline_transform(self):
        if not hasattr(self,'inline_vars') or self.inline_drag:return
        from transform_fields_ui import enable_transform
        o=self.inline_object()
        for k,v in self.inline_vars.items():v.set(str(o.get(k,0)) if o else '')
        enable_transform(self.inline_fields,self.inline_apply,bool(o))
    def apply_inline_transform(self):
        o=self.inline_object()
        if not o or self.locations.visible_original() or self.locations.visible_interior():return
        try:
            vals={k:float(v.get()) for k,v in self.inline_vars.items()};lim=self.world.size*4096
            if not all(map(math.isfinite,vals.values())) or not (0<=vals['x']<lim and 0<=vals['y']<self.world.extent[1] and .01<=vals['scale']<=10):raise ValueError('Invalid transform')
            if all(vals[k]==o.get(k,0) for k in vals):return
            self.snapshot_scene('Object transform');old=dict(o);o.update(vals)
            try:self.validate_door_transforms()
            except ValueError:o.clear();o.update(old);self.history_pending=None;raise
            self.finish_edit();self.refresh_objects();self.redraw();self.canvas.focus_set()
        except ValueError as e:self.status.set(str(e));self.sync_inline_transform()
    def scrub_start(self,e,key):
        o=self.inline_object()
        if not o or self.inline_drag:return 'break'
        self.inline_drag=(self.world.world_slot,o['slot'],key,e.x_root,o.get(key,0));return 'break'
    def scrub_move(self,e):
        if not self.inline_drag:return
        from placement import scrub_value
        _,_,key,start,old=self.inline_drag;value=scrub_value(key,old,e.x_root-start,e.state,self.view.camera.extent) if e.x_root!=start else old
        self.inline_vars[key].set(f'{value:.8g}');return 'break'
    def scrub_end(self,e=None):
        if not self.inline_drag:return
        world,slot,*_=self.inline_drag;self.inline_drag=None;o=self.inline_object()
        if o and self.world.world_slot==world and o['slot']==slot:self.apply_inline_transform()
        self.sync_inline_transform();return 'break'
    def transform(self):
        if self.generated_object():return self.generated_transform_dialog()
        if self.selected is None:return
        if len(self.selection)>1:return self.group_transform_dialog()
        o=self.world.objects[self.selected];d=EditorWindow(self);d.title('Object transform');d.configure(bg=BG);d.grab_set(); vs={}
        for i,k in enumerate(('x','y','offset','angle_x','angle_y','angle','scale')):
            ttk.Label(d,text={'angle_x':'Rotation X (°)','angle_y':'Rotation Y (°)','angle':'Rotation Z (°)'}.get(k,k.title())).grid(row=i,column=0,padx=10,pady=5);v=tk.StringVar(value=str(o.get(k,0)));vs[k]=v;ttk.Entry(d,textvariable=v).grid(row=i,column=1,padx=10)
        def apply():
            try:
                vals={k:float(v.get()) for k,v in vs.items()}; lim=self.world.size*4096
                if not all(map(math.isfinite,vals.values())) or not(0<=vals['x']<lim and 0<=vals['y']<self.world.extent[1] and .01<=vals['scale']<=10):raise ValueError('Invalid transform')
                self.snapshot_scene('Object transform');previous=dict(o);o.update(vals)
                try:self.validate_door_transforms()
                except ValueError:o.clear();o.update(previous);self.history_pending=None;raise
                self.refresh_objects();self.redraw();d.destroy()
            except Exception as e:self.error(e)
        self.button(d,'Apply',apply).grid(row=7,columnspan=2,pady=8)
    def choose(self,title,types,callback):
        if not self.require_master():return
        from picker_visual import choose_record
        return choose_record(self,self,title,types,callback)
    def build_paint_panel(self):
        from terrain_palette_ui import TerrainPalette
        self.terrain_palette=TerrainPalette(self.paint_panel,self);self.terrain_palette.pack(fill='both',expand=True)
        self.paint_list=self.terrain_palette.tree;self.paint_usage=self.terrain_palette.usage
    def inspect_land_texture(self,base=False):
        if not self.require_master():return
        t=(self.world.texture or self.game_master.terrain_texture) if base else self.paint_material
        if not t:return self.status.set('Choose a landscape material first.')
        from picker_visual import AssetInspector
        from core import Entry
        master=self.game_master;e=master.entries.get(t) or Entry(t,'LTEX',f'LTEX {t:08X}','')
        d=EditorWindow(self);d.title('Landscape texture inspector');d.geometry('430x440');d.minsize(320,330)
        f=ttk.Frame(d,padding=10);f.pack(fill='both',expand=True)
        ttk.Button(f,text='Close',command=d.destroy).pack(side='bottom',anchor='e',pady=(5,0))
        inspector=AssetInspector(f,self,lambda:e if self.game_master is master else None);inspector.pack(fill='both',expand=True)
        return d
    def paint_dialog(self):
        self.refresh_paint_panel();self.right_tabs.select(self.paint_panel)
    def refresh_paint_panel(self):
        if not hasattr(self,'terrain_palette'):return
        used=paint_ids(self.world);self.paint_used=used;self.paint_rows=list(dict.fromkeys(self.paint_palette+sorted(used)))
        self.paint_colors.clear()
        for t in self.paint_rows:
            e=self.game_master.entries.get(t) if self.game_master else None;self.paint_colors[t]=swatch(t,e)
        if self.paint_material not in self.paint_rows:self.paint_material=0
        self.paint_usage.set(f'{len(used)} / {MAX_LAYERS} painted materials · {len(self.world.paint):,} vertices')
        self.update_paint_label();self.terrain_palette.refresh(self.paint_rows,used)
    def update_paint_label(self):
        t=self.paint_material;e=self.game_master.entries.get(t) if self.game_master else None
        self.paint_label.set((e.edid if e else f'LTEX {t:08X}') if t else 'Choose a paint material')
        self.terrain_palette.update_selection()
    def choose_paint_row(self,event=None):
        selection=self.paint_list.selection()
        if selection:
            t=int(selection[0])
            if t in self.paint_rows and t!=self.paint_material:self.paint_material=t;self.update_paint_label();self.save_paint_palette()
    def save_paint_palette(self):
        try:update_settings(self.preferences_path,paint_palette=self.paint_palette,paint_material=self.paint_material)
        except OSError as e:self.status.set(str(e))
    def add_paint_texture(self):
        def apply(e):
            if e.id not in self.paint_palette:self.paint_palette.append(e.id)
            self.paint_material=e.id;self.save_paint_palette();self.refresh_paint_panel();self.activate_paint('Paint')
        self.choose('Choose landscape paint material',{'LTEX'},apply)
    def remove_paint_texture(self):
        t=self.paint_material
        if t in paint_ids(self.world):self.status.set('Material is still used on the landscape. Erase it before removing.');return
        if t in self.paint_palette:self.paint_palette.remove(t);self.paint_material=0;self.save_paint_palette();self.refresh_paint_panel()
    def activate_paint(self,tool):
        if tool=='Paint' and not self.paint_material:return self.status.set('Choose a landscape material first.')
        self.tool.set(tool);self.right_tabs.select(self.paint_panel)
    def start_paint(self,p):
        ids=paint_ids(self.world)
        if self.tool.get()=='Paint':
            if self.paint_material and self.paint_material==(self.world.texture or getattr(self.game_master,'terrain_texture',0)):
                self.status.set('Selected material is the base ground. Choose another material to paint, or use Erase to restore the base.');return
            if not self.game_master or not self.paint_material or self.paint_material not in self.game_master.entries or self.game_master.entries[self.paint_material].typ!='LTEX':
                self.paint_dialog();self.status.set('Select the Data folder and a landscape material.');return
            if not (self.world.texture or self.game_master.terrain_texture):self.status.set('Choose a base ground texture first.');return
            if self.paint_material!=(self.world.texture or self.game_master.terrain_texture) and self.paint_material not in ids and len(ids)>=MAX_LAYERS:self.status.set('Overlay material limit reached. Erase an existing material first.');return
        self.snapshot_terrain_stroke('Paint landscape' if self.tool.get()=='Paint' else 'Erase landscape paint','paint');self.stroke=True;self.paint_previous=None;self.paint_stroke_ids=ids;self.paint_dab(p)
    @timed("Terrain paint dab")
    def paint_dab(self,p):
        try:
            r=int(self.brush.get())*128;power=int(self.strength.get());base=self.world.texture or (self.game_master.terrain_texture if self.game_master else 0);target=self.paint_material if self.tool.get()=='Paint' and self.paint_material!=base else 0
            previous=self.paint_previous; self.paint_previous=p
            if previous is None:points=[p]
            else:
                dist=math.dist(previous,p);count=max(1,math.ceil(dist/max(64,r/3)));points=[tuple(a+(b-a)*i/count for a,b in zip(previous,p)) for i in range(1,count+1)]
            journal=self.history_pending[1] if self.history_pending else None
            remember=journal.remember if isinstance(journal,TerrainStrokeHistory) else None
            ids=getattr(self,'paint_stroke_ids',None) if self.stroke else None
            n=sum(dab(self.world,point,r,power,target,remember=remember,ids=ids) for point in points)
        except ValueError as e:self.status.set(str(e));return
        if n:
            self.view.invalidate_paint();self.brush_p=p;self.request_redraw()
            self.status.set(f'Landscape {"painted" if target else "erased"}: {len(self.world.paint):,} painted vertices')
        else:self.status.set('No terrain weights changed at this brush position.')
    def clear_paint(self):
        if not self.world.paint:return
        if not messagebox.askyesno('Clear landscape paint','Remove all painted materials? This can be undone.',parent=self):return
        self.snapshot_fields('Clear landscape paint',('paint',));self.world.paint.clear();self.refresh_paint_panel();self.view.invalidate_terrain();self.redraw()
    def texture_dialog(self):
        def apply(e):self.snapshot_fields('Ground texture',('texture',));self.world.texture=e.id;self.texture_text.set(e.label());self.refresh_paint_panel();self.view.invalidate_terrain();self.redraw();self.finish_edit()
        self.choose('Choose landscape texture',{'LTEX'},apply)
    def refresh_travel_summary(self):
        w=self.world
        from world_gates import gates,has_gates
        n=len(w.door_links)+sum(bool(o.get('link') or o.get('original_home_link')) for c in w.interiors for o in c['objects'])+sum(1 for _ in gates(w))
        n+=sum(any(k[0]==w.world_slot for k in (l['a'],l['b'])) for l in w.cross_links)
        self.route_text.set(f'{n} two-way connection'+('s' if n!=1 else '')+(' · Vanilla entry (ESP)' if has_gates(w) or any(o.get('original_home_link') for c in w.interiors for o in c['objects']) else ' · No vanilla overrides'))
    def playtest_dialog(self):
        from nvforever_playtest_ui import open_playtest
        return open_playtest(self)
    def mo2_dialog(self,scope=None):
        if not self.character_save_ready():return False
        scope=scope or 'Full project'
        if getattr(self,'mo2_window',None) and self.mo2_window.winfo_exists():self.mo2_scope.set(scope);self.mo2_window.lift();return
        d=EditorWindow(self);self.mo2_window=d;d.title('MO2 compatibility — optional deployment');d.geometry('800x720');d.configure(bg=BG)
        p=ttk.Frame(d,padding=12);p.pack(fill='both',expand=True)
        self.mo2_scope=tk.StringVar(d,value=scope)
        scope_row=ttk.Frame(p);scope_row.pack(fill='x',pady=(0,8));ttk.Label(scope_row,text='Deploy scope',width=31).pack(side='left');scope_box=ttk.Combobox(scope_row,textvariable=self.mo2_scope,values=('Full project','Characters only'),state='readonly');scope_box.pack(side='left',fill='x',expand=True);scope_box.bind('<MouseWheel>',lambda e:'break')
        ttk.Label(p,text='Full project includes all saved NPCs, locations, quests, dialogue and assets. Characters only is an optional partial build that replaces the same development mod and omits other project content. Launch only uses the last published build.',wraplength=750,foreground=MUTED).pack(fill='x',pady=3)
        saved=read_settings(self.preferences_path).get('mo2',{});saved=saved if isinstance(saved,dict) else {}
        vs={k:tk.StringVar(value=saved.get(k,default)) for k,default in [('executable',''),('mods',''),('profile',''),('instance',''),('title','NVForever')]}
        def browse():
            chosen=filedialog.askopenfilename(parent=d,title='Select ModOrganizer.exe',filetypes=[('MO2 executable','ModOrganizer.exe')])
            if chosen:vs['executable'].set(chosen);refresh()
        for k,label in [('executable','ModOrganizer.exe'),('instance','Instance name (blank = portable)'),('title','MO2 executable title'),('mods','Resolved mods folder'),('profile','Resolved active profile')]:
            row=ttk.Frame(p);row.pack(fill='x',pady=3);ttk.Label(row,text=label,width=31).pack(side='left')
            if k=='title':
                launcher=ttk.Combobox(row,textvariable=vs[k],state='readonly');launcher.pack(side='left',fill='x',expand=True)
                launcher.bind('<MouseWheel>',lambda e:'break')
            else:ttk.Entry(row,textvariable=vs[k],state='readonly' if k in ('mods','profile') else 'normal').pack(side='left',fill='x',expand=True)
            if k=='executable':self.button(row,'Browse',browse).pack(side='left',padx=4)
        ttk.Label(p,text='Enter the instance name and select its detected NVForever launcher. Paths and launcher names are read from ModOrganizer.ini. Publish enables the generated mod automatically; MO2 must be closed for profile updates. If open, ModTool can request a normal close (never force-kill).',wraplength=750,foreground=MUTED).pack(fill='x',pady=6)
        if sys.platform.startswith('linux'):
            ttk.Label(p,text='Linux: direct publishing and launching are disabled. Use Export mod ZIP and install manually.',wraplength=750,foreground=ACC).pack(fill='x',pady=4)
        state=tk.StringVar(value='Not connected');ttk.Label(p,textvariable=state,wraplength=750,foreground=ACC).pack(fill='x',pady=5)
        config_text=tk.StringVar(value='');ttk.Label(p,textvariable=config_text,wraplength=750,foreground=MUTED).pack(fill='x')
        launch_text=tk.StringVar(value='');ttk.Label(p,textvariable=launch_text,wraplength=750,foreground=MUTED).pack(fill='x')
        entries=[]
        def show_launcher(*_):
            selected=next((e for e in entries if e['title']==vs['title'].get()),None)
            launch_text.set(('Launcher binary: '+selected.get('binary','(not recorded)')) if selected else 'Select a registered launcher to playtest; publishing is still available.')
        vs['title'].trace_add('write',show_launcher)
        ttk.Label(p,text='Loaded game masters / resolved MO2 profile',foreground=ACC).pack(anchor='w')
        f=ttk.Frame(p);f.pack(fill='both',expand=True);lst=tk.Listbox(f,bg=BG,fg=FG,selectbackground='#385b74');sc=ttk.Scrollbar(f,orient='vertical',command=lst.yview);lst.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');lst.pack(fill='both',expand=True)
        def connection():
            raw=Connection(**{k:v.get().strip() for k,v in vs.items()})
            c,ini=discover(raw)
            entries[:]=configured_executables(ini)
            launcher.configure(values=[e['title'] for e in entries])
            c.title=select_executable(entries,c.title)
            for k in vs:vs[k].set(getattr(c,k))
            show_launcher()
            config_text.set('Configuration: '+str(ini))
            update_settings(self.preferences_path,mo2={k:v.get().strip() for k,v in vs.items()})
            return c
        def refresh():
            lst.delete(0,'end');m=self.game_master
            if m:
                for n in getattr(m,'loaded_masters',['FalloutNV.esm']):lst.insert('end','[GAME] '+n)
                for n in getattr(m,'dlc_errors',[]):lst.insert('end','[SKIPPED] '+n)
            try:
                c=connection();mods,plugins=c.validate()
                on,active,folder,plugin=c.status(self.world);state.set(f'{c.instance or "Portable"} / {Path(c.profile).name} | {folder.name} | Mod: {"enabled" if on else "not enabled"} | Plugin: {"enabled" if active else "not enabled"}')
                for n,b in mods:lst.insert('end',('[ON]  ' if b else '[OFF] ')+n)
                for n,b in plugins:lst.insert('end',('[PLUGIN ON]  ' if b else '[PLUGIN OFF] ')+n)
            except Exception as e:
                vs['mods'].set('');vs['profile'].set('');config_text.set('');entries.clear();launcher.configure(values=[]);show_launcher();state.set(str(e))
        def action(launch=False,publish=True):
            if not self.publish_ready():return
            if sys.platform.startswith('linux'):
                messagebox.showinfo('Linux playtest','Direct MO2 profile updates and launching are not supported on Linux yet. Export a mod ZIP and install it manually with your mod manager.',parent=d);return
            if not self.require_master():return
            from background_publish import run_job,run_project_check,PublishCancelled
            try:
                c=connection();self.end_stroke();self.finish_edit();self.settings()
                if publish and not self.confirm_export_selection(d):return
                if publish and not self.save_world_allocations_for_publish():return
                if launch:validate_executable(entries,c.title)
                def preflight(w,m):
                    if not publish:c.check_published_selection(w)
                    return [n for n in active_game() if n.lower()!='nvngx_update.exe'],organizer_pids()
                running,mo2_running=run_project_check(d,self,'Checking game and MO2 state…',preflight)
                if running:raise ValueError('Close the game/editor first: '+', '.join(running))
                if mo2_running:
                    if not messagebox.askyesno('Close MO2 normally?', 'ModTool will request a normal close of the running MO2 window, then update only the development mod in the resolved profile. Continue?',parent=d):return
                    state.set('Requesting normal MO2 shutdown…')
                    def shutdown_job(control):
                        control.stage('Waiting for normal MO2 shutdown…',commit=True)
                        close_organizer()
                    run_job(d,self,'Closing MO2 normally…',shutdown_job)
                    # Re-read actual saved settings after MO2 flushed its state.
                    c=connection()
                # Worker publish/activate/launch each recheck that MO2 is closed.
                if launch:validate_executable(entries,c.title)
                if publish:
                    folder,plugin=c.target(self.world,validate=False);adopt=False
                    if folder.exists() and not (folder/'.nvfmt-owner.json').exists() and owned_legacy(folder/plugin,__import__('multiworld').project_edid(self.world)):
                        adopt=messagebox.askyesno('Reuse existing ModTool mod?',f'Reuse {folder.name} instead of creating a duplicate? The old generated plugin will be backed up before replacement.',parent=d)
                        if not adopt:return
                    character_paths=None
                    if self.mo2_scope.get()=='Characters only':
                        _,character_paths=self.workflows.paths()
                        if (folder/plugin).is_file():
                            from core import walk
                            if any(r.typ in ('WRLD','CELL','QUST','DIAL','INFO','ACHR','REFR') for r in walk((folder/plugin).read_bytes())) and not messagebox.askyesno('Replace full project test build?', 'Character-only deployment replaces the previous development build and omits world and quest/dialogue records. Your project is unchanged. Continue?',parent=d):return
                    __import__("world_allocation").ensure(self.world);frozen=World(**clone_world(self.world.__dict__));master=self.game_master
                    def publish_job(control):
                        result=c.publish(frozen,master,adopt=adopt,character_paths=character_paths,control=control)
                        control.stage('Activating verified mod in MO2 profile…',commit=True)
                        return result,c.activate(frozen)
                    try:(report,folder,plugin),backup=run_job(d,self,'Publishing project…',publish_job)
                    except PublishCancelled:state.set('Publishing cancelled before installation.');return
                    self.status.set(f'Published {plugin} and {report["published_resources"]} resource files to MO2 ({report["removed_resources"]} stale paths removed)')
                    if report.get('character_restoration_notices'):
                        lines=[];changed=False
                        for item in report['character_restoration_notices']:
                            if item['transition']:
                                changed=True
                                lines.append(f"{item['name']}: new {item['mode']} transition (revision {item['epoch']}). {item['references']} actor recovery quests prepared.")
                            else:lines.append(f"{item['name']}: existing recovery configuration — new warning")
                            lines.extend(item['warnings'])
                        if changed:lines.append('\nBack up your save. Recovery is designed to run once per transition in each save, when the actor is in the same cell. Publishing does not confirm in-game completion.')
                        messagebox.showinfo('Character restoration update', '\n'.join(lines),parent=d)
                    from ftt.navigation.publish_warnings import summary as navigation_summary
                    if warning:=navigation_summary(report):messagebox.showwarning('Published — navigation review',warning,parent=d)
                    if report.get("voice_warnings"):messagebox.showwarning("Dialogue voice", "\n".join(report["voice_warnings"][:10]),parent=d)
                    if report.get("npc_placement_warnings"):messagebox.showwarning("Published — NPC placement review", "\n".join(report["npc_placement_warnings"][:10]),parent=d)
                if not publish:
                    __import__("world_allocation").ensure(self.world);frozen=World(**clone_world(self.world.__dict__))
                    backup=run_job(d,self,'Updating MO2 profile…',lambda control:(control.stage('Activating existing mod…',commit=True),c.activate(frozen))[1])
                refresh()
                if launch:
                    __import__("world_allocation").ensure(self.world);frozen=World(**clone_world(self.world.__dict__));master=self.game_master
                    run_job(d,self,'Verifying published assets and launching…',lambda control:c.launch(frozen,master,control=control))
                    state.set('Launch requested through MO2. Verify the game window opens.')
                elif publish:
                    test=f' Test: coc {report["arrival"]}' if report.get('arrival') else ' Load a game save to test your character changes.'
                    state.set(f'Published and enabled {plugin} ({report["published_resources"]} resource files, {report["removed_resources"]} stale paths removed).'+test+(f' | Profile backup: {backup}' if backup else ''))
            except PublishCancelled:state.set('Operation cancelled before the next protected stage.')
            except Exception as e:messagebox.showerror('MO2',str(e),parent=d)
        row=ttk.Frame(p);row.pack(fill='x',pady=8)
        for label,fn in [('Detect / refresh',refresh),('Publish & enable',lambda:action()),('Publish & launch',lambda:action(True)),('Launch only',lambda:action(True,False))]:self.button(row,label,fn).pack(side='left',padx=3)
        def load_profile():
            if not self.require_master():return
            try:
                from records import profile_paths
                c=connection();root=getattr(self.game_master,'data_dir',self.game_master.path.parent)
                paths=profile_paths(root,c)
                from multiworld import project_edid
                paths=[p for p in paths if p.stem.casefold()!=project_edid(self.world).casefold()]
                self.start_master_load(root,profile_paths=paths,profile_connection=c);state.set('Indexing active profile for location previews and entrance export. Reopen Travel when complete.')
            except Exception as e:messagebox.showerror('MO2 location preview',str(e),parent=d)
        self.button(p,'Load active profile locations',load_profile).pack(anchor='w',pady=4)
        refresh()
    def do_export(self,package=True):
        if not self.publish_ready():return False
        if not self.require_master():return
        try:
            self.end_stroke();self.finish_edit();self.settings()
            if not self.confirm_export_selection(self):return
            if not self.save_world_allocations_for_publish():return
            from multiworld import project_has_gates,project_edid
            ext='.esp' if self.world.other_worlds or project_has_gates(self.world) or self.world.project_characters or self.world.record_registry or __import__("location_environment").has_assignments(self.world) or __import__("narrative").populated(self.world) or __import__("original_scenery").edits(self.world) else '.esm'
            suffix='.zip' if package else ext
            p=filedialog.asksaveasfilename(
                title='Export mod ZIP with report and README' if package else 'Export loose plugin with report',
                initialfile=project_edid(self.world)+suffix,defaultextension=suffix,
                filetypes=[('Mod archive','*.zip')] if package else [('Fallout plugin','*.esp *.esm')])
            if not p:return
            if Path(p).resolve()==self.game_master.path.resolve() or Path(p).name.lower() in {'falloutnv.esm','deadmoney.esm','honesthearts.esm','oldworldblues.esm','lonesomeroad.esm','gunrunnersarsenal.esm','caravanpack.esm','classicpack.esm','mercenarypack.esm','tribalpack.esm'}:raise ValueError('Refusing to overwrite a game master')
            from background_publish import run_job,PublishCancelled
            __import__("world_allocation").ensure(self.world);frozen=World(**clone_world(self.world.__dict__));master=self.game_master
            from portable_release import export_bundle
            protected=(self.project,self.session_path,self.preferences_path)
            def export_job(control):
                return export_bundle(frozen,master,p,package,control,protected=protected)
            try:report=run_job(self,self,'Exporting project mod…',export_job)
            except PublishCancelled:self.status.set('Export cancelled. Existing output unchanged.');return False
            self.status.set('Mod ZIP exported; internal checks passed' if package else 'Plugin exported; internal checks passed')
            instructions=('Install the ZIP with the NVForever launcher or a compatible mod manager, then enable its plugin. A README and integrity report were saved alongside the ZIP. To test directly, use Playtest project.' if package else 'Install and enable the loose plugin.')
            schedule_note=f"\n\nSchedule warnings: {len(report['npc_schedule_warnings'])}. See the export report JSON and NPC Schedule → Validate." if report.get("npc_schedule_warnings") else ""
            if report.get("npc_placement_warnings"):schedule_note+="\n\nNPC placement warnings: "+"\n".join(report["npc_placement_warnings"][:10])+"\nOpen Home → Project contents → NPCs & Quests → Locate NPC to review."
            if report.get("voice_warnings"):schedule_note+="\n\nVoice warnings: "+"\n".join(report["voice_warnings"][:10])+"\nSee export report for all warnings."
            if report.get('map_marker_warnings'):schedule_note+='\n\nFast travel navigation: '+str(len(report['map_marker_warnings']))+' arrival warnings. See export report.'
            if report.get('original_navigation_warnings'):schedule_note+='\n\nOriginal-game navigation: '+str(len(report['original_navigation_warnings']))+' arrival warnings. See export report.'
            if report.get('navigation_door_warnings'):schedule_note+='\n\nNavigation warnings: '+str(len(report['navigation_door_warnings']))+'. See the export report and Inspect door landings.'
            if report.get('export_warnings'):schedule_note+='\n\nExport selection warnings: '+str(len(report['export_warnings']))+'. See export report.'
            if report.get('navigation_preflight',{}).get('meshes'):schedule_note+='\n\nNavigation preflight: review the export report and Mod Doctor before distribution.'
            messagebox.showinfo('Exported',f'{p}\n\n{instructions}\n\nArrival: {report.get("arrival") or "No primary exterior included"}\n\nStructural checks passed. This export is not certified in-game.{schedule_note}',parent=self)
        except Exception as e:self.error(e)
if __name__=='__main__':
    from instance_guard import run_once
    run_once(App)
