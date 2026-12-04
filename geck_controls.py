"""GECK-style viewport gestures, layered over the existing editor tools."""
from window_policy import EditorWindow
import math
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from ftt.construction.construction import transform_group, snapped
from mesh_view import axis_delta
from preferences import update_settings
from hotkeys import dispatch_tool, show_reference, shortcut_modified, install_viewport_focus, alt_pressed
from camera_movement import CameraMovement, speed_percent, SPEED_STEP, MAX_SPEED_PERCENT, DEFAULT_SPEED_PERCENT, boost_value, smoothing_value, SMOOTHING, DEFAULT_BOOST
from brush_slider import BrushSlider
from types import SimpleNamespace

OBJECT_TOOLS={'Select','Move','Rotate','Scale'}
from terrain_sculpt import BRUSH_TOOLS
TERRAIN_TOOLS=set(BRUSH_TOOLS)
HELP='''GECK controls (focus the world viewport)\nShift + mouse: orbit camera\nSpace + mouse / middle drag: pan\nWheel / hold V + mouse: zoom\nLeft drag object in Select: move\nHold X/Y/Z while dragging: constrain movement or rotation\nRight drag with selection: rotate; without selection: orbit\nHold S + left drag: scale\nCtrl+click: multi-select\nC: focus selection    T: toggle top view\nEsc: deselect    F: snap origins to terrain    G: raise 1 unit\nQ: grid snap    Ctrl+Q: angle snap    Wireframe: use Scene toolbar\nH: switch landscape tools / Select\nWASD / arrows: move; Shift: faster; Page Up/Down: raise/lower camera\nCtrl+S: save    Ctrl+D: duplicate (offset)\nDelete: delete    Ctrl+Z: undo    Ctrl+Y: redo\nNumber keys 1–5: Select, Move, Rotate, Scale, Place. F1: all shared shortcuts.
Existing toolbar tools and gizmos remain available.\nSwitch to Classic controls to retain right-drag camera orbit.'''

CLASSIC_HELP = """Classic controls (3D viewport)
Right drag: orbit camera
Middle drag: pan camera
WASD / arrows: move; Shift: faster; Page Up/Down: raise/lower camera
Wheel: zoom toward cursor
T: toggle top-down view
Left click / drag: use selected tool or transform gizmo
Ctrl / Shift + click: multi-select
Ctrl+D: duplicate    Delete: delete
Ctrl+A: select all    Esc: clear selection / cancel tool
Ctrl+S: save    Ctrl+Z: undo    Ctrl+Y / Ctrl+Shift+Z: redo
1–5: Select, Move, Rotate, Scale, Place. F1: all shared shortcuts.
C: focus selection    F: snap to ground    Q: grid snap    Ctrl+Q: angle snap
Choose GECK controls in Settings for keyboard-driven camera and object movement."""

class GeckControls:
    def setup_geck(self,prefs):
        self.geck_enabled=tk.BooleanVar(value=prefs.get('geck_controls',False) is True);self.controls_label=tk.StringVar(value='GECK' if self.geck_enabled.get() else 'Classic');self.geck_keys=set();self.geck_motion_pos=None;self.geck_gesture=None;self.geck_camera_button=None;self.geck_land_tool='Raise'
        self.camera_speed_settings={kind:speed_percent(prefs.get(kind+'_camera_speed_percent',DEFAULT_SPEED_PERCENT)) for kind in ('interior','exterior')}
        self.camera_boost=boost_value(prefs.get('world_camera_boost',DEFAULT_BOOST));self.camera_smoothing=smoothing_value(prefs.get('world_camera_smoothing','Normal'))
    def camera_speed(self,kind):
        return self.camera_speed_settings[kind]
    def install_geck(self):
        c=self.canvas
        self.camera_keys=CameraMovement(c,lambda:self.view.camera,lambda:self.mode.get()=='3D terrain',self.camera_keyboard_busy,self.camera_keyboard_changed,lambda:self.camera_speed('exterior'),lambda:self.camera_boost,lambda:self.camera_smoothing)
        install_viewport_focus(c);c.bind('<KeyPress>',self.geck_press);c.bind('<KeyRelease>',self.geck_release)
        c.bind('<FocusOut>',self.geck_blur,add='+');c.bind('<Leave>',lambda e:setattr(self,'geck_motion_pos',None),add='+')
        for seq,fn in (('<Button-1>',self.geck_left),('<B1-Motion>',self.geck_left_drag),('<ButtonRelease-1>',self.geck_left_up),('<Motion>',self.geck_motion),('<Button-3>',self.geck_right),('<B3-Motion>',self.geck_right_drag),('<ButtonRelease-3>',self.geck_right_up),('<Button-2>',self.geck_middle)):
            c.bind(seq,fn)
        c.bind('<Control-q>',self.geck_angle);c.bind('<Control-s>',lambda e:(self.end_stroke(),self.save(),'break')[-1])
    def camera_keyboard_busy(self):
        return bool(self.stroke or self.geck_gesture or self.transform_drag or self.road_drag_index is not None or getattr(self,'generated_drag',None))
    def camera_keyboard_changed(self):
        tool=self.tool.get()
        if tool in ('Place','Prefab'):
            x,y=self.canvas.winfo_pointerxy();x-=self.canvas.winfo_rootx();y-=self.canvas.winfo_rooty()
            p=self.coords(SimpleNamespace(x=x,y=y)) if 0<=x<self.canvas.winfo_width() and 0<=y<self.canvas.winfo_height() else None
            if tool=='Place':self.placement_point=p
            else:self.prefab_preview(p)
        self.brush_p=None;self.canvas.delete('brush');self.canvas.delete('water_hover')
        self.request_redraw()
    def geck_toggle(self):
        self.geck_blur();update_settings(self.preferences_path,geck_controls=self.geck_enabled.get());self.controls_label.set('GECK' if self.geck_enabled.get() else 'Classic')
    def controls_settings(self):
        self.geck_blur()
        d=EditorWindow(self);d.title('Settings — Movement controls');d.configure(bg='#171b22')
        f=ttk.Frame(d,padding=18);f.pack(fill='both',expand=True)
        ttk.Label(f,text='MOVEMENT CONTROLS',font=('Segoe UI',12,'bold'),foreground='#79b7d6').pack(anchor='w',pady=(0,10))
        scheme=tk.StringVar(value=self.controls_label.get());description=tk.StringVar()
        for name in ('Classic','GECK'):
            ttk.Radiobutton(f,text=name+' controls',value=name,variable=scheme).pack(anchor='w',pady=4)
        def describe(*_):description.set(HELP if scheme.get()=='GECK' else CLASSIC_HELP)
        scheme.trace_add('write',describe);describe()
        ttk.Label(f,textvariable=description,wraplength=480,width=62,justify='left').pack(anchor='w',fill='x',pady=10)
        speeds=ttk.LabelFrame(f,text='WASD / arrow key camera speed',padding=8);speeds.pack(fill='x',pady=(0,10))
        ttk.Label(speeds,text='100% = original speed. Applies to editor cameras; Game Preview has its own speed.',style='Hint.TLabel',wraplength=480).pack(anchor='w')
        sliders={}
        for kind in ('interior','exterior'):
            row=ttk.Frame(speeds);row.pack(fill='x',pady=3)
            ticks=tk.StringVar(d,value=str(self.camera_speed(kind)//SPEED_STEP));sliders[kind]=ticks
            ttk.Label(row,text=kind.title(),width=10).pack(side='left')
            slider=BrushSlider(row,ticks,MAX_SPEED_PERCENT//SPEED_STEP);slider.pack(side='left',fill='x',expand=True)
            value=tk.StringVar(d)
            def refresh(*_, ticks=ticks, value=value):value.set(f'{int(ticks.get())*SPEED_STEP}%')
            ticks.trace_add('write',refresh);refresh()
            ttk.Label(row,textvariable=value,width=6,anchor='e').pack(side='left',padx=5)
            ttk.Button(row,text='Reset',command=lambda ticks=ticks:ticks.set(str(DEFAULT_SPEED_PERCENT//SPEED_STEP))).pack(side='right')
            self.tooltips.attach(slider,f'Drag or use arrow keys (5% steps). 100% is the original speed.',title=f'{kind.title()} camera speed')
        d.speed_sliders=sliders
        feel=ttk.LabelFrame(f,text='Camera response',padding=8);feel.pack(fill='x',pady=(0,10))
        boost=tk.StringVar(d,value=f'{self.camera_boost:g}');smooth=tk.StringVar(d,value=self.camera_smoothing)
        row=ttk.Frame(feel);row.pack(fill='x',pady=3)
        ttk.Label(row,text='Shift speed multiplier').pack(side='left');ttk.Spinbox(row,from_=1,to=8,increment=.5,textvariable=boost,width=7).pack(side='right')
        row=ttk.Frame(feel);row.pack(fill='x',pady=3)
        ttk.Label(row,text='Movement smoothing').pack(side='left');ttk.Combobox(row,textvariable=smooth,values=tuple(SMOOTHING),state='readonly',width=12).pack(side='right')
        ttk.Label(feel,text='Shift boosts travel in every direction. Page Up / Down changes camera height. Mouse orbit can continue while moving.',style='Hint.TLabel',wraplength=480).pack(anchor='w',pady=(4,0))
        d.boost_setting=boost;d.smoothing_setting=smooth
        buttons=ttk.Frame(f);buttons.pack(fill='x')
        def apply():
            new_speeds={kind:speed_percent(int(ticks.get())*SPEED_STEP) for kind,ticks in sliders.items()}
            new_boost=boost_value(boost.get());new_smoothing=smoothing_value(smooth.get())
            try:update_settings(self.preferences_path,geck_controls=scheme.get()=='GECK',world_camera_boost=new_boost,world_camera_smoothing=new_smoothing,**{kind+'_camera_speed_percent':value for kind,value in new_speeds.items()})
            except OSError as exc:
                messagebox.showerror('Movement settings',f'Could not save preferences: {exc}',parent=d);return
            self.camera_speed_settings.update(new_speeds);self.camera_boost=new_boost;self.camera_smoothing=new_smoothing
            self.geck_enabled.set(scheme.get()=='GECK');self.geck_blur();self.controls_label.set(scheme.get());d.destroy()
            if self.canvas.winfo_ismapped():self.canvas.focus_set()
        self.button(buttons,'Apply',apply).pack(side='right',padx=(6,0));self.button(buttons,'Cancel',d.destroy).pack(side='right')
        d.bind('<Escape>',lambda e:d.destroy());d.focus_set()
        return d
    def geck_help(self):messagebox.showinfo('Viewport controls',HELP if self.geck_enabled.get() else CLASSIC_HELP,parent=self)
    def geck_active(self):return self.geck_enabled.get() and self.mode.get()=='3D terrain'
    def geck_angle(self,e=None):
        if self.stroke or self.geck_gesture or self.camera_drag:return 'break'
        self.angle_snap.set(not self.angle_snap.get());self.save_construction_prefs();return 'break'
    def geck_press(self,e):
        busy=bool(self.stroke or self.geck_gesture or self.camera_drag or self.road_drag_index is not None)
        if dispatch_tool(e,'exterior',self.activate_tool_hotkey,busy):return 'break'
        if e.keysym.lower()=='f1':self.camera_keys.stop();show_reference(self);return 'break'
        if self.placement_key(e):return 'break'
        if not shortcut_modified(e.state) and e.keysym.lower() in ('c','f','q'):
            if not busy:
                key=e.keysym.lower()
                if key=='c':self.focus_object()
                elif key=='f':self.snap_ground()
                else:self.grid_snap.set(not self.grid_snap.get());self.save_construction_prefs()
            return 'break' 
        if e.keysym.lower()=='t' and not shortcut_modified(e.state,allow_shift=True) and self.mode.get()=='3D terrain':
            if not self.stroke and not self.geck_gesture and not self.camera_drag and 't' not in self.geck_keys:
                self.geck_keys.add('t');self.view.camera.toggle_top();self.redraw()
            return 'break'
        key=e.keysym.lower()
        if key=='s' and self.geck_active() and not shortcut_modified(e.state,allow_shift=True):self.geck_keys.add('s')
        if self.camera_keys.press(e):return 'break'
        if not self.geck_active():return
        key=e.keysym.lower();key='shift' if key in ('shift_l','shift_r') else key
        if shortcut_modified(e.state,allow_shift=True):return
        if key in ('shift','space','v','x','y','z','s'):
            if key not in self.geck_keys:self.geck_motion_pos=None
            self.geck_keys.add(key);return 'break'
        if self.stroke or self.geck_gesture or self.camera_drag:return
        if key=='g':
            if self.selected is not None:
                self.snapshot_scene('Raise objects')
                for o in self.selected_items():o['offset']=min(1000000,o['offset']+1)
                self.show_object();self.redraw()
        elif key=='h':
            if self.tool.get() in TERRAIN_TOOLS:self.geck_land_tool=self.tool.get();self.tool.set('Select')
            else:self.tool.set(self.geck_land_tool)
        else:return
        return 'break'
    def geck_release(self,e):
        moving=self.camera_keys.release(e)
        self.placement_release_key(e)
        key=e.keysym.lower();key='shift' if key in ('shift_l','shift_r') else key
        if key in self.geck_keys:self.geck_keys.discard(key);self.geck_motion_pos=None;return 'break'
        if moving:return 'break'
    def geck_blur(self,e=None):
        if hasattr(self,'camera_keys'):self.camera_keys.stop()
        if self.geck_gesture:self.geck_finish()
        self.placement_alt=False;self.clear_brush();self.geck_keys.clear();self.geck_motion_pos=None;self.geck_camera_button=None;self.camera_end()
        if self.stroke:self.end_stroke()
    def geck_camera_kind(self):
        if 'space' in self.geck_keys:return 'pan'
        if 'shift' in self.geck_keys:return 'orbit'
        if 'v' in self.geck_keys:return 'zoom'
    def geck_camera_step(self,e):
        kind=self.geck_camera_kind()
        if not kind:return False
        old=self.geck_motion_pos;self.geck_motion_pos=(e.x,e.y)
        if old is None:self.clear_brush();return True
        dx=e.x-old[0];dy=e.y-old[1];cam=self.view.camera
        if kind=='orbit':cam.orbit(dx,dy)
        elif kind=='pan':cam.pan(dx,dy)
        else:cam.zoom=max(.45,min(2048,cam.zoom*math.exp(max(-2,min(2,-dy*.012)))))
        if dx or dy:self.request_redraw()
        return True
    def geck_motion(self,e):
        if self.geck_active() and not self.stroke and not self.geck_gesture and not self.camera_drag and self.geck_camera_step(e):return
        self.geck_motion_pos=(e.x,e.y);self.hover(e)
    def geck_begin(self,e,kind):
        self.end_stroke();self.geck_gesture={'kind':kind,'x':e.x,'y':e.y,'ids':self.selected_indices(),'old':[dict(o) for o in self.selected_items()],'pivot':self.selection_pivot(),'started':False};self.clear_brush()
    def geck_left(self,e):
        self.camera_keys.cancel_coast()
        if not self.geck_active():return self.click(e)
        self.canvas.focus_set()
        if self.geck_camera_kind() in ('pan','orbit') and not (e.state&4):
            # Shift+click retains multi-select in object modes unless movement follows.
            if 'space' in self.geck_keys or self.tool.get() not in OBJECT_TOOLS:
                self.geck_camera_button=1;self.geck_motion_pos=(e.x,e.y);return 'break'
        if hasattr(self,"locations") and self.locations.npcs.active():return self.click(e)
        if self.tool.get()=='Select' and not (e.state&5):
            if self.redraw_timer is not None:self.redraw()
            if self.generated_hit(e) is not None:return self.click(e)
            hit=self.hit_object(e,None)
            if hit is not None:
                if hit not in self.selection:self.selected=hit;self.refresh_objects();self.redraw();self.right_tabs.select(self.placed_panel)
                self.geck_begin(e,'move');return 'break'
        return self.click(e)
    def geck_left_drag(self,e):
        if self.geck_camera_button==1:self.geck_camera_step(e);return 'break'
        if self.geck_gesture:self.geck_transform(e);return 'break'
        return self.drag(e)
    def geck_left_up(self,e):
        if self.geck_camera_button==1:self.geck_camera_button=None;return 'break'
        if self.geck_gesture:self.geck_finish();return 'break'
        return self.end_stroke(e)
    def geck_middle(self,e):self.canvas.focus_set();self.camera_start(e,'pan')
    def geck_right(self,e):
        self.camera_keys.cancel_coast()
        from world_asset_edit import start_right
        start_right(self,e)
        if self.geck_camera_kind() or self.geck_keys.intersection({"x","y","z"}):self._asset_right=None
        self.canvas.focus_set()
        if self.geck_active() and self.tool.get() in OBJECT_TOOLS and self.generated_object() and not self.geck_camera_kind():
            self.end_stroke();self.start_generated_drag(e,self.generated_object(),'Rotate',None,0);return 'break'
        if self.geck_active() and self.tool.get() in OBJECT_TOOLS and self.selected is not None and not self.geck_camera_kind():
            self.geck_begin(e,'rotate');return 'break'
        self.camera_start(e,'orbit')
    def geck_right_drag(self,e):
        from world_asset_edit import move_right
        if move_right(self,e):return "break"
        if self.generated_drag:self.drag_generated(e);return 'break'
        if self.geck_gesture:self.geck_transform(e);return 'break'
        self.camera_motion(e)
    def geck_right_up(self,e):
        from world_asset_edit import end_right,exterior_menu
        click=end_right(self,e)
        if self.generated_drag:self.end_stroke()
        elif self.geck_gesture:self.geck_finish()
        else:self.camera_end(e)
        if click:exterior_menu(self,e)
        return "break"
    def geck_transform(self,e):
        g=self.geck_gesture;dx=e.x-g['x'];dy=e.y-g['y'];cam=self.view.camera
        if not g['started'] and math.hypot(dx,dy)<3:return
        axis=next((a for a in 'xyz' if a in self.geck_keys),None);kind=g['kind'];alt=alt_pressed(getattr(e,'state',0));mode=(axis,'s' in self.geck_keys and kind=='move',alt)
        if g['started'] and mode!=g.get('mode'):
            g.update(x=e.x,y=e.y,old=[dict(self.world.objects[i]) for i in g['ids']],pivot=self.selection_pivot(),mode=mode);return
        g['mode']=mode;center=g['pivot'];t=[0.,0.,0.];r=[0.,0.,0.];factor=1.;follow=False
        if kind=='rotate':
            i='xyz'.index(axis or 'z');r[i]=snapped(dx*.7,self.snap_step(self.angle_step) if self.angle_snap.get() and not alt else 0)
        elif 's' in self.geck_keys:
            factor=math.exp(max(-8,min(8,(dx-dy)/100)));factor=max(max(.01/o['scale'] for o in g['old']),min(min(10/o['scale'] for o in g['old']),factor))
        elif axis:
            i='xyz'.index(axis);p=list(center);p[i]+=128;a=cam.project(*center);b=cam.project(*p);vec=((b[0]-a[0])/128,(b[1]-a[1])/128)
            if math.hypot(*vec)<1e-8:return
            t[i]=self.snap_value(center[i]+axis_delta(vec,dx,dy),alt or (i!=2 and len(g['old'])==1 and self.edge_snap.get()))-center[i];follow=i!=2 and self.surface_snap.get() and not alt
        else:
            c,s,sp,_=cam.axes();u=dx/cam.scale;v=-dy/cam.scale/math.copysign(max(.2,abs(sp)),sp);t[0]=self.snap_value(center[0]+u*c-v*s,alt or (len(g['old'])==1 and self.edge_snap.get()))-center[0];t[1]=self.snap_value(center[1]+u*s+v*c,alt or (len(g['old'])==1 and self.edge_snap.get()))-center[1];follow=self.surface_snap.get() and not alt
        if kind=='move' and not mode[1] and axis!='z' and len(g['old'])==1 and self.edge_snap.get() and not alt:
            # Snap the proposed position; rigid group movement remains grid-only.
            px,py,_=self.resolve_object_snap(g['old'][0],center[0]+t[0],center[1]+t[1], 'xy'.index(axis) if axis else None,absolute_z=None if follow else center[2])
            t[0],t[1]=px-center[0],py-center[1]
        try:new=transform_group(self.world,g['old'],center,tuple(t),tuple(r),factor,follow)
        except ValueError as exc:self.status.set(str(exc));return
        if not g['started']:self.snapshot_scene('GECK object transform');self.stroke=True;g['started']=True
        for i,o in zip(g['ids'],new):self.world.objects[i].clear();self.world.objects[i].update(o)
        self.show_object();self.request_redraw()
    def geck_finish(self):
        self.geck_gesture=None;self.end_stroke()
