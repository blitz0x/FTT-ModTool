"""First-person editor preview. Shares the existing GL context, not the game engine."""
from interiors import location_extent,extent
from window_policy import EditorWindow
from hitch_monitor import timed
import math,time,tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from dark_dialogs import messagebox
from viewport import Camera
from native_gl import CAP
from gpu_view import terrain_mesh
from terrain_visual import material_meshes
from mesh_view import axis_handles,axis_delta
from preferences import read_settings,update_settings
from ui_icons import icon
from hotkeys import dispatch_tool, tool_tip, show_reference, shortcut_modified
from ftt.travel.door_network import EXTERIOR,VANILLA,name as location_name
from preview_travel import portals,nearby,original_destination,original_cell_scene,original_cell_gate,cell_portals
from preview_physics import CollisionCache, Walker

EYE_HEIGHT=112.0
MOVE_KEYS={'w','a','s','d','q','e','up','down','left','right','shift_l','shift_r'}

@dataclass
class GameCamera(Camera):
    perspective: bool=True
    fov: float=75.0 # vertical field of view
    near: float=2.0
    far: float=65536.0
    background: tuple=(.38,.49,.60,1.)
    @property
    def focal(self):return self.height/(2*math.tan(math.radians(self.fov/2)))
    def project(self,x,y,z):
        c,s,sp,cp=self.axes();dx=x-self.x;dy=y-self.y;dz=z-self.z
        r=dx*c+dy*s;f=-dx*s+dy*c;u=f*sp+dz*cp;d=f*cp-dz*sp
        k=self.focal/max(self.near,d)
        return self.width/2+r*k,self.height/2-u*k,d
    def look(self,dx,dy):
        self.yaw=(self.yaw-dx*.22)%360;self.pitch=max(-85,min(85,self.pitch+dy*.22))
    def move(self,keys,speed,dt,fly=True):
        x=int('d' in keys or 'right' in keys)-int('a' in keys or 'left' in keys)
        y=int('w' in keys or 'up' in keys)-int('s' in keys or 'down' in keys)
        z=(int('e' in keys)-int('q' in keys)) if fly else 0
        n=math.sqrt(x*x+y*y+z*z)
        if not n:return False
        c,s,_,_=self.axes();k=speed*dt/n*(2 if keys&{'shift_l','shift_r'} else 1)
        self.x+=(x*c-y*s)*k;self.y+=(x*s+y*c)*k;self.z+=z*k;return True


def speed_value(value,default=300.):
    try:
        n=float(value)
        if math.isfinite(n) and 1<=n<=10000:return n
    except (TypeError,ValueError):pass
    return default


def start_camera(world,cell=None):
    if cell:
        x,y,z,angle=cell['spawn'];return GameCamera(x=x,y=y,z=z+EYE_HEIGHT,yaw=(180+angle)%360,pitch=0,extent=extent(cell),far=24000,exaggeration=1,background=(.045,.05,.065,1.))
    from ftt.travel.arrival import landing
    x,y,z,a=landing(world);return GameCamera(x=x,y=y,z=z-8+EYE_HEIGHT,yaw=(-a if world.route else a)%360,pitch=0,extent=max(world.extent),far=max(16000,max(world.extent)*2),exaggeration=1)


class GamePreview(EditorWindow):
    def __init__(self,app,interior=None,original=None):
        super().__init__(app);self.app=app;self.interior=interior;self.cell_slot=interior.cell_slot if interior else None;self.transition_note="";self.portal_key_down=False;self.remote_world=None;self.original_location=None;self.original_cell_id=original.cid if original else None;self.original_objects=[];self.original_terrain=None;self.original_spawn=None;self.original_label="";self.original_skipped=0
        self.title('Game Preview — '+(original.entry[0] if original else interior.cell()['name'] if interior else app.world.name));self.geometry('1100x720');self.minsize(900,480)
        self.protocol('WM_DELETE_WINDOW',self.close);self.configure(bg='#171c23');
        self.camera=start_camera(app.world,self.cell());self.keys=set();self.look_pos=None;self.drag=None;self.selected=None;self.candidate=None;self.scene=[];self.ground=None;self.terrain_cache={};self.terrain_token=None;self.water_key=None;self.water=None;self.timer=None;self.redraw_id=None;self.last=time.monotonic();self.last_speed=300.;self.fullscreen=False;self.closing=False;self.photo=None;self.image_id=None;self.pending=False;self.pending_retries=0;self.retry_wait=False;self.collision_cache=CollisionCache();self.walker=Walker();self.clearance_note=""
        prefs=read_settings(app.preferences_path);self.light_preview=tk.BooleanVar(value=True);self.night_lighting=tk.BooleanVar(value=app.night_lighting.get());self.light_markers=[];self.last_speed=speed_value(prefs.get('game_preview_speed'));self.speed=tk.StringVar(value=f'{self.last_speed:g}');self.fly=tk.BooleanVar(value=bool(prefs.get('game_preview_fly_interior',False) if interior else prefs.get('game_preview_fly_exterior',False)));self.show_tools=tk.BooleanVar(value=bool(prefs.get('game_preview_tools',False)));self.tool=tk.StringVar(value='Select');self.axis=tk.StringVar(value='X');self.selection_text=tk.StringVar(value='Click an object to select');self.collision=tk.BooleanVar(value=bool(prefs.get('game_preview_collision',True)));self.status=tk.StringVar(value='Walk uses visual mesh collision; Fly bypasses physics');self.toolbar_pos=(12,12);self.place_base=None;self.asset_chooser=None;self.right_start=None;self.right_moved=False
        if original:
            s=original.scene
            self.original_objects,self.original_terrain,self.original_skipped,self.original_label=original_cell_scene(app.world,original.cid,app.game_master)
            self.original_terrain=s.terrain;self.original_skipped=s.skipped;self.original_label=original.entry[0];self.original_location=original_cell_gate(app.world,original.cid,app.game_master)
            cam=s.camera;x,y=cam.x,cam.y
            if self.original_terrain:
                _,o=self.original_terrain;x=max(o['x']+32,min(o['x']+4064,x));y=max(o['y']+32,min(o['y']+4064,y))
            try:z=float(s.plane.get());z=z if math.isfinite(z) else cam.z
            except (ValueError,TypeError):z=cam.z
            self.original_spawn=(x,y,z,0.,0.,-math.radians(cam.yaw));self.camera=self.original_camera(self.original_spawn,self.original_terrain)
            # Snap to loaded support when available. Never silently use created-world terrain.
            support=self.collision_cache.scene(self).support(x,y,z+256)
            if support is not None:
                self.original_spawn=(x,y,support,0.,0.,-math.radians(cam.yaw));self.camera=self.original_camera(self.original_spawn,self.original_terrain)
            else:self.fly.set(True)
            if not self.original_terrain:self.night_lighting.set(False)
        top=ttk.Frame(self,padding=6);top.pack(fill='x');ttk.Label(top,text='Game Preview',style='Section.TLabel').pack(side='left',padx=(0,12));ttk.Label(top,text='Actor speed (units/s)').pack(side='left');self.speed_entry=ttk.Entry(top,width=8,textvariable=self.speed);self.speed_entry.pack(side='left',padx=4)
        self.speed_entry.bind('<Return>',self.save_speed);self.speed_entry.bind('<FocusOut>',self.save_speed)
        ttk.Checkbutton(top,text='Lighting',variable=self.light_preview,command=self.schedule).pack(side='left',padx=3);ttk.Checkbutton(top,text='Fly',variable=self.fly,command=self.physics_changed).pack(side='left',padx=6);self.tools_check=ttk.Checkbutton(top,text='Editing toolbar',variable=self.show_tools,command=self.toggle_tools);self.tools_check.pack(side='left',padx=6)
        self.night_button=ttk.Checkbutton(top,text='Night',variable=self.night_lighting,command=self.schedule);self.night_button.pack(side='left',padx=3)
        if interior or (original and not self.original_terrain):self.night_button.state(['disabled'])
        self.app.tooltips.attach(self.tools_check,'Edit, add, duplicate and delete project objects in the current preview location. Original reference protections remain in effect.')
        ttk.Button(top,text='Reset position',command=self.reset).pack(side='left',padx=3);ttk.Button(top,text='Full screen (F11)',command=self.toggle_fullscreen).pack(side='right',padx=3);ttk.Button(top,text='Exit preview',command=self.close).pack(side='right',padx=3)
        physics_bar=ttk.Frame(self,padding=(6,0,6,4));physics_bar.pack(fill='x');ttk.Checkbutton(physics_bar,text='Walk collision & gravity',variable=self.collision,command=self.physics_changed).pack(side='left');ttk.Button(physics_bar,text='Check player clearance',command=self.check_clearance).pack(side='left',padx=8);self.include_button=ttk.Button(physics_bar,text='Include location to edit',command=self.include_location);self.update_edit_access();ttk.Label(physics_bar,text='Visual mesh approximation · Fly bypasses collision',style='Hint.TLabel').pack(side='left');self.clearance_text=tk.StringVar(value='');ttk.Label(self,textvariable=self.clearance_text,wraplength=850,style='Hint.TLabel').pack(fill='x',padx=6)
        bottom=ttk.Frame(self,padding=5);bottom.pack(side='bottom',fill='x');status_label=ttk.Label(bottom,textvariable=self.status,wraplength=850);status_label.pack(side='left',fill='x',expand=True);bottom.bind('<Configure>',lambda e:status_label.configure(wraplength=max(240,e.width-12)));ttk.Label(self,text='WASD / arrows · Right drag look · Q/E down/up (Fly) · F use door · Shift faster · 1–4 select tools · F2 tools · Del delete · Ctrl+D duplicate · F1 help · Esc exit',padding=(5,2)).pack(side='bottom',fill='x')
        self.canvas=tk.Canvas(self,bg='#10151b',highlightthickness=0,takefocus=True);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self.schedule());self.canvas.bind('<KeyPress>',self.key_down);self.canvas.bind('<KeyRelease>',self.key_up);self.canvas.bind('<FocusOut>',self.clear_keys)
        self.canvas.bind('<Button-3>',self.look_start);self.canvas.bind('<B3-Motion>',self.look_move);self.canvas.bind('<ButtonRelease-3>',self.look_end);self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<B1-Motion>',self.transform_drag);self.canvas.bind('<ButtonRelease-1>',self.transform_end)
        self.bind('<Escape>',self.escape);self.bind('<F11>',lambda e:(self.toggle_fullscreen(),'break')[1]);self.bind('<F2>',self.toggle_tools_hotkey);self.bind('<Control-z>',lambda e:self.history(e,False));self.bind('<Control-y>',lambda e:self.history(e,True));self.bind('<Control-Shift-Z>',lambda e:self.history(e,True))
        self.floating=ttk.Frame(self.canvas,padding=7,relief='ridge');head=ttk.Frame(self.floating);head.pack(fill='x');label=ttk.Label(head,text='Edit objects  ↔',style='Section.TLabel',cursor='fleur');label.pack(side='left');label.bind('<Button-1>',self.toolbar_start);label.bind('<B1-Motion>',self.toolbar_drag);ttk.Button(head,text='×',width=3,command=lambda:(self.show_tools.set(False),self.toggle_tools())).pack(side='right')
        from scene_toolbar import build_toolbar,TOOLS
        modes,self.tool_buttons=build_toolbar(self.floating,app,self.tool,self.tool_changed,tools=TOOLS[:4]);modes.pack(fill='x',pady=4)
        axes=ttk.Frame(self.floating);axes.pack(fill='x');ttk.Label(axes,text='Axis:').pack(side='left')
        for axis in 'XYZ':ttk.Radiobutton(axes,text=axis,variable=self.axis,value=axis,command=self.focus_canvas).pack(side='left')
        ttk.Button(axes,text='Undo',command=lambda:self.history(None,False)).pack(side='right');ttk.Button(axes,text='Redo',command=lambda:self.history(None,True)).pack(side='right')
        actions=ttk.Frame(self.floating);actions.pack(fill='x',pady=(4,0));self.add_button=ttk.Button(actions,text='Add asset…',command=self.choose_asset);self.add_button.pack(side='left');self.copy_button=ttk.Button(actions,text='Duplicate',command=lambda:self.edit_object('duplicate'));self.copy_button.pack(side='left',padx=3);self.delete_button=ttk.Button(actions,text='Delete',command=lambda:self.edit_object('delete'));self.delete_button.pack(side='left')
        ttk.Label(self.floating,textvariable=self.selection_text,wraplength=330).pack(anchor='w',pady=(4,0));self.toggle_tools();self.focus_canvas();self.schedule();self.begin_physics()
        from window_policy import refresh_on_focus
        self.edit_revision=getattr(app,'workspace_revision',0)
        refresh_on_focus(self,app,self.reconcile_on_focus)
    def reconcile_on_focus(self):
        if self.edit_revision!=self.app.workspace_revision:self.reconcile_workspace()
        self.edit_revision=self.app.workspace_revision
    def reconcile_workspace(self):
        self.place_base=None
        self.drag=None;self.candidate=None;self.selected=None
        self.refresh_remote_world()
        if self.original_cell_id is not None:
            try:self.original_objects,self.original_terrain,self.original_skipped,self.original_label=original_cell_scene(self.app.world,self.original_cell_id,self.app.game_master);self.original_location=original_cell_gate(self.scene_world(),self.original_cell_id,self.app.game_master)
            except (ValueError,OSError,KeyError) as exc:
                self.transition_note='Original preview refresh failed: '+str(exc)
                self.original_objects=[];self.original_terrain=None;self.fly.set(True)
        self.update_edit_access()
        if self.readonly_scene():self.floating.place_forget()
        elif self.show_tools.get():self.floating.place(x=self.toolbar_pos[0],y=self.toolbar_pos[1])
        if self.cell_slot is not None and not self.cell() and not self.readonly_scene():
            self.cell_slot=None;self.camera=start_camera(self.scene_world());self.night_button.state(['!disabled']);self.title('Game Preview — '+self.location_label())
        self.terrain_cache.clear();self.terrain_token=None;self.reset_physics();self.update_selection();self.schedule()
    def scene_world(self):return getattr(self,'remote_world',None) or self.app.world
    def is_original(self):return self.original_cell_id is not None or self.original_location is not None
    def readonly_scene(self):
        if self.is_original():return self.original_cell_id is None or str(self.original_cell_id) not in self.app.world.original_areas
        remote=getattr(self,'remote_world',None)
        return bool(remote and any(self.app.world.custom_records.get(k)!=v for k,v in remote.custom_records.items()))
    def update_edit_access(self):
        self.tools_check.state(['disabled'] if self.readonly_scene() else ['!disabled'])
        if self.is_original() and self.readonly_scene() and self.original_cell_id is not None:
            self.include_button.pack(side='left',padx=3)
        else:self.include_button.pack_forget()
    def include_location(self):
        if not self.is_original() or self.original_cell_id is None:return
        try:
            from original_locations import checked
            checked(self.app.game_master,self.original_cell_id)
            self.app.set_original_area_included(self.original_cell_id,True)
        except (ValueError,OSError,KeyError) as exc:
            self.transition_note=str(exc);self.schedule();return
        self.show_tools.set(True);self.reconcile_workspace();self.focus_canvas()
    def refresh_remote_world(self):
        if self.remote_world is None:return
        from multiworld import worlds
        slot=self.remote_world.world_slot
        self.remote_world=worlds(self.app.world).get(slot)
        missing=self.remote_world is None
        if self.remote_world is self.app.world:self.remote_world=None
        if missing and not self.is_original():
            self.cell_slot=None;self.camera=start_camera(self.app.world);self.title('Game Preview — '+self.app.world.name)
    def portal_candidates(self):
        if self.original_cell_id is not None:return cell_portals(self.app.world,self.original_cell_id,self.app.game_master)
        return portals(self.scene_world(),self.location(),self.app.game_master,self.app.world)
    def nearby_portal(self):
        return nearby(self.scene_world(),self.location(),self.camera,EYE_HEIGHT,self.app.game_master,self.app.world,cell_id=self.original_cell_id)
    def editable_object(self,o):return bool(o and not self.readonly_scene() and (not self.is_original() or o.get('movable',False)))
    def cell(self):return next((c for c in self.scene_world().interiors if c['slot']==self.cell_slot),None) if self.cell_slot is not None else None
    def location(self):return self.original_location if self.is_original() else EXTERIOR if self.cell_slot is None else self.cell_slot
    def location_label(self):return self.original_label if self.is_original() else location_name(self.scene_world(),self.location())
    def objects(self):return self.original_objects if self.is_original() else (self.cell() or {}).get('objects',[]) if self.cell_slot is not None else self.scene_world().objects
    def obj(self):return None if self.readonly_scene() else next((o for o in self.objects() if o['slot']==self.selected),None)
    def z(self,o):return o['offset'] if self.cell_slot is not None or self.is_original() else self.scene_world().height(o['x'],o['y'])+o['offset']
    def focus_canvas(self):self.canvas.focus_set();self.schedule()
    def save_speed(self,e=None):
        self.last_speed=speed_value(self.speed.get(),self.last_speed);self.speed.set(f'{self.last_speed:g}');self.save_options(focus=False)
        if e and getattr(e,'keysym','')=='Return':self.focus_canvas();return 'break'
    def save_options(self,focus=True):
        if self.is_original() or self.readonly_scene():
            try:update_settings(self.app.preferences_path,game_preview_speed=self.last_speed,game_preview_collision=self.collision.get(),game_preview_tools=self.show_tools.get() if not self.readonly_scene() else read_settings(self.app.preferences_path).get('game_preview_tools',False))
            except OSError:pass
            if focus:self.focus_canvas()
            return
        try:update_settings(self.app.preferences_path,game_preview_speed=self.last_speed,game_preview_collision=self.collision.get(),game_preview_tools=self.show_tools.get(),**{('game_preview_fly_interior' if self.cell_slot is not None else 'game_preview_fly_exterior'):self.fly.get()})
        except OSError:pass
        if focus:self.focus_canvas()
    def toggle_tools(self):
        if self.show_tools.get() and not self.readonly_scene():self.floating.place(x=self.toolbar_pos[0],y=self.toolbar_pos[1])
        else:self.place_base=None;self.floating.place_forget();self.selected=None;self.drag=None;self.candidate=None;self.selection_text.set('Click an object to select')
        self.update_selection();self.save_options();self.schedule()
    def toggle_tools_hotkey(self,e=None):
        if not self.readonly_scene():self.show_tools.set(not self.show_tools.get());self.toggle_tools()
        return 'break'
    def toolbar_start(self,e):self.toolbar_origin=(e.x_root,e.y_root,*self.toolbar_pos)
    def toolbar_drag(self,e):
        x,y,a,b=self.toolbar_origin;self.toolbar_pos=(max(0,min(self.canvas.winfo_width()-self.floating.winfo_width(),a+e.x_root-x)),max(0,min(self.canvas.winfo_height()-self.floating.winfo_height(),b+e.y_root-y)));self.floating.place(x=self.toolbar_pos[0],y=self.toolbar_pos[1])
    def tool_changed(self):
        self.place_base=None;self.candidate=None;self.drag=None
        if self.tool.get()=='Rotate':self.axis.set('Z')
        self.update_selection();self.focus_canvas()
    def toggle_fullscreen(self):self.fullscreen=not self.fullscreen;self.attributes('-fullscreen',self.fullscreen);self.focus_canvas()
    def reset(self):
        if self.is_original():
            self.camera=self.original_camera(self.original_spawn,self.original_terrain)
        else:self.camera=start_camera(self.scene_world(),self.cell())
        self.transition_note="";self.reset_physics();self.focus_canvas()
    @staticmethod
    def original_camera(pose,terrain):
        x,y,z,_,_,a=pose
        return GameCamera(x=x,y=y,z=z+EYE_HEIGHT,yaw=(-math.degrees(a))%360,pitch=0,extent=8192,far=24000,exaggeration=1,background=(.38,.49,.60,1.) if terrain else (.045,.05,.065,1.))
    def clear_keys(self,e=None):self.keys.clear();self.look_pos=None;self.portal_key_down=False
    def activate_tool_hotkey(self,name):
        if self.readonly_scene():return
        if not self.show_tools.get():self.show_tools.set(True);self.toggle_tools()
        self.tool.set(name);self.tool_changed()
    def key_down(self,e):
        if dispatch_tool(e,'preview',self.activate_tool_hotkey,bool(self.drag or self.look_pos)):return 'break'
        k=e.keysym.lower()
        if k=='delete' and not shortcut_modified(e.state):
            if self.show_tools.get():self.edit_object('delete')
            return 'break'
        if k=='d' and e.state&4 and not __import__('hotkeys').alt_pressed(e.state):
            if self.show_tools.get():self.edit_object('duplicate')
            return 'break'
        if shortcut_modified(e.state,allow_shift=True):return
        if k=='f' and not shortcut_modified(e.state):
            if not self.portal_key_down and not self.drag:
                self.portal_key_down=True;self.use_door()
            return 'break'
        if k=='f1':self.clear_keys();show_reference(self);return 'break' 
        if k in MOVE_KEYS:
            if self.timer is None:self.last=time.monotonic()
            self.keys.add(k)
            if self.timer is None:self.timer=self.after(0,self.tick)
            return 'break'
    def key_up(self,e):
        self.keys.discard(e.keysym.lower())
        if e.keysym.lower()=='f':self.portal_key_down=False
    def use_door(self):
        w=self.scene_world();p=self.nearby_portal()
        if not p:self.transition_note='No project gate in this cell.' if self.is_original() and self.location() is None else 'Move closer and face a connected door.';self.schedule();return False
        original=p.destination<=VANILLA
        remote=getattr(self,'remote_world',None)
        if p.world_slot is not None:
            from multiworld import worlds
            w=worlds(self.app.world)[p.world_slot]
            # Missing project-specific model definitions cannot be silently substituted.
            if any(k not in self.app.world.custom_records or self.app.world.custom_records[k]!=v for k,v in w.custom_records.items()):
                self.transition_note='Destination uses custom objects not loaded in this editor. Open it in Project Explorer first.';self.schedule();return False
            remote=None if p.world_slot==self.app.world.world_slot else w
        cid=None
        if original:
            try:
                cid=p.original_cell if p.original_cell is not None else original_destination(w,p.destination,self.app.game_master)
                refs,terrain,skipped,_=original_cell_scene(self.app.world,cid,self.app.game_master)
            except (ValueError,OSError,KeyError) as exc:
                self.transition_note='Cannot load destination: '+str(exc);self.schedule();return False
        self.save_options(focus=False)
        self.place_base=None
        self.remote_world=remote
        self.original_cell_id=cid
        self.original_location=p.destination if original else None
        self.original_objects=refs if original else [];self.original_terrain=terrain if original else None;self.original_spawn=p.pose if original else None;self.original_label=p.label if original else '';self.original_skipped=skipped if original else 0
        self.cell_slot=None if original or p.destination==EXTERIOR else p.destination
        self.camera=self.original_camera(p.pose,terrain) if original else start_camera(w,self.cell());x,y,z,_,_,a=p.pose;self.camera.x=x;self.camera.y=y;self.camera.z=z+EYE_HEIGHT;self.camera.yaw=(-math.degrees(a))%360
        prefs=read_settings(self.app.preferences_path);self.fly.set(False if original else bool(prefs.get('game_preview_fly_interior',False) if self.cell_slot is not None else prefs.get('game_preview_fly_exterior',False)))
        self.update_edit_access()
        if self.readonly_scene():self.floating.place_forget()
        elif self.show_tools.get():self.floating.place(x=self.toolbar_pos[0],y=self.toolbar_pos[1])
        if original and not terrain:self.night_lighting.set(False)
        self.night_button.state(['disabled'] if self.cell_slot is not None or (original and not terrain) else ['!disabled']);self.title('Game Preview — '+self.location_label());self.selected=None;self.drag=None;self.candidate=None;self.scene=[];self.light_markers=[];self.ground=None;self.water_key=None;self.keys.clear();self.look_pos=None;self.transition_note='Arrived: '+p.label;self.update_selection();self.reset_physics();self.check_clearance(arrival=True);return True
    def physics_active(self):return self.collision.get() and not self.fly.get()
    def begin_physics(self):
        if self.physics_active() and self.timer is None and not self.closing:
            self.last=time.monotonic();self.timer=self.after(150,self.tick)
    def reset_physics(self):
        self.walker.reset();self.collision_cache.clear();self.clearance_note=''
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        self.begin_physics()
    def physics_changed(self):
        self.reset_physics();self.save_options();self.schedule()
    def check_clearance(self,arrival=False):
        try:
            scene=self.collision_cache.scene(self);cam=self.camera
            result=scene.clearance(cam.x,cam.y,cam.z-EYE_HEIGHT)
            missing=self.collision_cache.missing+self.original_skipped
            if missing:result+=f' • incomplete: {missing} nearby/unsupported model(s)'
            self.clearance_note=('Saved door arrival: ' if arrival else 'Player clearance: ')+result;self.schedule()
        except Exception as exc:self.clearance_note='Clearance check unavailable: '+str(exc);self.schedule()
        self.focus_canvas()
    @timed("Game Preview movement / physics")
    def tick(self):
        self.timer=None
        if self.closing:return
        now=time.monotonic();dt=min(.12,max(0,now-self.last));self.last=now
        cam=self.camera;old=(cam.x,cam.y,cam.z);active=self.physics_active();moving=bool(self.keys & (MOVE_KEYS-{'shift_l','shift_r'}))
        if active:
            try:
                scene=self.collision_cache.scene(self)
                if moving and self.walker.suspended:self.walker.reset()
                if not self.walker.suspended:
                    cam.move(self.keys,speed_value(self.speed.get(),self.last_speed),dt,False)
                    dx,dy=cam.x-old[0],cam.y-old[1];cam.x,cam.y,cam.z=old
                    x,y,z=self.walker.move(scene,(old[0],old[1],old[2]-EYE_HEIGHT),dx,dy,dt)
                    cam.x,cam.y,cam.z=x,y,z+EYE_HEIGHT
                if moving:self.transition_note='';self.clearance_note=''
            except Exception as exc:
                cam.x,cam.y,cam.z=old;self.walker.suspended=True;self.walker.note='Physics unavailable — use Fly: '+str(exc)
                import logging;logging.getLogger(__name__).exception('Preview physics failed')
        elif cam.move(self.keys,speed_value(self.speed.get(),self.last_speed),dt,self.fly.get()):
            self.transition_note='';self.clearance_note=''
            if self.is_original():
                if self.original_terrain:
                    _,o=self.original_terrain;cam.x=max(o['x'],min(o['x']+4095.99,cam.x));cam.y=max(o['y'],min(o['y']+4095.99,cam.y))
            else:
                limit=location_extent(self.scene_world(),self.cell_slot) if self.cell_slot is not None else self.scene_world().size*4096
                cam.x=max(0,min(limit-.01,cam.x));cam.y=max(0,min((location_extent(self.scene_world(),self.cell_slot) if self.cell_slot is not None else self.scene_world().extent[1])-.01,cam.y))
                if self.cell_slot is None and not self.fly.get():cam.z=self.scene_world().height(cam.x,cam.y)+EYE_HEIGHT
        if moving or old!=(cam.x,cam.y,cam.z) or (active and self.walker.note):self.schedule()
        if moving or (active and not self.walker.grounded and not self.walker.suspended):self.timer=self.after(33,self.tick)
    def look_start(self,e):self.focus_canvas();self.look_pos=(e.x,e.y);self.right_start=(e.x,e.y);self.right_moved=False
    def look_move(self,e):
        if self.look_pos:
            if self.right_start and math.hypot(e.x-self.right_start[0],e.y-self.right_start[1])>4:self.right_moved=True
            x,y=self.look_pos;self.camera.look(e.x-x,e.y-y);self.look_pos=(e.x,e.y);self.schedule()
    def look_end(self,e):
        self.look_pos=None
        if self.right_start is not None and not self.right_moved and self.show_tools.get() and not self.readonly_scene():
            self.right_start=None;self.context_menu(e)
        self.right_start=None
    def context_menu(self,e):
        self.selected=self.pick(e.x,e.y);self.update_selection();self.schedule()
        from preview_edit import can_change
        m=tk.Menu(self,tearoff=False);state='normal' if can_change(self,self.obj()) else 'disabled'
        m.add_command(label='Delete selected object (Del)',state=state,command=lambda:self.edit_object('delete'));m.add_command(label='Duplicate selected object (Ctrl+D)',state=state,command=lambda:self.edit_object('duplicate'));m.add_separator();m.add_command(label='Add asset…',command=self.choose_asset)
        try:m.tk_popup(e.x_root,e.y_root)
        finally:m.grab_release()
    def choose_asset(self):
        if self.readonly_scene() or not self.app.game_master:return
        from preview_edit import AssetChooser
        if self.asset_chooser and self.asset_chooser.winfo_exists():self.asset_chooser.lift();return
        self.asset_chooser=AssetChooser(self)
    def begin_asset_placement(self,base):
        self.place_base=base;self.selected=None;self.drag=None;self.candidate=None;self.tool.set('Select');self.update_selection();self.schedule()
    def surface_at(self,x,y):
        from preview_edit import surface_point
        r=self.app.renderer;cam=self.camera
        if not r or not 0<=x<cam.width or not 0<=y<cam.height:return None
        self.render_pick_scene();return surface_point(cam,int(x),int(y),r.depth_pixel(int(x),int(y),cam.height))
    def edit_object(self,action,point=None):
        from preview_edit import edit
        if self.drag or not self.show_tools.get():return False
        try:
            selected=edit(self,action,self.obj(),self.place_base,point)
        except (ValueError,KeyError,OSError) as exc:self.selection_text.set(str(exc));self.transition_note=str(exc);self.schedule();return False
        # Other editors store list indices; do not leave one pointing at a different object after deletion.
        if action=='delete' and not self.is_original() and self.cell_slot is None and self.scene_world().world_slot==self.app.world.world_slot:self.app.selected=None
        self.reconcile_workspace();self.edit_revision=self.app.workspace_revision
        self.selected=next((o['slot'] for o in self.objects() if o.get('ref')==selected),None) if self.is_original() and selected is not None else selected
        self.refresh_editor();self.update_selection();self.focus_canvas();return True
    def schedule(self):
        if not self.closing:
            self.pending_retries=0
            if self.retry_wait and self.redraw_id is not None:
                self.after_cancel(self.redraw_id);self.redraw_id=None;self.retry_wait=False
            if self.redraw_id is None:self.redraw_id=self.after(25,self.draw)
    def terrain(self,r):
        if self.cell_slot is not None or self.is_original():self.ground=None;return []
        w=self.scene_world();token=(id(w),id(w.heights),id(w.paint))
        if token!=self.terrain_token:
            self.terrain_token=token;self.terrain_cache.clear();self.water_key=None
        lo,hi=self.app.view.elevation_bounds(w);cam=Camera(x=w.size*2048,y=w.height_cells*2048,extent=max(w.extent),width=512,height=512,pitch=90,yaw=0,exaggeration=1,zoom=.7)
        def color(v):
            t=max(0,min(1,(v*8-lo)/max(1,hi-lo)));return '#%02x%02x%02x'%(int(70+90*t),int(80+80*t),int(62+60*t))
        m=terrain_mesh(w,cam,color,(lo,hi),self.terrain_cache,getattr(self.app.view,'paint_colors',{}));self.ground=m
        base=w.texture or getattr(self.app.game_master,'terrain_texture',0) or 0
        if not hasattr(m,'material_ids'):m.material_ids={int(t) for x,y,z in m.vertices for t in w.paint.get(str(int(y/128)*w.n+int(x/128)),{})}
        materials={}
        if r.textured and self.app.land_textured.get():
            for tex in sorted((m.material_ids|{base})-{0}):
                path,raw,msg=self.app.land_for(tex)
                if raw and r.texture(path,raw,landscape=True):materials[tex]=(path,raw)
                if tex in self.app.land_pending:self.pending=True
        return material_meshes(m,w,base,materials,getattr(self.app.view,'paint_colors',{})) if materials else [m]
    @timed("Game Preview redraw")
    def draw(self):
        if self.redraw_id is not None:self.after_cancel(self.redraw_id)
        self.redraw_id=None;self.retry_wait=False
        if self.closing:return
        r=self.app.renderer;c=self.canvas;cam=self.camera;cam.width=min(CAP,max(1,c.winfo_width()));cam.height=min(CAP,max(1,c.winfo_height()));self.pending=False
        from graphics import Presentation
        if not hasattr(self,'presentation'):self.presentation=Presentation(c,self.schedule,'Game Preview')
        native=self.presentation.start(r if self.app.use_gl.get() else None)
        try:
            if not r or not self.app.use_gl.get():raise RuntimeError('OpenGL is required for Game Preview. Enable it in Graphics settings.')
            terrain=self.terrain(r);self.scene=[]
            # Load nearby meshes first, and avoid drawing objects completely outside the view.
            generated=[p.obj for p in self.portal_candidates() if p.generated];ordered=sorted(self.objects()+generated,key=lambda o:(o['x']-cam.x)**2+(o['y']-cam.y)**2)
            from lighting import sources,configure,lookup,marker
            items=[self.candidate if self.candidate and o['slot']==self.selected else o for o in ordered]
            lights=sources(self.app.game_master,items,self.z);self.light_markers=[]
            missing=0;models={}
            for original in ordered:
                o=self.candidate if self.candidate and original['slot']==self.selected else original;z=self.z(o)
                if math.hypot(o['x']-cam.x,o['y']-cam.y)>cam.far:continue
                if o['base'] not in models:models[o['base']]=self.app.mesh_for(o['base'],True) if self.is_original() else self.app.mesh_for(o['base'])
                mesh=models[o['base']]
                if not mesh:
                    if lookup(self.app.game_master,o['base']):continue
                    missing+=1
                    if o['base'] in self.app.mesh_pending:self.pending=True
                    continue
                p=cam.project(o['x'],o['y'],z);radius=max(abs(v) for pair in mesh.bounds for v in pair)*o['scale']*1.74
                if p[2]+radius<cam.near or p[2]-radius>cam.far:continue
                if p[2]>radius+cam.near:
                    rr=cam.focal*radius/max(cam.near,p[2]-radius)*2
                    if p[0]+rr<0 or p[0]-rr>cam.width or p[1]+rr<0 or p[1]-rr>cam.height:continue
                self.scene.append((mesh,(o['x'],o['y'],z,o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0)),o['slot']))
            r.begin(cam)
            light_status=configure(r,cam,lights,ambient=self.cell()['ambient']/255. if self.cell_slot is not None and self.cell() else (.15 if self.night_lighting.get() else 1.),enabled=self.light_preview.get())
            if self.original_terrain:
                mesh,o=self.original_terrain
                if self.app.land_textured.get():
                    for path,tex in getattr(mesh,'original_materials',{}).items():
                        _,raw,_=self.app.land_for(tex)
                        if raw:mesh.textures[path]=raw
                        else:self.pending|=tex in self.app.land_pending
                else:mesh.textures.clear()
                r.draw(mesh,(o['x'],o['y'],o['offset'],0,1),terrain=True)
            for m in terrain:
                if m.faces:r.draw(m,terrain=True)
            for mesh,t,slot in self.scene:r.draw(mesh,t,selected=self.show_tools.get() and slot==self.selected)
            if self.cell_slot is None and not self.is_original() and self.scene_world().water:
                from water import water_mesh
                key=tuple((k,v['height']) for k,v in sorted(self.scene_world().water.items()))
                if key!=self.water_key:self.water=water_mesh(self.scene_world());self.water_key=key
                if self.water and self.water.faces:r.draw(self.water,terrain=True)
            def readback():
                data=r.image(cam.width,cam.height)
                if self.photo is None:self.photo=tk.PhotoImage(master=c,data=data,format='PPM');self.image_id=c.create_image(0,0,anchor='nw',image=self.photo);c.tag_lower(self.image_id)
                else:self.photo.configure(data=data,format='PPM')
            if not native:readback()
            c.delete('guide');
            if self.show_tools.get() and not self.readonly_scene():
                for o,l,xyz in lights:
                    x,y,d=cam.project(*xyz)
                    if d>cam.near and 0<=x<cam.width and 0<=y<cam.height:
                        self.light_markers.append((o['slot'],x,y));marker(c,cam,o,l,xyz,tag='guide',selected=o['slot']==self.selected)
            self.draw_selection();self.draw_portal_prompt();self.status.set(self.location_label()+' · '+(f'{"Read-only" if self.readonly_scene() else "Editable"} original scene ({self.original_skipped} unsupported refs) · ' if self.is_original() else 'Read-only exterior preview · ' if self.readonly_scene() else '')+f'{"Fly" if self.fly.get() else "Collision walk" if self.physics_active() else "Terrain walk" if self.cell_slot is None and not self.is_original() else "Level walk"} · {cam.x:.0f}, {cam.y:.0f}, {cam.z:.0f} · {r.backend}'+(f' · {missing} models unavailable/loading' if missing else '')+(' · '+light_status if light_status else ''))
            if self.physics_active():
                self.status.set(self.status.get()+(' · Grounded' if self.walker.grounded else ' · Airborne' if not self.walker.suspended else ' · Physics paused')+(f' · {self.collision_cache.missing} nearby meshes missing' if self.collision_cache.missing else '')+(' · '+self.walker.note if self.walker.note else ''))
            self.clearance_text.set(self.clearance_note)
            self.presentation.finish(cam.width,cam.height,readback);self.status.set(self.status.get()+" · "+self.presentation.status)
        except Exception as exc:
            self.presentation.software()
            c.delete('guide');c.create_text(20,20,anchor='nw',text=str(exc),fill='#e3b5a2',tags='guide',width=max(200,cam.width-40));self.status.set('Preview rendering unavailable');return
        if self.pending and self.redraw_id is None and self.pending_retries<25:
            self.pending_retries+=1;self.retry_wait=True;self.redraw_id=self.after(200,self.draw)
    def draw_portal_prompt(self):
        c=self.canvas;cam=self.camera;p=self.nearby_portal()
        text=('F — Enter '+p.label if p else self.transition_note)
        if text:
            item=c.create_text(cam.width/2,cam.height*.76,text=text,fill='#d7f3e2',font=('Segoe UI',12,'bold'),tags='guide');b=c.bbox(item)
            if b:
                bg=c.create_rectangle(b[0]-12,b[1]-6,b[2]+12,b[3]+6,fill='#171c23',outline='#547567',tags='guide');c.tag_lower(bg,item)
    def draw_selection(self):
        o=self.candidate or self.obj()
        if not self.show_tools.get() or not o:return
        c=self.canvas;p=self.camera.project(o['x'],o['y'],self.z(o));x,y,d=p
        if d<=self.camera.near:return
        c.create_oval(x-6,y-6,x+6,y+6,outline='#ffcf80',width=2,tags='guide')
        if not self.editable_object(o):return
        if self.tool.get()=='Move':
            for axis,(a,b,_,color) in axis_handles(self.camera,o,self.z(o)).items():c.create_line(*a,*b,fill=color,width=3,arrow='last',tags='guide');c.create_text(b[0],b[1]-10,text=axis,fill=color,tags='guide')
        elif self.tool.get() in ('Rotate','Scale'):c.create_oval(x-30,y-30,x+30,y+30,outline='#ffcf80',width=2,tags='guide')
    def pick(self,x,y):
        r=self.app.renderer;cam=self.camera
        if not r or not 0<=x<cam.width or not 0<=y<cam.height:return None
        for slot,sx,sy in reversed(self.light_markers):
            if math.hypot(x-sx,y-sy)<12:return slot
        self.render_pick_scene()
        v=r.pixel(int(x),int(y),cam.height);return v-1 if v else None
    def render_pick_scene(self):
        r=self.app.renderer;cam=self.camera;r.begin(cam,pick=True)
        if self.ground:r.draw(self.ground,terrain=True,pick=0)
        if self.original_terrain:
            mesh,o=self.original_terrain;r.draw(mesh,(o['x'],o['y'],o['offset'],0,1),terrain=True,pick=0)
        for m,t,slot in self.scene:r.draw(m,t,pick=slot+1)
        if self.cell_slot is None and not self.is_original() and self.water and self.scene_world().water:r.draw(self.water,terrain=True,pick=0)
    def click(self,e):
        self.focus_canvas()
        if not self.show_tools.get() or self.readonly_scene():return 'break'
        try:
            if self.place_base is not None:
                self.edit_object('place',self.surface_at(e.x,e.y));return 'break'
            o=self.obj();mode=self.tool.get();axis=self.axis.get();handle=False
            if self.editable_object(o) and mode=='Move':
                from mesh_view import segment_distance
                matches=[(segment_distance(e.x,e.y,a,b),ax) for ax,(a,b,_,_) in axis_handles(self.camera,o,self.z(o)).items()]
                if matches and min(matches)[0]<9:axis=min(matches)[1];self.axis.set(axis);handle=True
            elif self.editable_object(o) and mode in ('Rotate','Scale'):
                x,y,d=self.camera.project(o['x'],o['y'],self.z(o));handle=d>self.camera.near and abs(math.hypot(e.x-x,e.y-y)-30)<10
            if not handle:
                self.selected=self.pick(e.x,e.y)
                if not self.obj():self.selected=None
            o=self.obj();self.update_selection()
            if self.editable_object(o) and mode!='Select':self.drag=(e.x,e.y,dict(o),mode,axis);self.candidate=dict(o)
        except Exception as exc:self.status.set(str(exc))
        self.schedule();return 'break'
    def update_selection(self):
        o=self.obj();entry=self.app.game_master.entries.get(o['base']) if o and self.app.game_master else None
        if hasattr(self,'delete_button'):
            from preview_edit import can_change
            state='normal' if can_change(self,o) else 'disabled';self.delete_button.configure(state=state);self.copy_button.configure(state=state);self.add_button.configure(state='disabled' if self.readonly_scene() or not self.app.game_master else 'normal')
        if self.place_base is not None:
            item=self.app.game_master.entries.get(self.place_base);self.selection_text.set('Click a surface to place '+((item.name or item.edid) if item else 'asset')+' · Esc cancels');return
        self.selection_text.set((entry.edid if entry else str(o['base']))+(f' · {self.tool.get()} {self.axis.get()}' if self.editable_object(o) else ' · Protected reference') if o else 'Click an object to select')
    def transform_drag(self,e):
        if not self.drag:return
        x,y,o,mode,axis=self.drag;dx=e.x-x;dy=e.y-y;out=dict(o);cam=self.camera
        if mode=='Move':
            key='offset' if axis=='Z' else axis.lower()
            h=axis_handles(cam,o,self.z(o)).get(axis);v=h[2] if h else None
            delta=axis_delta(v,dx,dy) if v and math.hypot(*v)>.001 else dx*max(1,cam.project(o['x'],o['y'],self.z(o))[2])/cam.focal
            if e.state&1:delta*=.1
            limit=location_extent(self.scene_world(),self.cell_slot) if self.cell_slot is not None else self.scene_world().size*4096
            if self.is_original():
                key='offset' if axis=='Z' else axis.lower();out[key]=o[key]+delta
            elif axis in 'XY':out[axis.lower()]=max(0,min((limit if axis=='X' or self.cell_slot is not None else self.scene_world().extent[1])-.01,o[axis.lower()]+delta));out['offset']=o['offset'] if self.cell_slot is not None else max(-100000,min(100000,self.z(o)-self.scene_world().height(out['x'],out['y'])))
            else:out['offset']=max(-100000,min(100000,o['offset']+delta))
        elif mode=='Rotate':
            key={'X':'angle_x','Y':'angle_y','Z':'angle'}[axis];out[key]=(o.get(key,0)+dx*(.05 if e.state&1 else .5))%360
        elif mode=='Scale':out['scale']=max(.01,min(100 if self.is_original() else 10,o['scale']*math.exp(max(-8,min(8,dx*(.001 if e.state&1 else .01))))))
        if mode in ('Move','Rotate'):
            from hotkeys import alt_pressed
            from ftt.construction.construction import snapped
            prefs=read_settings(self.app.preferences_path);inside=self.cell_slot is not None or (self.is_original() and self.original_terrain is None)
            def step(value):
                try:
                    n=float(value);return n if math.isfinite(n) and n>0 else 0
                except (ValueError,TypeError):return 0
            if not alt_pressed(e.state):
                grid=prefs.get('interior_grid_snap',self.app.grid_snap.get()) if inside else self.app.grid_snap.get()
                angle=prefs.get('interior_angle_snap',True) if inside else self.app.angle_snap.get()
                if mode=='Move' and grid:out[key]=snapped(out[key],step(prefs.get('interior_grid_step',self.app.grid_step.get()) if inside else self.app.grid_step.get()))
                if mode=='Rotate' and angle:out[key]=snapped(out[key],step(prefs.get('interior_angle_step',90) if inside else self.app.angle_step.get()))%360
            if not self.is_original() and mode=='Move' and axis in 'XY':
                out[key]=max(0,min(limit-.01,out[axis.lower()]))
                if self.cell_slot is None:out['offset']=max(-100000,min(100000,self.z(o)-self.scene_world().height(out['x'],out['y'])))
            if self.original_terrain:
                _,origin=self.original_terrain
                if not (origin['x']<=out['x']<origin['x']+4096 and origin['y']<=out['y']<origin['y']+4096):
                    self.candidate=None;self.selection_text.set('Keep scenery inside the selected exterior cell.');self.schedule();return
        self.candidate=out;self.selection_text.set(f'{mode} {axis} · X {out["x"]:.1f} Y {out["y"]:.1f} Z {self.z(out):.1f} · scale {out["scale"]:.2f}');self.schedule()
    def transform_end(self,e=None):
        o=self.obj();out=self.candidate;old=self.drag[2] if self.drag else None;self.drag=None;self.candidate=None
        if self.is_original():
            if self.editable_object(o) and old and out and old!=out:
                from original_scenery import preview_transform
                ref=old['ref']
                try:preview_transform(self.app,self.original_cell_id,old,out)
                except ValueError as exc:self.transition_note=str(exc)
                self.reconcile_workspace();self.selected=next((v['slot'] for v in self.objects() if v['ref']==ref),None);self.refresh_editor()
            self.update_selection();self.schedule();return
        if o and out and old and o!=out:
            slot=self.scene_world().world_slot
            from multiworld import worlds
            live=worlds(self.app.world).get(slot)
            rows=live.objects if live and self.cell_slot is None else next((c['objects'] for c in live.interiors if c['slot']==self.cell_slot),[]) if live else []
            o=next((v for v in rows if v['slot']==old['slot']),None)
            if o is None or o!=old:
                self.transition_note='Object changed in another editor; select it again.';self.reconcile_workspace();return
            old=dict(o);self.app.snapshot_scene('Game Preview transform',slot);o.update(out)
            try:
                from interiors import finite,validate as validate_interiors
                from ftt.travel.door_network import validate as validate_doors
                from multiworld import validate_cross
                limit=live.size*4096 if self.cell_slot is None else location_extent(live,self.cell_slot)
                if not all(finite(o.get(k,0)) for k in ('x','y','offset','angle','angle_x','angle_y','scale')) or not (0<=o['x']<limit and 0<=o['y']<(live.extent[1] if self.cell_slot is None else limit) and .01<=o['scale']<=10 and abs(o['offset'])<=100000):raise ValueError('Invalid object transform')
                validate_interiors(live);validate_doors(live)
                if self.app.world.cross_links:validate_cross(self.app.world)
            except Exception as exc:o.clear();o.update(old);self.app.history_pending=None;self.transition_note=str(exc)
            else:self.app.finish_edit();self.app.dirty=True;self.refresh_remote_world();self.refresh_editor();self.reset_physics()
        self.update_selection();self.schedule()
    def refresh_editor(self):
        self.app.refresh_objects();self.app.request_redraw()
        editor=getattr(self.app.locations,'original_editor',None)
        if editor and editor.winfo_exists() and self.app.locations.visible_original():editor.reconcile()
        win=self.app.interior_window
        if win and win.winfo_exists():win.refresh()
    def history(self,e,redo):
        if e and e.widget is self.speed_entry:return
        self.drag=None;self.candidate=None
        (self.app.redo_action if redo else self.app.undo_action)()
        self.refresh_remote_world()
        if self.cell_slot is not None and not self.cell():
            self.cell_slot=None;self.camera=start_camera(self.scene_world());self.night_button.state(['!disabled']);self.title('Game Preview — '+self.scene_world().name)
        self.refresh_editor()
        self.reconcile_workspace()
        self.terrain_cache.clear();self.terrain_token=None;self.reset_physics();self.selected=None;self.update_selection();self.focus_canvas();return 'break'
    def escape(self,e=None):
        if self.place_base is not None:self.place_base=None;self.update_selection();self.schedule()
        elif self.drag:self.drag=None;self.candidate=None;self.schedule()
        else:self.close()
        return 'break'
    def close(self):
        self.save_speed();self.destroy();self.refresh_editor()
        editor=getattr(self.app.locations,'original_editor',None)
        owner=editor.scene if self.app.locations.visible_original() and editor and editor.winfo_exists() else self.interior if self.interior and self.interior.winfo_exists() else self.app
        if owner.winfo_exists():owner.canvas.focus_set()
    def destroy(self):
        if self.closing:return
        self.closing=True
        if self.asset_chooser and self.asset_chooser.winfo_exists():self.asset_chooser.destroy()
        for name in ('timer','redraw_id'):
            i=getattr(self,name,None)
            if i is not None:self.after_cancel(i);setattr(self,name,None)
        super().destroy()


def open_game_preview(app,interior=None,original=None):
    if interior and not interior.cell():messagebox.showinfo('Game Preview','Create or select an interior first.',parent=interior);return None
    if not app.renderer or not app.use_gl.get():messagebox.showinfo('Game Preview','Enable OpenGL in Graphics settings to use the perspective preview.',parent=original or interior or app);return None
    win=getattr(app,'game_preview_window',None)
    if win and win.winfo_exists():
        desired=interior.cell_slot if interior else None
        if (original and win.original_cell_id==original.cid) or (not original and not win.is_original() and win.remote_world is None and win.cell_slot==desired):
            if original:win.reconcile_workspace()
            win.lift();win.focus_canvas();return win
        win.close()
        if win.winfo_exists():return win
    app.finish_edit();app.game_preview_window=GamePreview(app,interior,original);return app.game_preview_window
