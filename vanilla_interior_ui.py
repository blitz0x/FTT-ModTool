"""Visual, non-destructive placement of a generated world gate in a vanilla room."""
from window_policy import EditorWindow
import math, time, copy, tkinter as tk
from types import SimpleNamespace
from diagnostics import log, sample
from tkinter import ttk
from viewport import Camera
from mesh_view import world_vertices,projected_faces,axis_handles,axis_delta,segment_distance,draw_selection_bounds,draw_move_handle,MOVE_HANDLE_HIT
from ftt.travel.landing_visual import draw_marker,transform
from ftt.travel.arrival import vanilla_landing
from scene_toolbar import add_tool_groups, FlowBar, TOOLS
from design_ui import ScrollPanel,BG
from hotkeys import dispatch_tool,install_viewport_focus,shortcut_modified
from camera_movement import CameraMovement
from vanilla_interior import load_scene,plane_position,surface_position,clip_triangles

class VanillaSceneMixin:
    def __init__(self,route,cell_id,door_id,mojave=None,project_scene=None):
        self.arrival_mode=bool(getattr(route,"arrival_mode",False));self.asset_mode=bool(getattr(route,"asset_mode",False));self.mojave=mojave;self.terrain=None;self.project_mode=project_scene is not None;self.npc_mode=bool(getattr(route,"npc_mode",False));self.preview_mode=bool(getattr(route,"preview_mode",False))
        self.scene_records={} if getattr(self,'scene_edit',False) else None
        if self.project_mode:
            refs,self.terrain=project_scene;skipped=0
            if self.terrain:refs.append(self.terrain[1])
        elif mojave is None:refs,skipped=load_scene(route.app.game_master,cell_id,records=self.scene_records,scenery=self.scene_records is not None)
        else:
            from vanilla_interior import load_mojave_scene
            refs,skipped,mesh,terrain=load_mojave_scene(route.app.game_master,mojave,records=self.scene_records,scenery=self.scene_records is not None,landscape=route.app.world.original_areas.get(str(cell_id),{}).get('landscape') if getattr(route,'require_npc_confirmation',False) else None);self.terrain=(mesh,terrain);refs.append(terrain)
        if not self.project_mode and not getattr(self,'scene_edit',False) and getattr(route.app,'world',None) is not None:
            from original_scenery import preview_refs
            refs=preview_refs(route.app.world,cell_id,refs)
        if self.npc_mode and not getattr(self,'scene_edit',False):
            for ref in refs:ref["movable"]=False
        super().__init__(route.manager);self.embedded=bool(getattr(route,'embedded',False));self.route=route;self.app=route.app;self.cell_id=cell_id;self.door_id=door_id;self.refs=refs;self.originals={o["ref"]:dict(o) for o in refs};self.moves=copy.deepcopy(route.moves);self.selected="door";self.handles={};self.object_drag=None;self.pick_scene=[];self.skipped=skipped;self.timer=None;self.drag=None;self.photo=None;self.geometry_faces=[];self.local_meshes={};self.camera=Camera(exaggeration=1);self.camera.unbounded=True;self.direct=None;self.direct_error='';self.gl_failed=False;self.previous_grab=self.grab_current()
        if not self.embedded:
            self.title((getattr(route,'placement_title','Place model')+' · ' if self.asset_mode else 'Preview · ' if self.preview_mode else 'Choose player arrival · ' if self.arrival_mode else 'Place NPC · ' if self.npc_mode else 'Edit player arrival · ' if self.project_mode else 'Place world entrance · ')+route.labels['cell'].get());self.geometry('1120x760');self.minsize(980,650);self.configure(bg=BG);self.protocol('WM_DELETE_WINDOW',self.close);self.grab_set()
        if self.terrain:self.local_meshes[-999]=self.terrain[0]
        for o in refs:
            if str(o["ref"]) in self.moves:o.update(self.moves[str(o["ref"])])
        self.npc_position_confirmed=not getattr(route,'require_npc_confirmation',False) or getattr(route,'npc_position_confirmed',False)
        if not self.npc_position_confirmed and self.terrain is not None:
            from ftt.actors.npc_placement import terrain_height
            z=terrain_height(self.terrain,float(route.values['x'].get()),float(route.values['y'].get()))
            if z is not None:route.values['z'].set(str(z))
        self.manual_landing=copy.deepcopy(route.manual_landing);self.vars={k:tk.StringVar(self,value=v.get()) for k,v in route.values.items()};self.mode=tk.StringVar(self,value='Surface');self.plane=tk.StringVar(self,value='0');self.cut=tk.BooleanVar(self,value=mojave is None and not self.terrain);self.cut_height=tk.StringVar(self,value='180');self.tool=tk.StringVar(self,value='Place');self.selection_text=tk.StringVar(self,value='Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door');self.status=tk.StringVar(self);self.note=tk.StringVar(self,value='Click a floor or terrain surface to place the model.' if self.asset_mode else 'Click an open floor or terrain surface to position the player arrival.' if self.arrival_mode else 'Click a floor or terrain surface to place the NPC.' if self.npc_mode else 'Click a floor to place the entrance. Lower the cutaway if ceilings still cover the floor.');self.show_disabled=tk.BooleanVar(self,value=False);self.use_direct=tk.BooleanVar(self,value=False);self.backend=tk.StringVar(self,value='Preparing room…');self.original_exterior_shell=bool(getattr(self,'scene_edit',False) and self.terrain is not None);self.top_view_label=tk.StringVar(self,value='Top / 3D' if self.original_exterior_shell else 'Top / 3D');self.view_mode=tk.StringVar(self,value='3D terrain' if self.original_exterior_shell else 'Top / 3D');self.road_show=tk.BooleanVar(self,value=False)
        if self.asset_mode and 'scale' not in self.vars:self.vars['scale']=tk.StringVar(self,value='1.0')
        header=ttk.Frame(self,padding=8);header.pack(fill='x');ttk.Label(header,text=getattr(route,'placement_title','Place model') if self.asset_mode else 'Explore original location' if self.preview_mode else 'Choose player arrival · '+route.labels['cell'].get() if self.arrival_mode else ('Place NPC in project location' if self.project_mode else 'Place NPC in original location') if self.npc_mode else 'Edit player arrival' if self.project_mode else 'Place entrance in original game interior' if mojave is None else 'Place entrance in Mojave exterior',style='Title.TLabel').pack(anchor='w');ttk.Label(header,text='Click a surface, then move, rotate or scale the model. Right drag orbits; wheel zooms.' if self.asset_mode else 'Read-only preview. WASD moves · right drag orbits · middle drag pans · wheel zooms.' if self.preview_mode else 'Click an open surface for the arrival. Right drag orbits · middle drag pans · wheel zooms. Adjust the marker and confirm.' if self.arrival_mode else 'Click a surface to place your character. Right drag orbits · middle drag pans · wheel zooms. The preview shows approximate size and facing.' if self.npc_mode else 'Only the green arrival marker is editable. Right drag orbits · middle drag pans · wheel zooms.' if self.project_mode else 'Place or move the entrance and room objects. Right drag orbits · middle drag pans · wheel zooms. Green = selectable player landing.' if mojave is None else 'Place the new door and player landing on original terrain. Original scenery is read-only. Right drag orbits · middle drag pans · wheel zooms.',style='Hint.TLabel',wraplength=950).pack(anchor='w')
        if self.embedded:header.pack_forget()
        footer=ttk.Frame(self,padding=(4,2) if self.embedded else 8);footer.pack(side='bottom',fill='x');self.apply_btn=ttk.Button(footer,text='Use this position' if self.asset_mode else 'Use this arrival point' if self.arrival_mode else 'Use NPC position' if self.npc_mode else 'Use arrival' if self.project_mode else 'Use door placement',style='Accent.TButton',command=self.apply);self.apply_btn.pack(side='right');
        if not self.embedded:ttk.Button(footer,text='Close preview' if self.preview_mode else 'Cancel',command=self.close).pack(side='right',padx=6)
        ttk.Label(footer,textvariable=self.status,style='Hint.TLabel',wraplength=660).pack(side='left',fill='x',expand=True)
        if getattr(self,'scene_edit',False):
            from world_inspector_ui import InspectorTabs
            body=ttk.Panedwindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=4,pady=(0,4))
            left=ttk.Frame(body);main=ttk.Frame(body)
            self.inspector=InspectorTabs(left);self.inspector.pack(fill='both',expand=True)
            body.add(left,weight=0);body.add(main,weight=5)
        else:
            body=ttk.Frame(self,padding=(4,0));body.pack(fill='both',expand=True)
            self.inspector=ScrollPanel(body,width=280,padding=8)
            self.inspector.pack(side='left' if self.embedded else 'right',fill='y');main=ttk.Frame(body);main.pack(side='left',fill='both',expand=True)
        sidebar=self.inspector.content
        viewbar=self.viewbar=FlowBar(main);viewbar.pack(fill='x')
        if getattr(self,'scene_edit',False):
            from scene_toolbar import build_view_controls
            items=[('Roads',self.road_show,None,'Original roads are not editable or separately rendered.')] if self.original_exterior_shell else []
            items += [('Lighting',self.light_preview,self.schedule,'Preview placed lights.'),('Night',self.night,self.schedule if self.original_exterior_shell else None,'Dim exterior ambient light (OpenGL only).'),('Wireframe',self.wire,self.schedule,'Show mesh edges.'),('Doors',self.doors,self.schedule,'Show door markers.')]
            self.visibility_buttons,_=build_view_controls(viewbar,self.app,route.manager.open_game_preview,items,lambda:self.scene_history(False),lambda:self.scene_history(True),mode=self.view_mode if self.original_exterior_shell else None,mode_changed=lambda e:self.set_original_view())
        else:
            if self.embedded and hasattr(route.manager,'open_game_preview'):
                from scene_toolbar import add_actions,add_scene_actions
                add_actions(viewbar,self.app,[('Game Preview',route.manager.open_game_preview),('Undo',self.app.undo_action),('Redo',self.app.redo_action)])
                if self.preview_mode:ttk.Label(viewbar.group(),text='Preview only',style='Hint.TLabel').pack(side='left')
            bar=viewbar.group()
            ttk.Button(bar,text='Fit scene' if self.project_mode else 'Fit location' if mojave is None else 'Fit cell',command=self.fit,width=0,style='Compact.TButton').pack(side='left',padx=2)
            ttk.Button(bar,text='Top (T)',command=self.top,width=0,style='Compact.TButton').pack(side='left',padx=2)
            if not self.preview_mode:ttk.Button(bar,text='Focus model' if self.asset_mode else 'Focus arrival' if self.arrival_mode else 'Focus NPC' if self.npc_mode else 'Focus door',command=self.focus,width=0,style='Compact.TButton').pack(side='left')
            if self.embedded and hasattr(route.manager,'open_game_preview'):add_scene_actions(viewbar,self.app,self.app.open_door_network,self.app.open_navigation)
            visibility=viewbar.group();ttk.Checkbutton(visibility,text='Show disabled objects',variable=self.show_disabled,command=self.schedule).pack(side='left')
        self.canvas=tk.Canvas(main,bg='#10151b',highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.schedule());self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<B1-Motion>',self.drag_object);self.canvas.bind('<ButtonRelease-1>',lambda e:setattr(self,'object_drag',None));self.canvas.bind('<ButtonRelease-2>',lambda e:setattr(self,'drag',None));self.canvas.bind('<ButtonRelease-3>',lambda e:setattr(self,'drag',None));self.canvas.bind('<Button-3>',lambda e:self.start_drag(e,'orbit'));self.canvas.bind('<B3-Motion>',self.move);self.canvas.bind('<Button-2>',lambda e:self.start_drag(e,'pan'));self.canvas.bind('<B2-Motion>',self.move)
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):self.canvas.bind(event,self.zoom)
        self.edit_flow=FlowBar(main);self.edit_flow.pack(fill='x',before=self.canvas,pady=(2,0) if getattr(self,'scene_edit',False) and not self.original_exterior_shell else 0)
        if self.original_exterior_shell:
            from scene_toolbar import build_world_toolbar
            from tooltips import TIPS
            editbar,self.tool_buttons,self.terrain_flow=build_world_toolbar(main,self.app,self.tool,self.tool_changed,TIPS,disabled=('Raise','Lower','Flatten','Smooth','Erosion','Noise','Ramp','Terrace','Scatter','Paint','Erase','Road'));editbar.pack(fill='x',before=self.edit_flow,pady=(1,0));tools_group=editbar
        else:
            tools_group=self.edit_flow;allowed=tuple(t for t in TOOLS if t[0] not in (('Arrival',) if getattr(self,'scene_edit',False) else ('Arrival',) if self.asset_mode else ('Scale','Arrival') if self.npc_mode else ('Scale','Place') if self.project_mode else ('Scale',)))
            self.tool_buttons=add_tool_groups(self.edit_flow,self.app,self.tool,self.tool_changed,tools=allowed)
        if getattr(self,'scene_edit',False):
            from scene_toolbar import build_camera_controls
            build_camera_controls(self.edit_flow,self.app,self.fit,self.focus,self.focus_arrival,self.top,self.app.open_door_network,self.app.open_navigation,new_row=not self.original_exterior_shell,camera=lambda:self.camera,redraw=self.schedule)
            self.construction_insert=len(self.edit_flow.groups)
        if not getattr(self,'scene_edit',False):
            from scene_toolbar import add_pitch_control
            add_pitch_control(viewbar,self.app,lambda:self.camera,self.schedule)
        selectbar=None if getattr(self,'scene_edit',False) else self.edit_flow.group()
        if not self.project_mode and not getattr(self,'scene_edit',False):ttk.Button(selectbar,text='Select model' if self.asset_mode else 'Select arrival' if self.arrival_mode else 'Select NPC' if self.npc_mode else 'Select door',command=self.select_door,style='Compact.TButton').pack(side='left')
        if not self.npc_mode and not getattr(self,'scene_edit',False):
            ttk.Button(selectbar,text='Select landing',command=self.select_landing,style='Compact.TButton').pack(side='left',padx=2);ttk.Button(selectbar,text='Reset selected',command=self.reset_selected,style='Compact.TButton').pack(side='left')
        if not getattr(self,'scene_edit',False):ttk.Label(sidebar,textvariable=self.selection_text,style='Hint.TLabel',wraplength=245).pack(anchor='w',pady=(0,3))
        if self.terrain is None:
            from scene_toolbar import build_cutaway_controls
            cutbar=build_cutaway_controls(self.edit_flow,self.app,self.cut,self.cut_height,self.schedule,self.change_cut)
            if getattr(self,'scene_edit',False):self.edit_flow.break_before(cutbar,min_width=800)
            self.cut_slider=self.add_cut_slider(cutbar)
            if not getattr(self,'scene_edit',False):ttk.Button(cutbar,text='At model' if self.asset_mode else 'At arrival' if self.arrival_mode else 'At NPC' if self.npc_mode else 'At door',command=self.plane_at_door,style='Compact.TButton').pack(side='left',padx=2)
        settings=self.inspector.location_content if getattr(self,'scene_edit',False) else sidebar
        if getattr(self,'scene_edit',False):
            disabled_toggle=ttk.Checkbutton(settings,text='Show disabled objects',variable=self.show_disabled,command=self.schedule);disabled_toggle.pack(anchor='w',pady=(0,3));self.app.tooltips.attach(disabled_toggle,'Show disabled original references for inspection. This does not restore or edit them.')
        ttk.Label(settings,text='Location settings' if self.original_exterior_shell else 'Placement settings',style='Section.TLabel').pack(anchor='w');ttk.Label(settings,textvariable=self.note,style='Hint.TLabel',wraplength=195 if getattr(self,'scene_edit',False) else 245).pack(anchor='w',pady=5)
        for v in ('Surface','Plane'):ttk.Radiobutton(settings,text='Click loaded surface' if v=='Surface' else 'Click fixed Z plane',variable=self.mode,value=v).pack(anchor='w')
        ttk.Label(settings,text='Floor / placement plane Z').pack(anchor='w',pady=(8,0));ttk.Entry(settings,textvariable=self.plane,width=14).pack(fill='x')
        ttk.Separator(settings).pack(fill='x',pady=7)
        self.editing_fields=False;self.fields_dirty=False;self.field_scrub=None
        if getattr(self,'scene_edit',False):
            self.transform_vars={k:tk.StringVar(self) for k in ('x','y','offset','angle_x','angle_y','angle','scale')}
            from transform_fields_ui import build_transform_inspector
            self.transform_fields,self.transform_apply=build_transform_inspector(self,sidebar,self.app,self.transform_vars,self.commit_fields,commit_on_blur=True)
            ttk.Label(sidebar,textvariable=self.selection_text,style='Hint.TLabel',wraplength=195).pack(anchor='w',pady=3)
            ttk.Label(sidebar,textvariable=self.note,style='Hint.TLabel',wraplength=195).pack(anchor='w',pady=3)
        else:
            ttk.Label(sidebar,text='Selected transform',style='Section.TLabel').pack(anchor='w');fields=ttk.Frame(sidebar);fields.pack(fill='x');fields.columnconfigure(1,weight=1)
            self.transform_vars={k:tk.StringVar(self) for k in ('x','y','offset','angle')+ (('scale',) if self.asset_mode else ())}
            self.transform_labels={};self.transform_entries={}
            ttk.Label(fields,text='Drag labels to adjust • Shift: fine',style='Hint.TLabel',wraplength=225).grid(row=0,columnspan=2,sticky='w')
            for i,(k,title) in enumerate((('x','X'),('y','Y'),('offset','Z'),('angle','Angle °'))+ ((('scale','Scale ×'),) if self.asset_mode else ()),1):
                label=ttk.Label(fields,text=title,cursor='sb_h_double_arrow');label.grid(row=i,column=0,sticky='w',pady=3)
                entry=ttk.Entry(fields,textvariable=self.transform_vars[k],width=12);entry.grid(row=i,column=1,sticky='ew',padx=(6,0));entry.bind('<Return>',lambda e:self.commit_fields());entry.bind('<FocusOut>',lambda e:self.commit_fields())
                self.transform_labels[k]=label;self.transform_entries[k]=entry
                for widget,press in ((label,'<Button-1>'),(entry,'<Alt-Button-1>')):
                    widget.bind(press,lambda e,k=k:self.placement_scrub_start(e,k));widget.bind('<B1-Motion>',self.placement_scrub_move);widget.bind('<ButtonRelease-1>',self.placement_scrub_end)
                self.app.tooltips.attach(label,'Drag left/right to adjust. Shift = fine, Ctrl = coarse.');self.app.tooltips.attach(entry,'Type a value or Alt-drag to adjust.')
            ttk.Button(sidebar,text='Apply transform',command=self.commit_fields).pack(fill='x',pady=3)
            buttons=ttk.Frame(sidebar);buttons.pack(fill='x',pady=4);ttk.Button(buttons,text='−90°',command=lambda:self.rotate_selected(-90)).pack(side='left');ttk.Button(buttons,text='+90°',command=lambda:self.rotate_selected(90)).pack(side='left',padx=4);ttk.Button(buttons,text='Z−',command=lambda:self.nudge_z(-16)).pack(side='left');ttk.Button(buttons,text='Z+',command=lambda:self.nudge_z(16)).pack(side='left',padx=2)
            if not self.npc_mode:ttk.Button(sidebar,text='Reset landing to automatic',command=self.reset_landing).pack(fill='x',pady=2)
        for v in self.transform_vars.values():v.trace_add('write',self.field_changed)
        self.selected_coords=tk.StringVar(self);self.coords=tk.StringVar(self);ttk.Label(sidebar,textvariable=self.coords,style='Hint.TLabel',wraplength=195 if getattr(self,'scene_edit',False) else 245).pack(anchor='w',pady=8)
        install_viewport_focus(self.canvas);self.camera_keys=CameraMovement(self.canvas,lambda:self.camera,lambda:True,lambda:bool(self.object_drag or (self.drag and self.drag[0] not in ('orbit','pan'))),self.schedule,lambda:self.app.camera_speed('exterior' if self.terrain is not None else 'interior'),lambda:self.app.camera_boost,lambda:self.app.camera_smoothing);self.canvas.bind('<KeyPress>',self.key_down);self.canvas.bind('<KeyRelease>',lambda e:self.camera_keys.release(e));self.canvas.bind('<FocusOut>',lambda e:self.camera_keys.stop())
        for v in (*self.vars.values(),self.plane,self.cut_height):v.trace_add('write',lambda *_:self.schedule())
        if not self.embedded:self.bind('<Escape>',lambda e:self.close())
        self.bind('<Destroy>',self.destroyed,add='+');self.fit()
        if self.door():
            if not self.npc_mode or getattr(route,'focus_initial',False):self.tool.set('Select');self.focus()
            self.refresh_fields()
        if self.preview_mode:
            self.apply_btn.pack_forget();self.inspector.pack_forget();self.tool.set('Select')
            tools_group.pack_forget();self.edit_flow.visible(selectbar,False)
            # FlowBar may repack groups on resize, so remove the editing groups.
            self.edit_flow.pack_forget()
            self.canvas.unbind('<Button-1>');self.canvas.bind('<Button-1>',lambda e:self.canvas.focus_set());self.canvas.unbind('<B1-Motion>')
            if self.terrain is None:
                b=viewbar.group();ttk.Checkbutton(b,text='Ceiling cutaway',variable=self.cut,command=self.schedule).pack(side='left');ttk.Label(b,text='Height').pack(side='left',padx=3);ttk.Entry(b,textvariable=self.cut_height,width=6).pack(side='left');self.preview_cut_slider=self.add_cut_slider(b)
            self.cut.set(False)
        self.inspector.bind_children();self.canvas.focus_set()
        if hasattr(self.app,'graphics_policy'):
            self.app.graphics_policy.legacy.add(self)
            if not self.embedded:self.sync_global_graphics()
        self.canvas.bind('<Unmap>',lambda e:self.close_native(),add='+')
        self.canvas.bind('<Map>',lambda e:self.sync_global_graphics(),add='+')
    def global_native_toggle(self):
        self.app.use_direct.set(self.use_direct.get());self.app.switch_renderer()
    def sync_global_graphics(self):
        self.use_direct.set(self.app.use_direct.get());self.switch_native()
    def native_available(self):
        return bool(self.app.native_allowed and self.app.use_gl.get() and self.app.renderer and not self.gl_failed)
    def close_native(self):
        surface=self.direct;self.direct=None
        if surface:
            try:surface.close()
            except Exception:log.exception('Closing interior native surface failed')
    def native_failed(self,exc):
        self.direct_error=str(exc);log.exception('Interior native view failed; using readback');self.close_native();self.use_direct.set(False)
    def switch_native(self):
        self.close_native();self.direct_error=''
        if self.embedded and not self.canvas.winfo_ismapped():return
        if self.use_direct.get() and self.native_available():
            try:
                from direct_view import DirectView
                log.info('Initializing experimental native interior surface')
                self.direct=DirectView(self.canvas,self.app.renderer,self.schedule)
            except Exception as exc:self.native_failed(exc)
        else:self.use_direct.set(False)
        self.schedule()
    def destroyed(self,e):
        if e.widget is self:
            self.camera_keys.stop()
            if hasattr(self.app,'graphics_policy'):self.app.graphics_policy.legacy.discard(self)
            self.close_native()
            if self.timer is not None:
                try:self.after_cancel(self.timer)
                except tk.TclError:pass
                self.timer=None
    def destroy(self):
        self.close_native();super().destroy()
    def close(self):
        self.destroy()
        if self.previous_grab and self.previous_grab.winfo_exists():self.previous_grab.grab_set()
    def schedule(self):
        if self.timer is None and (not self.embedded or self.winfo_ismapped()):self.timer=self.after(16 if getattr(self,'scene_edit',False) and self.camera_keys.keys else 30,self.draw)
    def fit(self):
        refs=[o for o in self.refs if not o['disabled']] or self.refs;cam=self.camera
        if self.terrain:
            mesh,o=self.terrain;bx,by,bz=mesh.bounds;cam.x=o['x']+sum(bx)/2;cam.y=o['y']+sum(by)/2;cam.z=o['offset']+sum(bz)/2;cam.extent=max(bx[1]-bx[0],by[1]-by[0])*1.17;self.plane.set(f'{cam.z:g}')
        elif refs:
            ranges=[(min(o[k] for o in refs),max(o[k] for o in refs)) for k in ('x','y','offset')];cam.x,cam.y,cam.z=[(a+b)/2 for a,b in ranges];cam.extent=max(800,*(b-a+600 for a,b in ranges));self.plane.set(f'{min(o["offset"] for o in refs):g}')
        else:cam.x=cam.y=cam.z=0;cam.extent=2500
        cam.zoom=1;self.schedule()
    def focus(self):
        d=self.door()
        if d:self.camera.x,self.camera.y,self.camera.z=d['x'],d['y'],d['offset'];self.camera.extent=1800;self.camera.zoom=1;self.plane.set(f'{d["offset"]:g}');self.schedule()
    def set_original_view(self):
        want_top=self.view_mode.get()=='Map'
        if want_top != (getattr(self.camera,'_before_top',None) is not None):self.camera.toggle_top()
        self.schedule()
    def top(self):
        is_top=self.camera.toggle_top()
        if self.original_exterior_shell:self.view_mode.set('Map' if is_top else '3D terrain')
        self.schedule()
    def start_drag(self,e,mode):self.drag=(mode,e.x,e.y)
    def move(self,e):
        if not self.drag:return
        mode,x,y=self.drag;cam=self.camera;dx,dy=e.x-x,e.y-y
        if mode=='orbit':
            cam.orbit(dx,dy)
            if self.original_exterior_shell and (dx or dy):self.view_mode.set('3D terrain')
        else:
            c,s,sp,_=cam.axes();r=-dx/cam.scale;f=dy/cam.scale/math.copysign(max(.2,abs(sp)),sp);cam.x+=r*c-f*s;cam.y+=r*s+f*c
        self.drag=(mode,e.x,e.y);self.schedule()
    def zoom(self,e):self.camera.magnify(1.18 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1/1.18);self.schedule();return 'break'
    def door(self):
        if self.preview_mode:return None
        try:
            q={k:float(v.get()) for k,v in self.vars.items()}
            if not all(math.isfinite(v) and abs(v)<1e8 for v in q.values()) or not 16<=abs(q['distance'])<=2048 or q['turn'] not in (0,180):return None
            scale=q.get('scale',1.) if self.asset_mode else 1.
            if not .01<=scale<=10:return None
            return dict(base=self.door_id,x=q['x'],y=q['y'],offset=q['z'],angle=q['angle'],scale=scale)
        except ValueError:return None
    def landing_pose(self):
        if self.npc_mode:return None
        if not self.door():return None
        q={k:float(v.get()) for k,v in self.vars.items()};q['landing']=self.manual_landing
        return vanilla_landing(q)
    def landing_target(self):
        arr=self.landing_pose()
        if arr is None:return None
        return dict(x=arr[0],y=arr[1],offset=arr[2],angle=math.degrees(arr[5])%360)
    def reset_landing(self):
        self.manual_landing=None;self.refresh_fields();self.schedule()
    def select_landing(self):
        if not self.landing_target():self.note.set('Place the entrance door first.');return
        self.selected='landing';self.tool.set('Move');self.selection_text.set('Player landing');self.note.set('Drag the green marker or XYZ handles. Rotate to set facing independently.');self.refresh_fields();self.schedule();self.canvas.focus_set()
    def key_down(self,e):
        if not self.preview_mode and dispatch_tool(e,'exterior' if self.original_exterior_shell else 'interior',lambda name:self.tool_buttons[name].invoke() if name in self.tool_buttons and not self.tool_buttons[name].instate(['disabled']) else None,bool(self.object_drag or self.drag)):return 'break'
        if self.camera_keys.press(e):return 'break'
        if not shortcut_modified(e.state):
            k=e.keysym.lower()
            if k=='f1':
                from hotkeys import show_reference
                self.camera_keys.stop();show_reference(self.app);return 'break'
            if k=='q' and getattr(self,'scene_edit',False):
                self.grid_snap.set(not self.grid_snap.get());self.schedule();return 'break'
            if k=='t':self.top();return 'break'
            if k=='c':
                o=self.target()
                if o:self.camera.x,self.camera.y,self.camera.z=o['x'],o['y'],o['offset'];self.schedule()
                return 'break'
    def field_changed(self,*_):
        if not self.editing_fields:self.fields_dirty=True
    def refresh_fields(self):
        o=self.target();self.editing_fields=True
        try:
            for k,v in self.transform_vars.items():v.set(f'{o[k]:.3f}' if o else '')
        finally:self.editing_fields=False;self.fields_dirty=False
    def commit_fields(self):
        if not self.fields_dirty:return
        try:values={k:float(v.get()) for k,v in self.transform_vars.items()}
        except ValueError:self.note.set('Enter valid numeric transform values.');return
        if not all(math.isfinite(v) and abs(v)<1e8 for v in values.values()):self.note.set('Invalid transform coordinates.');return
        if self.asset_mode and not .01<=values.get('scale',1.)<=10:self.note.set('Scale must be between 0.01 and 10.');return
        o=self.target()
        if o and any(abs(values[k]-o[k])>.00051 for k in values):self.update_target(values)
        elif not o and self.selected=='door':
            for k,v in values.items():self.vars['z' if k=='offset' else k].set(f'{v:.3f}')
            self.refresh_fields();self.schedule()
        else:self.fields_dirty=False
    def placement_scrub_start(self,e,key):
        self.commit_fields();o=self.target()
        if self.fields_dirty or not o or self.object_drag or self.drag:return 'break'
        self.field_scrub=(key,e.x_root,o[key]);return 'break'
    def placement_scrub_move(self,e):
        if self.field_scrub is None:return
        from placement import scrub_value
        key,start,old=self.field_scrub;delta=e.x_root-start
        self.update_target({key:scrub_value(key,old,delta,e.state,self.camera.extent,unbounded=True) if delta else old});return 'break'
    def placement_scrub_end(self,e=None):
        if self.field_scrub is not None:self.field_scrub=None;return 'break'
    def place(self,e,landing=False):
        if self.timer is not None:self.draw()
        try:
            geometry=[(m,o) for m,o in self.geometry_faces if not o.get('disabled')]
            if getattr(self.route,'require_npc_confirmation',False) and self.terrain and not any(o['ref']==-999 for _,o in geometry):geometry.append(self.terrain)
            pos=surface_position(self.camera,e.x,e.y,((m,world_vertices(m,o,o['offset'])) for m,o in geometry),self.cut_z()) if self.mode.get()=='Surface' else plane_position(self.camera,e.x,e.y,float(self.plane.get()))
            if pos is None:self.note.set('No loaded horizontal surface here. Try a different point or use fixed Z plane.');return
            if landing:
                if not self.door():self.note.set('Place the entrance door first.');return
                self.selected='landing';self.selection_text.set('Player landing');self.update_target(dict(x=pos[0],y=pos[1],offset=pos[2]+8));self.tool.set('Move')
            else:
                self.selected='door';self.selection_text.set('Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door')
                self.npc_position_confirmed=True
                for k,v in zip(('x','y','z'),pos):self.vars[k].set(f'{v:.3f}')
                self.note.set('Model positioned. Move, rotate or scale it, then confirm.' if self.asset_mode else 'Arrival positioned. Move or rotate the marker, then confirm.' if self.arrival_mode else 'NPC positioned. Move or rotate the marker, then use NPC position.' if self.npc_mode else 'Door placed. Select or place the green landing marker independently.');self.tool.set('Move')
            self.refresh_fields();self.schedule()
        except ValueError as exc:self.note.set(str(exc))
    def add_cut_slider(self,parent):
        from cutaway_slider import CutawaySlider,height_range,finite
        slider=CutawaySlider(parent,self.cut_height,self.cut,lambda value:height_range(self.refs,value,finite(self.plane.get())),self.schedule,plane=self.plane);slider.pack(side='left',padx=3);return slider
    def cut_z(self):
        try:
            z=float(self.plane.get())+float(self.cut_height.get())
            return z if self.cut.get() and math.isfinite(z) else math.inf
        except ValueError:return math.inf
    def change_cut(self,delta):
        try:self.cut_height.set(f'{float(self.cut_height.get())+delta:g}')
        except ValueError:self.cut_height.set('180')
        self.cut.set(True);self.schedule()
    def plane_at_door(self):
        d=self.door()
        if d:self.plane.set(f'{d["offset"]:g}');self.schedule()
    def target(self):
        return self.door() if self.selected=='door' else self.landing_target() if self.selected=='landing' else next((o for o in self.refs if o['ref']==self.selected and o['movable']),None)
    def tool_changed(self):
        from hitch_monitor import mark_editor_priority
        mark_editor_priority(self.app)
        self.object_drag=None
        if self.tool.get() in ('Place','Place door'):self.selected='door';self.selection_text.set('Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door')
        self.refresh_fields();self.canvas.focus_set()
        self.schedule()
    def select_door(self):
        self.selected='door';self.tool.set('Move');self.selection_text.set('Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door');self.refresh_fields();self.schedule();self.canvas.focus_set()
    def select_object(self,o):
        if not o or 'ref' not in o:
            self.selected='door';self.selection_text.set('Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door');self.refresh_fields();self.schedule();return
        if not o['movable']:
            self.note.set('This reference is protected. Choose a movable static, furniture or container.');return
        self.selected=o['ref'];entry=self.app.game_master.entries.get(o['base']);self.selection_text.set(f'{(entry.edid if entry else "Object")} [{o["ref"]:08X}]');self.note.set('Drag colored handles to move the selected object, or drag its center to move on the XY plane.');self.refresh_fields();self.schedule()
    def click(self,e):
        self.camera_keys.cancel_coast()
        controller=getattr(self.route,'npc_controller',None)
        if self.preview_mode and controller is not None and controller.click(e,self,original=True):return 'break'
        if self.preview_mode:return
        self.commit_fields()
        if self.fields_dirty:return
        self.canvas.focus_set()
        if self.tool.get() in ('Place','Place door'):
            self.selected='door';self.selection_text.set('Selected model' if self.asset_mode else 'Player arrival marker' if self.arrival_mode else 'NPC placement marker' if self.npc_mode else 'New entrance door');self.place(e);return
        if self.tool.get()=='Arrival':self.place(e,landing=True);return
        if self.timer is not None:self.draw()
        target=self.target();mode=self.tool.get()
        if mode=='Rotate' and target:
            x,y,_=self.camera.project(target['x'],target['y'],target['offset'])
            if math.hypot(e.x-x,e.y-y)<40:self.object_drag=('Rotate',e.x,e.y,dict(target),None);return
        if mode=='Scale' and self.asset_mode and self.selected=='door' and target:
            x,y,_=self.camera.project(target['x'],target['y'],target['offset'])
            if max(abs(e.x-x),abs(e.y-y))<=40:self.object_drag=('Scale',e.x,e.y,dict(target),None);return
        for key,(a,b,vec,col) in self.handles.items():
            if mode in ('Move','Move object') and math.hypot(*vec)>self.camera.scale*.08 and math.hypot(e.x-a[0],e.y-a[1])>9 and segment_distance(e.x,e.y,a,b)<MOVE_HANDLE_HIT and target:
                self.object_drag=(key,e.x,e.y,dict(target),vec);return
        if target and mode in ('Move','Move object'):
            x,y,_=self.camera.project(target['x'],target['y'],target['offset'])
            if math.hypot(e.x-x,e.y-y)<12:self.object_drag=('XY',e.x,e.y,dict(target),None);return
        marker=self.landing_target()
        if marker and math.hypot(e.x-self.camera.project(marker['x'],marker['y'],marker['offset'])[0],e.y-self.camera.project(marker['x'],marker['y'],marker['offset'])[1])<12:
            self.selected='landing';self.selection_text.set('Player landing');self.refresh_fields();self.schedule()
            if mode in ('Move','Move object'):self.object_drag=('XY',e.x,e.y,dict(marker),None)
            return
        o=self.pick_reference(e)
        if o is not None:
            o=self.door() if o.get('npc_preview') or (self.asset_mode and 'ref' not in o) else o
            self.select_object(o)
            if mode in ('Move','Move object') and o.get('ref','door')==self.selected:self.object_drag=('XY',e.x,e.y,dict(o),None)
    def pick_reference(self,e):
        best=None;cut=self.cut_z()
        for mesh,o in self.pick_scene:
            if mesh:
                hit=surface_position(self.camera,e.x,e.y,[(mesh,world_vertices(mesh,o,o['offset']))],cut if 'ref' in o or o.get('npc_preview') else math.inf,horizontal=False,return_depth=True)
                depth=hit[0] if hit else None
            else:
                x,y,d=self.camera.project(o['x'],o['y'],o['offset']);depth=d if math.hypot(e.x-x,e.y-y)<9 else None
            if depth is not None and (best is None or depth<best[0]):best=(depth,o)
        return best[1] if best else None
    def draw_handles(self):
        o=self.transform_anchor() if hasattr(self,'transform_anchor') else self.target()
        if not o:return
        c=self.canvas;self.handles={k:v for k,v in axis_handles(self.camera,o,o['offset']).items() if math.hypot(*v[2])>self.camera.scale*.08};x,y,_=self.camera.project(o['x'],o['y'],o['offset'])
        for key,(a,b,vec,col) in self.handles.items():
            draw_move_handle(c,key,a,b,col,tags='move-handle')
        c.create_rectangle(x-5,y-5,x+5,y+5,outline='#ffffff',width=2,tags='move-handle')
    def update_target(self,values):
        o=self.target()
        if not o or not all(math.isfinite(v) and abs(v)<1e8 for v in values.values()):return
        if self.selected=='door':
            if self.asset_mode and 'scale' in values and not .01<=values['scale']<=10:return
            if any(k in values and abs(values[k]-o[k])>.00051 for k in ('x','y','offset')):self.npc_position_confirmed=True
            for k,v in values.items():self.vars['z' if k=='offset' else k].set(f'{v:.3f}')
        elif self.selected=='landing':
            o.update(values);self.manual_landing=dict(x=o['x'],y=o['y'],z=o['offset'],angle=o['angle']%360)
        else:
            o.update(values);key=str(o['ref']);original=self.originals[o['ref']];new={k:o[k] for k in ('x','y','offset','angle')}
            if all(abs(new[k]-original[k])<1e-5 for k in new):self.moves.pop(key,None)
            else:self.moves[key]=new
        self.refresh_fields();self.schedule()
    def drag_object(self,e):
        if not self.object_drag:return
        key,x,y,o,vec=self.object_drag;dx,dy=e.x-x,e.y-y
        if key=='Rotate':self.update_target({'angle':(o['angle']+dx*.7)%360});return
        if key=='Scale' and self.asset_mode:
            from object_gestures import transform_values
            self.update_target(transform_values(self.camera,o,dx,dy,'move',(None,True,False)));return
        if key=='XY':
            try:a=plane_position(self.camera,x,y,o['offset']);b=plane_position(self.camera,e.x,e.y,o['offset']);self.update_target({'x':o['x']+b[0]-a[0],'y':o['y']+b[1]-a[1]})
            except ValueError:pass
        else:
            k={'X':'x','Y':'y','Z':'offset'}[key];self.update_target({k:o[k]+axis_delta(vec,dx,dy)})
    def rotate_selected(self,delta):
        if self.selected=='door':self.rotate(delta);return
        o=self.target()
        if o:self.update_target({'angle':(o['angle']+delta)%360})
    def nudge_z(self,delta):
        o=self.target()
        if o:self.update_target({'offset':o['offset']+delta})
    def reset_selected(self):
        o=self.target()
        if self.selected=='landing':self.reset_landing();return
        if o and self.selected!='door':self.update_target({k:self.originals[o['ref']][k] for k in ('x','y','offset','angle')})
        else:self.note.set('Select an original object to restore its initial transform.')
    def rotate(self,delta):
        try:self.vars['angle'].set(f'{(float(self.vars["angle"].get())+delta)%360:g}')
        except ValueError:self.vars['angle'].set('0')
        self.refresh_fields()
    def reverse(self):
        if self.manual_landing is not None:
            self.note.set('Move the custom landing marker directly, or reset it to automatic.');return
        try:self.vars['distance'].set(f'{-float(self.vars["distance"].get()):g}')
        except ValueError:self.vars['distance'].set('-160')
    def turn(self):
        if self.manual_landing is not None:self.manual_landing['angle']=(self.manual_landing['angle']+180)%360;self.refresh_fields();self.schedule()
        else:self.vars['turn'].set('0' if self.vars['turn'].get()=='180' else '180')
    def apply(self):
        controller=getattr(self.route,'npc_controller',None)
        if self.preview_mode and controller is not None and controller.click(e,self,original=True):return 'break'
        if self.preview_mode:return
        self.commit_fields()
        if self.fields_dirty:return
        if self.npc_mode:
            if not self.npc_position_confirmed:
                self.note.set('Click the floor or terrain, or deliberately adjust the position before confirming. The initial marker is only a guide.');return
            d=self.door()
            if not d:self.note.set('Enter valid arrival coordinates.' if self.arrival_mode else 'Enter valid NPC position coordinates.');return
            try:self.route.accept_position(d)
            except ValueError as exc:self.note.set(str(exc));return
            if not self.embedded:self.close()
            else:self.note.set('NPC placement saved to project.');self.schedule()
            return
        if not self.door():self.note.set('Enter valid door coordinates and landing settings first.');return
        if self.mojave is not None:
            d=self.door()
            if (math.floor(d['x']/4096),math.floor(d['y']/4096))!=self.mojave:self.note.set('Keep the door within the loaded Mojave cell.');return
        for k,v in self.vars.items():self.route.values[k].set(v.get())
        self.route.manual_landing=copy.deepcopy(self.manual_landing);self.route.draw_back();self.route.moves=copy.deepcopy(self.moves);self.route.status.set(f'Original-game door placed · {len(self.moves)} moved objects. Save two-way connection to commit.');self.close()
    def mesh(self,base,priority=False):
        if base in self.local_meshes:return self.local_meshes[base]
        if base in self.app.mesh_cache:
            mesh=self.app.mesh_cache[base][0]
            # Retain a bounded room-local mesh set to avoid cache thrash.
            if len(self.local_meshes)<160:self.local_meshes[base]=mesh
            return mesh
        if len(self.local_meshes)>=160 and not priority:return None
        return self.app.scene_mesh_for(base,priority)
    def draw(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.embedded and not self.winfo_ismapped():return
        start=time.perf_counter();c=self.canvas;cam=self.camera;c.delete('all');cam.width=max(1,c.winfo_width());cam.height=max(1,c.winfo_height());self.geometry_faces=[];scene=[];proxies=[];door=self.door();self.apply_btn.state(['!disabled'] if door else ['disabled'])
        cut_z=self.cut_z();self.handles={};self.pick_scene=[]
        visible=[o for o in self.refs if self.show_disabled.get() or not o['disabled']];loading=False
        selected_keys=set(self.selection_keys()) if hasattr(self,'selection_keys') else {self.selected}
        # Prioritize nearby assets and the selected door when the async queue is full.
        for o in ([door] if door and (not self.npc_mode or self.asset_mode) else [])+sorted(visible,key=lambda o:(o['ref']!=-999,math.hypot(o['x']-cam.x,o['y']-cam.y))):
            selected=(o is door and self.selected=='door') or o.get('ref') in selected_keys;mesh=self.mesh(o['base'],o is door or o.get('ref')==self.selected)
            if mesh:scene.append((mesh,o,selected))
            else:
                proxies.append((o,selected));loading|=o['base'] in self.app.mesh_pending
        renderer=self.app.renderer if self.app.use_gl.get() and not self.gl_failed else None;rendered=False
        actor_rows,actor_messages=(getattr(self.route,'npc_models',lambda *args:([],{}))(cam,door,cut_z) if renderer else ([],{}))
        active=getattr(getattr(self.route,'manager',None),'actor',None)
        real_active=any(k==active for k,_,_,_ in actor_rows)
        controller=getattr(self.route,'npc_controller',None)
        show_actor_preview=controller is None or controller.show_models.get()
        draft_proxy=None
        if door and self.npc_mode and not self.asset_mode and not real_active and show_actor_preview:
            from ftt.actors.npc_placement_proxy import human_proxy
            draft_proxy=human_proxy()
        if self.direct and not renderer:self.close_native();self.use_direct.set(False)
        if renderer:
            try:
                if sample("vanilla-render"):
                    log.info("Vanilla interior render: cell=%08X | %sx%s | meshes=%s | native=%s",self.cell_id,cam.width,cam.height,len(scene),bool(self.direct))
                renderer.begin(cam,wire=bool(getattr(self,'wire',None) and self.wire.get()))
                if getattr(self,'scene_edit',False):
                    from lighting import sources,configure_exterior
                    configure_exterior(renderer,cam,sources(self.app.game_master,visible,lambda o:o['offset']),night=self.night.get(),enabled=self.light_preview.get(),wire=self.wire.get())
                try:
                    for mesh,o,selected in scene:
                        if o is door:renderer.draw(mesh,(o['x'],o['y'],o['offset'],o['angle'],o['scale']),selected=selected)
                    renderer.clip_ceiling(cut_z if math.isfinite(cut_z) else None)
                    for mesh,o,selected in scene:
                        if o is not door:
                            if o['ref']==-999:
                                if self.app.land_textured.get():
                                    for path,tex in getattr(mesh,'original_materials',{}).items():
                                        _,raw,_=self.app.land_for(tex)
                                        if raw:mesh.textures[path]=raw
                                        else:loading|=tex in self.app.land_pending
                                else:mesh.textures.clear()
                            renderer.draw(mesh,(o['x'],o['y'],o['offset'],o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0)),selected=selected,terrain=o['ref']==-999)
                    for key,mesh,t,b in actor_rows:renderer.draw(mesh,t)
                    if draft_proxy is not None:renderer.draw(draft_proxy,(door['x'],door['y'],door['offset'],door['angle'],1.,0.,0.))
                    if getattr(self,'scene_edit',False):self.draw_ghost_gl(renderer)
                finally:renderer.clip_ceiling()
                if not self.direct:self.readback(renderer)
                rendered=True
            except Exception as exc:
                log.exception('Interior OpenGL rendering failed')
                if self.direct:self.native_failed(exc)
                self.gl_failed=True;c.delete('all')
        faces=[];budget=24000
        for mesh,o,selected in scene:
            if not rendered:
                if len(mesh.faces)>budget:proxies.append((o,selected));continue
                vertices=world_vertices(mesh,o,o['offset']);budget-=len(mesh.faces)
                if math.isfinite(cut_z) and o is not door:
                    tris=clip_triangles(vertices,mesh.faces,cut_z);vertices=[v for tri in tris for v in tri];clipped=SimpleNamespace(faces=[(i,i+1,i+2) for i in range(0,len(vertices),3)]);faces.extend(projected_faces(clipped,vertices,cam,len(clipped.faces),selected))
                else:faces.extend(projected_faces(mesh,vertices,cam,len(mesh.faces),selected))
            self.pick_scene.append((mesh,o))
            if o is not door:self.geometry_faces.append((mesh,o))
        if not rendered:
            if door and self.npc_mode and not self.asset_mode and show_actor_preview:
                from ftt.actors.npc_placement_proxy import human_proxy
                draft_proxy=human_proxy();faces.extend(projected_faces(draft_proxy,world_vertices(draft_proxy,door,door['offset']),cam,cut_z=cut_z if math.isfinite(cut_z) else None))
            for _,q,col in sorted(faces,key=lambda v:v[0],reverse=True):c.create_polygon(*[v for p in q for v in p[:2]],fill='' if getattr(self,'wire',None) and self.wire.get() else col,outline=col if getattr(self,'wire',None) and self.wire.get() else '')
        for o,selected in proxies:
            if o is not door and o['offset']>cut_z:continue
            self.pick_scene.append((None,o));x,y,_=cam.project(o['x'],o['y'],o['offset']);col='#e8c081' if selected else '#85929d';c.create_rectangle(x-4,y-4,x+4,y+4,outline=col); 
        # Draft position is rendered without changing the saved project until Apply.
        self.actor_model_hit=None
        if rendered and door and self.npc_mode:
            active=getattr(getattr(self.route,'manager',None),'actor',None)
            for key,mesh,t,b in actor_rows:
                if key==active:
                    self.actor_model_hit=b
                    c.create_rectangle(*b[:4],outline='#e8c081',dash=(3,3))
                    self.pick_scene.append((mesh,dict(door,angle=t[3],npc_preview=True)))
        if draft_proxy is not None and door:
            from ftt.actors.npc_world_preview import screen_bounds
            t=(door['x'],door['y'],door['offset'],door['angle'],1.,0.,0.)
            self.actor_model_hit=screen_bounds(draft_proxy,t,cam,cut_z)
            if self.actor_model_hit:self.pick_scene.append((draft_proxy,dict(door,npc_preview=True)))
        self.original_npc_hits=[(key,bounds) for key,_,_,bounds in actor_rows] if rendered else []
        controller=getattr(self.route,'npc_controller',None)
        if controller is not None:
            from ftt.actors.npc_placement import local_actors
            active_key=controller.key if controller.active() else None
            draft_key=getattr(self.route.manager,'actor',None)
            marker_rows=((key,d['name'],p) for key,d,p in local_actors(self.app.world,(-1,self.cell_id),self.app.game_master) if key!=draft_key and controller.visible.get())
        else:marker_rows=((None,label,p) for label,p in getattr(self.route,'markers',lambda:())())
        for key,label,p in marker_rows:
            if p['z']>cut_z:continue
            x,y,z,aa=p['x'],p['y'],p['z'],math.radians(p['angle']);pt=cam.project(x,y,z);tip=cam.project(x+100*math.sin(aa),y+100*math.cos(aa),z)
            col='#ffd78b' if controller is not None and key==active_key else '#79b7d6';tags=('npc:'+key,) if key is not None else ()
            c.create_oval(pt[0]-6,pt[1]-6,pt[0]+6,pt[1]+6,outline=col,width=2,tags=tags);c.create_line(*pt[:2],*tip[:2],fill=col,width=2,arrow='last',tags=tags);c.create_text(pt[0]+10,pt[1]-12,text=label,fill=col,anchor='w',tags=tags)
        if controller is not None:controller.patrol.draw(c,cam.project,self.app.world)
        if door and self.npc_mode:
            x,y,z,a=door['x'],door['y'],door['offset'],door['angle'];p=cam.project(x,y,z);aa=math.radians(a);tip=cam.project(x+100*math.sin(aa),y+100*math.cos(aa),z);c.create_oval(p[0]-7,p[1]-7,p[0]+7,p[1]+7,outline='#e8c081',width=3);c.create_line(*p[:2],*tip[:2],fill='#e8c081',width=3,arrow='last');c.create_text(p[0]+10,p[1]-15,text=self.route.npc_name+(' · preview' if draft_proxy is not None else ''),fill='#e8c081',anchor='w');self.coords.set(f'{"Model" if self.asset_mode else "Arrival" if self.arrival_mode else "NPC"}: X {x:.1f}  Y {y:.1f}\nZ {z:.1f} · {a%360:g}°'+(f' · Scale {door["scale"]:g}×' if self.asset_mode else ''))
        elif door:
            x,y,z,a=door['x'],door['y'],door['offset'],door['angle'];arr=self.landing_pose();p=cam.project(x,y,z);aa=math.radians(a);p1=cam.project(x-48*math.cos(aa),y+48*math.sin(aa),z);p2=cam.project(x+48*math.cos(aa),y-48*math.sin(aa),z);c.create_line(*p1[:2],*p2[:2],fill='#e8c081',width=4);c.create_text(p[0]+8,p[1]-10,text='Map marker' if getattr(self,'fast_travel_preview',False) else 'Connected door' if self.project_mode else 'New door',fill='#e8c081',anchor='w');draw_marker(c,cam.project,(x,y,z),arr);self.coords.set(f'Player landing: X {arr[0]:.1f}  Y {arr[1]:.1f}\nZ {arr[2]:.1f} · {math.degrees(arr[5])%360:g}°')
        else:self.coords.set('' if getattr(self,'scene_edit',False) else 'No valid arrival position yet.' if self.arrival_mode else 'No valid NPC position yet.' if self.npc_mode else 'No valid door position yet.')
        target=self.transform_anchor() if hasattr(self,'transform_anchor') else self.target()
        if not self.fields_dirty:self.refresh_fields()
        self.selected_coords.set(f'Selected: X {target["x"]:.1f}  Y {target["y"]:.1f}\nZ {target["offset"]:.1f} · {target["angle"]:.1f}°' if target and self.selected!='door' else '')
        selected=self.selected_items() if getattr(self,'scene_edit',False) else [target] if target and 'base' in target else []
        for obj in selected[:128]:
            if obj.get('disabled'):continue
            mesh=self.mesh(obj['base'])
            if mesh and mesh.vertices:draw_selection_bounds(c,cam,mesh.bounds,obj,obj['offset'])
        if self.tool.get() in ('Move','Move object') and (not getattr(self,'scene_edit',False) or target and target.get('movable')):self.draw_handles()
        elif self.tool.get()=='Rotate' and target and (not getattr(self,'scene_edit',False) or target.get('movable')):
            px,py,_=cam.project(target['x'],target['y'],target['offset']);c.create_oval(px-30,py-30,px+30,py+30,outline='#79b7f2',width=3,tags='rotate-handle');c.create_text(px,py-41,text=f'Rotate {self.axis.get() if getattr(self,"scene_edit",False) else "Z"} · drag',fill='#79b7f2')
        elif self.tool.get()=='Scale' and target and (self.asset_mode and self.selected=='door' or getattr(self,'scene_edit',False) and target.get('movable')):
            px,py,_=cam.project(target['x'],target['y'],target['offset']);c.create_rectangle(px-30,py-30,px+30,py+30,outline='#79b7f2',width=3,tags='scale-handle');c.create_text(px,py-41,text='Scale · drag',fill='#79b7f2')
        if getattr(self,'scene_edit',False):self.draw_scene_overlays(rendered)
        if self.direct and rendered:
            try:self.direct.present(cam.width,cam.height)
            except Exception as exc:
                self.native_failed(exc)
                try:self.readback(renderer)
                except Exception:
                    log.exception('Interior readback fallback failed');self.gl_failed=True;self.draw();return
        backend=(renderer.backend+(' / native · no frame readback' if self.direct else ' / readback')) if rendered else 'Software'
        suffix=(' · native fallback: '+self.direct_error[:100]) if self.direct_error else (' · native unavailable on this platform / safe mode' if not self.app.native_allowed else '')
        self.backend.set(f'{backend} · {(time.perf_counter()-start)*1000:.0f} ms/frame'+suffix)
        self.status.set(f'{len(visible)} '+('scene references' if getattr(self,'scene_edit',False) else 'project objects' if self.project_mode else 'original references')+f' · {len(visible)+bool(door and not self.npc_mode)-len(proxies)} models · {len(proxies)} proxies · {self.skipped} unsupported refs'+(' · loading…' if loading else '')+f' · {len(self.moves)} moved · no collision validation')
        if loading:self.timer=self.after(180,self.draw)

    def readback(self,renderer):
        c=self.canvas;cam=self.camera;data=renderer.image(cam.width,cam.height)
        if self.photo is None:self.photo=tk.PhotoImage(master=c,data=data,format='PPM')
        else:self.photo.configure(data=data,format='PPM')
        item=c.create_image(0,0,anchor='nw',image=self.photo,tags='room-scene');c.tag_lower(item)


class VanillaInteriorPicker(VanillaSceneMixin,EditorWindow):
    pass

class EmbeddedOriginalScene(VanillaSceneMixin,ttk.Frame):
    pass
