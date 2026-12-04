"""Shared assembly controls and atomic arrays for indoor/original locations."""
from interiors import extent
import math
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from ftt.construction.construction import rotate_vertex, snapped
from original_scenery import KEYS, allowed_base, position, allocate, LIMIT
from interiors import EXTENT, MAX_OBJECTS
from copy import deepcopy


def array_shapes(items,count,dx,dy,dz,turn,check,capacity):
    """Build geometry-only copies around the selection centroid before committing."""
    if not items:raise ValueError('Select at least one placed object.')
    if type(count) is not int or not 1<=count<=4095:raise ValueError('Copies must be 1–4095.')
    if count*len(items)>capacity:raise ValueError('Not enough free object slots.')
    if not all(map(math.isfinite,(dx,dy,dz,turn))):raise ValueError('Array values must be finite.')
    cx=sum(o['x'] for o in items)/len(items);cy=sum(o['y'] for o in items)/len(items)
    result=[]
    for i in range(1,count+1):
        for o in items:
            x,y,_=rotate_vertex((o['x']-cx,o['y']-cy,0),z=i*turn)
            n=dict(base=o['base'],x=cx+x+i*dx,y=cy+y+i*dy,offset=o['offset']+i*dz,
                   angle=(o['angle']+i*turn)%360,angle_x=o.get('angle_x',0),angle_y=o.get('angle_y',0),scale=o['scale'])
            check(n);result.append(n)
    return result


def array_dialog(editor,app,ground=False):
    if not editor.selected_items():return
    d=EditorWindow(editor);d.title('Linear array of selection');d.grab_set();vs=[]
    for i,(label,value) in enumerate([('Additional copies','5'),('X spacing','128'),('Y spacing','0'),('Z spacing','0'),('Z rotation per copy (°)','0')]):
        ttk.Label(d,text=label).grid(row=i,column=0,padx=10,pady=5,sticky='w');v=tk.StringVar(d,value=value);vs.append(v);ttk.Entry(d,textvariable=v).grid(row=i,column=1,padx=10)
    follow=tk.BooleanVar(d,value=ground and len(editor.selected_items())==1)
    if ground:ttk.Checkbutton(d,text='Follow terrain (preserve ground offset)',variable=follow).grid(row=5,columnspan=2,padx=10,pady=5)
    ttk.Label(d,text='Original stays in place. One Undo removes the entire array. Door links are not copied.',wraplength=320).grid(row=6,columnspan=2,padx=10,pady=5)
    def apply():
        try:
            if editor.add_copies(int(vs[0].get()),*(float(v.get()) for v in vs[1:]),follow_ground=follow.get()):d.destroy()
        except (ValueError,OverflowError) as e:app.error(e)
    app.button(d,'Create array',apply).grid(row=7,columnspan=2,pady=8)


class LocationAssemblyUI:
    def build_assembly_controls(self,sidebar):
        self.array_button=self.app.button(sidebar,'Linear array…',self.array_dialog);self.array_button.pack(fill='x',pady=2)
        self.capture_button=self.app.button(sidebar,'Save selection as prefab',self.prefab_capture);self.capture_button.pack(fill='x',pady=2)
        from ftt.construction.construction_tools_ui import build as build_precision
        build_precision(self,sidebar,self.app)
        self.build_prefabs(self.app)

    def array_dialog(self):
        if self.assembly_original and (self.busy() or not self.editable_selection()):return
        if not self.assembly_original and self.drag:return
        return array_dialog(self,self.app)

    def add_copies(self,count,dx,dy,dz,turn=0,follow_ground=False):
        items=self.selected_items();app=self.app
        if not items:return False
        if self.assembly_original:
            if self.busy() or not self.editable_selection():raise ValueError('Select editable scenery and finish the active edit first.')
            start=int(allocate(app.world));table=deepcopy(self.area().get('objects',{}))
            def check(o):
                if not allowed_base(app.game_master,o['base']):raise ValueError('An asset cannot be duplicated safely.')
                if not all(math.isfinite(o[k]) and abs(o[k])<1e8 for k in KEYS) or not .01<=o['scale']<=100:raise ValueError('Invalid original scenery transform.')
                position(app.game_master,self.cell_id,o);o['disabled']=False
            new=array_shapes(items,count,dx,dy,dz,turn,check,min(4096,LIMIT-start))
            table.update({str(start+i):o for i,o in enumerate(new)})
            self.commit('Duplicate objects' if count==1 else 'Linear array',objects=table,next_object=start+len(new));self.sync_from_project();self.select_many(-start-i for i in range(len(new)))
            self.note.set(f'Created {len(new)} object copies');return True
        if self.drag:raise ValueError('Finish the active edit first.')
        c=self.cell();used={o['slot'] for o in c['objects']};free=[i for i in range(MAX_OBJECTS) if i not in used]
        def check(o):
            if not all(math.isfinite(o[k]) for k in KEYS) or not (0<=o['x']<extent(c) and 0<=o['y']<extent(c) and abs(o['offset'])<=100000 and .01<=o['scale']<=10):raise ValueError('Array would exceed interior bounds, elevation or scale.')
        new=array_shapes(items,count,dx,dy,dz,turn,check,len(free))
        new=[dict(o,slot=s) for o,s in zip(new,free)]
        def apply():c['objects'].extend(new);self.select_many(o['slot'] for o in new)
        if not self.commit('Duplicate objects' if count==1 else 'Linear array',apply):return False
        self.info.set(f'Created {len(new)} object copies');return True
