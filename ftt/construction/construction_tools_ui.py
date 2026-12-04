"""Shared precision dialog and selection-origin ruler overlay."""
import math
from itertools import product
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from ftt.construction.construction_tools import apply, editable, kind, points, dimensions, mesh_bounds, primary_index
from ftt.construction.advanced_construction import PIVOTS, world_boxes, envelope, closest_boxes, create_array, pivot_point


def build(editor,parent,app):
    editor.precision_button=app.button(parent,'Precision construction…',lambda:dialog(editor,app))
    editor.precision_button.pack(fill='x',pady=2)
    editor.measure_origins=tk.BooleanVar(editor,value=False)
    editor.measure_check=ttk.Checkbutton(parent,text='Measure selected origins',variable=editor.measure_origins,command=lambda:measurement_changed(editor,'origins'))
    editor.measure_check.pack(anchor='w',pady=2)
    editor.measure_bounds=tk.BooleanVar(editor,value=False)
    ttk.Checkbutton(parent,text='Measure mesh bounds',variable=editor.measure_bounds,command=lambda:measurement_changed(editor,'bounds')).pack(anchor='w',pady=2)


def measurement_changed(editor,mode):
    if mode=='origins' and editor.measure_origins.get():editor.measure_bounds.set(False)
    if mode=='bounds' and editor.measure_bounds.get():editor.measure_origins.set(False)
    redraw(editor)

def refresh(editor):
    if hasattr(editor,'precision_button'):
        # Keep available for any eligible selection; active gestures are checked at commit.
        k=kind(editor);enabled=bool(editor.selected_items()) and (k!='original' or editor.editable_selection())
        editor.precision_button.state(['!disabled'] if enabled else ['disabled'])


def redraw(editor):
    (editor.request_redraw if kind(editor)=='exterior' else editor.schedule)()


def dialog(editor,app):
    if not editable(editor):return
    d=EditorWindow(editor);d.title('Precision construction');d.resizable(False,False);d.grab_set()
    body=ttk.Frame(d,padding=12);body.pack(fill='both',expand=True)
    n=len(editor.selected_items());ttk.Label(body,text=f'{n} selected object(s) · game units · world axes').pack(anchor='w',pady=(0,8))
    result=tk.StringVar(d,value='Each successful operation is one Undo step.')
    def run(op,**kw):
        try:
            changed=apply(editor,op,**kw);result.set('Applied. Undo is available.' if changed else 'No change needed.')
        except (ValueError,OverflowError,TypeError) as e:result.set(str(e))
    a=ttk.LabelFrame(body,text='Align / distribute',padding=8);a.pack(fill='x',pady=3)
    axis=tk.StringVar(d,value='X');target=tk.StringVar(d,value='Center');use_bounds=tk.BooleanVar(d,value=False)
    ttk.Label(a,text='Axis').grid(row=0,column=0,sticky='w');ttk.Combobox(a,textvariable=axis,values=('X','Y','Z'),state='readonly',width=5).grid(row=0,column=1,padx=5,sticky='w')
    ttk.Label(a,text='Align to').grid(row=1,column=0,sticky='w');ttk.Combobox(a,textvariable=target,values=('Minimum','Center','Maximum','Primary'),state='readonly',width=12).grid(row=1,column=1,padx=5,sticky='w')
    b=app.button(a,'Align',lambda:run('align',axis=axis.get(),target=target.get(),use_bounds=use_bounds.get()));b.grid(row=0,column=2,sticky='ew',padx=4)
    if n<2:b.state(['disabled'])
    b=app.button(a,'Distribute evenly',lambda:run('distribute',axis=axis.get(),use_bounds=use_bounds.get()));b.grid(row=1,column=2,sticky='ew',padx=4)
    if n<3:b.state(['disabled'])
    ttk.Checkbutton(a,text='Use mesh bounds (world-axis box)',variable=use_bounds).grid(row=2,columnspan=3,sticky='w',pady=(5,0))
    ttk.Label(a,text='Distribution preserves end objects; bounds mode equalizes gaps.',wraplength=335).grid(row=3,columnspan=3,sticky='w',pady=(4,0))
    g=ttk.LabelFrame(body,text='Numeric group transform',padding=8);g.pack(fill='x',pady=3)
    pivot=tk.StringVar(d,value='Selection center');custom=[tk.StringVar(d,value=f'{v:.3f}') for v in points(editor.selected_items(),editor.world.height if kind(editor)=='exterior' else None)[primary_index(editor,editor.selected_items())]]
    p=ttk.Frame(g);p.grid(row=4,columnspan=4,sticky='ew',pady=3)
    ttk.Label(p,text='Pivot').pack(side='left');ttk.Combobox(p,textvariable=pivot,values=PIVOTS,state='readonly',width=17).pack(side='left',padx=4)
    fields=ttk.Frame(g);fields.grid(row=5,columnspan=4,sticky='w')
    for label,var in zip('XYZ',custom):
        ttk.Label(fields,text=label).pack(side='left',padx=(3,1));ttk.Entry(fields,textvariable=var,width=9).pack(side='left')
    def pivot_options():return dict(pivot=pivot.get(),custom=tuple(float(v.get()) for v in custom) if pivot.get()=='Custom XYZ' else (0,0,0))
    v=[]
    for i,label in enumerate(('Move','Rotate °')):
        ttk.Label(g,text=label).grid(row=i+1,column=0,sticky='w')
        for j,axis_label in enumerate(('X','Y','Z')):
            if i==0:ttk.Label(g,text=axis_label).grid(row=0,column=j+1)
            var=tk.StringVar(d,value='0');v.append(var);ttk.Entry(g,textvariable=var,width=9).grid(row=i+1,column=j+1,padx=3,pady=2)
    scale=tk.StringVar(d,value='1');ttk.Label(g,text='Scale ×').grid(row=3,column=0,sticky='w');ttk.Entry(g,textvariable=scale,width=9).grid(row=3,column=1,padx=3)
    def transform():
        try:values=[float(x.get()) for x in v];factor=float(scale.get());opts=pivot_options()
        except ValueError:result.set('Enter valid numeric values.');return
        run('group',translation=tuple(values[:3]),rotation=tuple(values[3:]),factor=factor,**opts)
    app.button(g,'Apply / repeat',transform).grid(row=3,column=2,columnspan=2,sticky='ew',pady=3)
    def mirror():
        try:run('mirror',axis=axis.get(),**pivot_options())
        except ValueError:result.set('Enter valid pivot coordinates.')
    app.button(g,'Reflect positions on selected axis',mirror).grid(row=6,columnspan=4,sticky='ew',pady=3)
    ttk.Label(g,text='Reflection moves origins only; mesh orientation is unchanged.',wraplength=335).grid(row=7,columnspan=4,sticky='w')
    r=ttk.LabelFrame(body,text='Reset (keep positions)',padding=8);r.pack(fill='x',pady=3)
    for label,op in (('Rotation','reset_rotation'),('Scale','reset_scale'),('Both','reset_both')):app.button(r,label,lambda op=op:run(op)).pack(side='left',expand=True,fill='x',padx=2)
    app.button(body,'Rectangular / radial arrays…',lambda:(d.destroy(),array_dialog(editor,app))).pack(fill='x',pady=3)
    ttk.Label(body,textvariable=result,wraplength=360).pack(fill='x',pady=6)
    app.button(body,'Close',d.destroy).pack(anchor='e');d.bind('<Escape>',lambda e:d.destroy());return d


def overlay(editor):
    flag=getattr(editor,'measure_origins',None)
    boundflag=getattr(editor,'measure_bounds',None)
    use_bounds=bool(boundflag and boundflag.get())
    if not use_bounds and (flag is None or not flag.get()):return
    c=editor.canvas;k=kind(editor);items=editor.selected_items();ps=points(items,editor.world.height if k=='exterior' else None)
    if not ps or (not use_bounds and len(ps)<2):return
    if k=='exterior' and editor.mapbox:
        x,y,s=editor.mapbox;limit=editor.world.size*4096
        project=lambda p:(x+p[0]/limit*s,y+s-p[1]/editor.world.extent[1]*s)
    else:
        cam=editor.view.camera if k=='exterior' else editor.camera
        project=lambda p:cam.project(*p)[:2]
    col='#6ee7dc';tag='construction_measure';dx,dy,dz=dimensions(ps)
    def line(a,b):
        x,y=project(a);u,v=project(b);c.create_line(x,y,u,v,fill=col,width=2,dash=(5,3),tags=tag)
    if use_bounds:
        try:boxes=world_boxes(items,ps,lambda b:mesh_bounds(editor,b))
        except ValueError:
            c.create_text(10,max(20,c.winfo_height()-18),text='Mesh bounds unavailable / loading',anchor='sw',fill=col,tags=tag);return
        lo,hi=zip(*envelope(boxes));dx,dy,dz=(h-l for l,h in zip(lo,hi))
        for box in boxes if len(boxes)<=2 else [envelope(boxes)]:
            corners=list(product(*box))
            for i,p in enumerate(corners):
                for a in (1,2,4):
                    if not i&a:line(p,corners[i|a])
        if len(boxes)==2:
            marks=closest_boxes(*boxes);line(*marks);label=f'Bounds gap {math.dist(*marks):,.2f} GU'
        else:marks=();label='Mesh bounds span'
    elif len(ps)==2:
        line(*ps);label=f'Distance {math.dist(*ps):,.2f} GU'
        marks=ps
    else:
        lo=tuple(min(a) for a in zip(*ps));hi=tuple(max(a) for a in zip(*ps))
        corners=[tuple(hi[i] if mask&(1<<i) else lo[i] for i in range(3)) for mask in range(8)]
        for i,p in enumerate(corners):
            for a in range(3):
                if not i&(1<<a):line(p,corners[i|(1<<a)])
        marks=();label=f'{len(ps)} origins · span'
    for p in marks:
        x,y=project(p);c.create_oval(x-4,y-4,x+4,y+4,outline=col,width=2,tags=tag)
    text=f'{label}   ΔX {dx:,.2f}   ΔY {dy:,.2f}   ΔZ {dz:,.2f}'
    t=c.create_text(10,max(20,c.winfo_height()-18),text=text,anchor='sw',fill=col,tags=tag)
    box=c.bbox(t)
    if box:
        bg=c.create_rectangle(box[0]-5,box[1]-3,box[2]+5,box[3]+3,fill='#10151b',outline=col,tags=tag);c.tag_lower(bg,t)


def array_dialog(editor,app):
    if not editable(editor):return
    d=EditorWindow(editor);d.title('Advanced arrays');d.resizable(False,False);d.grab_set()
    body=ttk.Frame(d,padding=10);body.pack(fill='both',expand=True)
    tabs=ttk.Notebook(body);tabs.pack(fill='both',expand=True)
    grid=ttk.Frame(tabs,padding=8);radial=ttk.Frame(tabs,padding=8);tabs.add(grid,text='Rectangular');tabs.add(radial,text='Radial')
    counts=[tk.StringVar(d,value=v) for v in ('2','2','1')];spacing=[tk.StringVar(d,value='128') for _ in range(3)]
    for i,a in enumerate('XYZ'):
        ttk.Label(grid,text=a).grid(row=0,column=i+1)
        ttk.Entry(grid,textvariable=counts[i],width=9).grid(row=1,column=i+1,padx=3)
        ttk.Entry(grid,textvariable=spacing[i],width=9).grid(row=2,column=i+1,padx=3)
    ttk.Label(grid,text='Count').grid(row=1,column=0,sticky='w');ttk.Label(grid,text='Spacing (GU)').grid(row=2,column=0,sticky='w')
    total=tk.StringVar(d,value='8');sweep=tk.StringVar(d,value='360');axis=tk.StringVar(d,value='Z');pivot=tk.StringVar(d,value='Custom XYZ');turn=tk.BooleanVar(d,value=True)
    ps=points(editor.selected_items(),editor.world.height if kind(editor)=='exterior' else None);p=list(pivot_point(ps));p[0]-=128
    xyz=[tk.StringVar(d,value=f'{v:.3f}') for v in p]
    for i,(label,var,values) in enumerate((('Total instances',total,None),('Sweep (°)',sweep,None),('Rotation axis',axis,('X','Y','Z')),('Pivot',pivot,PIVOTS))):
        ttk.Label(radial,text=label).grid(row=i,column=0,sticky='w',pady=2)
        w=ttk.Combobox(radial,textvariable=var,values=values,state='readonly',width=18) if values else ttk.Entry(radial,textvariable=var,width=18)
        w.grid(row=i,column=1,columnspan=3,sticky='w')
    ttk.Label(radial,text='Custom XYZ').grid(row=4,column=0,sticky='w')
    for i,var in enumerate(xyz):ttk.Entry(radial,textvariable=var,width=9).grid(row=4,column=i+1,padx=2)
    ttk.Checkbutton(radial,text='Rotate copies with array',variable=turn).grid(row=5,columnspan=4,sticky='w',pady=4)
    ttk.Label(body,text='Counts include the original. Copies keep world elevation; door links are not copied. One Undo removes the array.',wraplength=350).pack(fill='x',pady=6)
    result=tk.StringVar(d,value='')
    def run():
        try:
            if tabs.index(tabs.select())==0:ok=create_array(editor,'Rectangular',counts=tuple(int(v.get()) for v in counts),spacing=tuple(float(v.get()) for v in spacing))
            else:ok=create_array(editor,'Radial',total=int(total.get()),sweep=float(sweep.get()),axis=axis.get(),pivot=pivot.get(),custom=tuple(float(v.get()) for v in xyz) if pivot.get()=='Custom XYZ' else (0,0,0),rotate_objects=turn.get())
            if ok:d.destroy()
        except (ValueError,TypeError,OverflowError) as e:result.set(str(e))
    ttk.Label(body,textvariable=result,wraplength=350).pack(fill='x')
    app.button(body,'Create array',run).pack(side='left',pady=4);app.button(body,'Cancel',d.destroy).pack(side='right',pady=4)
    d.bind('<Escape>',lambda e:d.destroy());return d
