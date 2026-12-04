"""Edit route-owned exterior references without duplicating exported doors."""
from world_capacity import GENERATED_DOOR_BASE, decode_generated_door
from window_policy import EditorWindow
import math
from world_gates import generated_exterior_objects, get, validate_extra
from ftt.travel.arrival import validate
from interiors import validate as validate_interiors
from ftt.construction.construction import snapped
from mesh_view import axis_delta, segment_distance, MOVE_HANDLE_HIT


def object_for(world, slot):
    return next((o for o in generated_exterior_objects(world) if o['slot']==slot),None)


def update_transform(world, slot, values):
    """Atomic update of the owning route, retaining its arrival settings and IDs."""
    if slot>=1000000:
        route, fields=get(world,slot-1000000)
        if not route:raise ValueError('Entrance no longer exists')
    else:
        from ftt.travel.travel import lookup
        cell,obj=lookup(world,*decode_generated_door(slot))
        if not obj or not obj.get('link'):raise ValueError('Entrance no longer exists')
        fields=obj['link']
    old=dict(fields)
    try:
        v={k:float(values[k]) for k in ('x','y','offset','angle')}
        if not all(map(math.isfinite,v.values())):raise ValueError('Invalid entrance transform')
        fields.update(v)
        validate(world);validate_extra(world);validate_interiors(world)
    except Exception:
        fields.clear();fields.update(old);raise


class GeneratedDoorEdit:
    generated_selection=None
    generated_drag=None

    def generated_object(self):
        return object_for(self.world,self.generated_selection) if self.generated_selection is not None else None

    def generated_hit(self,e):
        # Prefer the explicit door anchor over enclosing architecture. Do not pick arrival lines.
        objects=list(generated_exterior_objects(self.world))
        if not objects:return None
        for o in objects:
            if self.mode.get()=='3D terrain':
                x,y,_=self.view.camera.project(o['x'],o['y'],self.world.height(o['x'],o['y'])+o['offset'])
            elif self.mapbox:
                a,b,s=self.mapbox;lim=self.world.size*4096;x=a+o['x']/lim*s;y=b+s-o['y']/self.world.extent[1]*s
            else:continue
            if math.hypot(x-e.x,y-e.y)<=10:return o['slot']
        if self.mode.get()=='3D terrain':
            hit=self.view.object_at(e.x,e.y)
            if hit is not None and hit>=GENERATED_DOOR_BASE and object_for(self.world,hit):return hit
        return None

    def select_generated(self,slot):
        self.selected=None;self.generated_selection=slot;self.rotate_axis.set('Z');self.refresh_objects();self.redraw();self.right_tabs.select(self.placed_panel)

    def generated_click(self,e,p,tool):
        if tool not in ('Select','Move','Rotate','Scale'):return False
        o=self.generated_object();cam=self.view.camera
        if o and tool in ('Move','Rotate') and self.mode.get()=='3D terrain':
            z=self.world.height(o['x'],o['y'])+o['offset'];x,y,_=cam.project(o['x'],o['y'],z)
            if tool=='Move':
                options=[(segment_distance(e.x,e.y,a,b),k,v) for k,(a,b,v,c) in self.view.handles.items() if math.hypot(e.x-a[0],e.y-a[1])>10]
                if options:
                    dist,key,vec=min(options)
                    if dist<MOVE_HANDLE_HIT:self.start_generated_drag(e,o,key,vec,z);return True
            elif abs(math.hypot(e.x-x,e.y-y)-30)<12:
                self.start_generated_drag(e,o,'Rotate',None,z);return True
        hit=self.generated_hit(e)
        if hit is not None:
            if hit!=self.generated_selection:self.select_generated(hit)
            if tool=='Scale':self.status.set('Generated doors have fixed scale. Use Move or Rotate.');return True
            if tool=='Rotate':
                self.rotate_axis.set('Z');o=self.generated_object();self.start_generated_drag(e,o,'Rotate',None,0)
            elif tool=='Move' and p:
                o=self.generated_object();self.start_generated_drag(e,o,'Ground',(o['x']-p[0],o['y']-p[1]),0)
            return True
        # A click elsewhere selects ordinary objects or clears selection, not the gate.
        if self.generated_selection is not None:self.generated_selection=None;self.refresh_objects();self.redraw()
        return False

    def start_generated_drag(self,e,o,kind,vec,z):
        self.snapshot_scene('Rotate entrance' if kind=='Rotate' else 'Move entrance');self.generated_drag=(o['slot'],kind,e.x,e.y,dict(o),vec,z);self.stroke=True

    def apply_generated(self,slot,values):
        try:update_transform(self.world,slot,values)
        except ValueError as exc:self.status.set(str(exc));return False
        self.show_object();self.redraw();return True

    def drag_generated(self,e):
        slot,kind,x,y,old,vec,z=self.generated_drag;v=dict(old);dx=e.x-x;dy=e.y-y;lim=self.world.size*4096-1e-4
        if kind=='Rotate':v['angle']=snapped(old['angle']+dx*.7,self.snap_step(self.angle_step) if self.angle_snap.get() else 0)%360
        elif kind=='Ground':
            p=self.coords(e)
            if not p:return
            v['x'],v['y']=self.snap_xy((p[0]+vec[0],p[1]+vec[1]));v['offset']=0 if self.surface_snap.get() else old['offset']
        else:
            delta=axis_delta(vec,dx,dy)
            if kind in ('X','Y'):
                k=kind.lower();v[k]=max(0,min(self.world.extent[0 if k=='x' else 1]-1e-4,self.snap_value(old[k]+delta)))
            else:z=self.snap_value(z+delta)
            v['offset']=0 if kind!='Z' and self.surface_snap.get() else z-self.world.height(v['x'],v['y'])
        self.apply_generated(slot,v)

    def generated_transform_dialog(self):
        import tkinter as tk
        from tkinter import ttk
        o=self.generated_object();d=EditorWindow(self);d.title('Entrance door transform');d.grab_set();vs={}
        for i,(k,label) in enumerate((('x','X'),('y','Y'),('offset','Ground offset'),('angle','Rotation Z (°)'))):
            ttk.Label(d,text=label).grid(row=i,column=0,padx=10,pady=6);vs[k]=tk.StringVar(d,value=str(o[k]));ttk.Entry(d,textvariable=vs[k]).grid(row=i,column=1,padx=10,pady=6)
        ttk.Label(d,text='The connected door and automatic arrival are updated together.',wraplength=320).grid(row=4,columnspan=2,padx=10,pady=5)
        def apply():
            self.snapshot_scene('Entrance transform')
            if self.apply_generated(o['slot'],{k:v.get() for k,v in vs.items()}):d.destroy()
            else:self.history_pending=None
        self.button(d,'Apply',apply).grid(row=5,columnspan=2,pady=8)
        return d
