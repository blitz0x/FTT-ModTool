"""Independent, read-only scene snapshots and a visual asset sampling dock.

No source reference IDs, linked-door data, inventories or scripts are copied.
Destination placement runs through its existing validation/history pipeline.
"""
from interiors import extent
from world_capacity import MAX_EXTERIOR_OBJECTS
from copy import copy, deepcopy
import ctypes
import struct
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hitch_monitor import timed, editor_priority
from math import isfinite, inf
import tkinter as tk
from tkinter import ttk
from viewport import Camera
from mesh_view import world_vertices, projected_faces
from scene_camera_gestures import pan, wheel
from camera_movement import CameraMovement

BG = '#30263e'
ACCENT = '#e4c2ff'
RENDER_MODES = ('Shaded', 'Solid', 'Wireframe')
# Keep reference uploads below the renderer's eviction threshold even if DDS
# decoding expands compressed data. No per-frame eviction/reload cycle.
REFERENCE_TEXTURE_LIMIT = 384 * 1024 * 1024
REFERENCE_TEXTURE_COUNT = 200


def terrain_textures(library, mesh):
    result = copy(mesh)
    result.textures = {}
    for path in dict.fromkeys(p[2] for p in mesh.parts if p[2]):
        try:
            result.textures[path] = library.read_asset(path)
        except (ValueError, OSError, struct.error):
            pass
    return result



def locations(app):
    from original_locations import catalog
    from multiworld import worlds
    out = {}
    for slot,w in worlds(app.world).items():
        out[slot,-1] = 'Project exterior · '+w.name
        for c in w.interiors:
            out[slot,c['slot']] = 'Project interior · '+c['name']+' / '+w.name
    for cid,(name,kind,_,_) in catalog(app.game_master).items():
        out[-1,cid] = 'Original '+kind.lower()+' · '+name+f' [{cid:08X}]'
    return out


def snapshot(app,key):
    """Return independent geometry and absolute positions, not live project objects."""
    from multiworld import worlds
    if key[0] == -1:
        from preview_travel import original_cell_scene
        refs,terrain,skipped,_ = original_cell_scene(app.world,key[1],app.game_master)
        return deepcopy(refs),terrain,skipped
    w=worlds(app.world)[key[0]]
    if key[1] == -1:
        from meshes import Mesh
        from world_gates import generated_exterior_objects
        refs=deepcopy([*w.objects,*generated_exterior_objects(w)])
        for o in refs:o['offset']+=w.height(o['x'],o['y'])
        # Bounded terrain overview; objects retain exact transforms.
        n=min(w.n-1,40); limit=w.size*4096; step=limit/n;step_y=w.extent[1]/n
        v=[(x*step,y*step_y,w.height(x*step,y*step_y)) for y in range(n+1) for x in range(n+1)]
        f=[]
        for y in range(n):
            for x in range(n):
                i=y*(n+1)+x;f.extend(((i,i+1,i+n+2),(i,i+n+2,i+n+1)))
        terrain=(Mesh(v,f),dict(x=0,y=0,offset=0,angle=0,scale=1))
        return refs,terrain,0
    c=next(c for c in w.interiors if c['slot']==key[1])
    return deepcopy(c['objects']),None,0


def copy_shape(o,master):
    from original_scenery import allowed_base
    if not allowed_base(master,o['base']):raise ValueError('This asset is not a supported placeable record in the loaded game data.')
    values={k:float(o.get(k,default)) for k,default in [('angle',0),('angle_x',0),('angle_y',0),('scale',1)]}
    if not all(isfinite(v) for v in values.values()) or not .01<=values['scale']<=10:
        raise ValueError('Source transform is outside the shared placement limits (scale 0.01–10).')
    return values


def placement_shape(editor,base):
    template=getattr(editor,'reference_shape',None)
    return dict(angle_x=template[1]['angle_x'],angle_y=template[1]['angle_y'],scale=template[1]['scale']) if template and template[0]==base else dict(scale=1.)


def arm_copy(workspace,o):
    a=workspace.app
    if workspace.busy():raise ValueError('Finish the active editing gesture first.')
    if a.workflows.active!='World Builder':raise ValueError('Open an editable World Builder location first.')
    shape=copy_shape(o,a.game_master);asset=a.game_master.entries[o['base']]
    if workspace.visible_original():
        original=workspace.original_editor;editor=original.scene
        if not original.scenery_ready or original.actor is not None or not getattr(editor,'scene_edit',False):raise ValueError('Open an editable original scenery location first.')
        editor.commit_fields()
        if editor.fields_dirty:raise ValueError('Finish the current transform edit first.')
    elif workspace.visible_interior():
        editor=a.interior_window
        if not editor.cell():raise ValueError('Create or select an interior first.')
    else:editor=a
    if workspace.npcs.active():workspace.npcs.close()
    editor.reference_group=None;editor.reference_prefab=None
    editor.assets.selection_clear(0,'end')
    if editor is a:
        a.asset_selected(follow=False);a.pending=asset;a.placement_point=None;a.placement_alt=False
        a.tool.set('Place');a.asset_detail.set(f'Reference copy · {asset.edid} [{asset.id:08X}]');a.status.set('Reference copy · '+asset.edid+' · click to place · R rotates')
    else:
        editor.asset=asset;editor.place_selected()
    from placement import reset_rotation
    reset_rotation(editor);editor.reference_shape=(asset.id,shape);editor.placement_angle=shape['angle']%360
    if hasattr(editor,'place_angle_label'):editor.place_angle_label.set(f'{editor.placement_angle:g}°')
    editor.canvas.focus_set()
    if editor is a:a.request_redraw()
    else:editor.schedule()
    return editor


def arm_group(workspace,objects):
    if len(objects)<2:raise ValueError('Select at least two objects.')
    if len(objects)>4096:raise ValueError('Select at most 4096 objects.')
    master=workspace.app.game_master
    clean=[]
    for o in objects:
        if o.get('disabled'):raise ValueError('Disabled references cannot be copied.')
        shape=copy_shape(o,master)
        xyz={k:float(o[k]) for k in ('x','y','offset')}
        if not all(isfinite(v) for v in xyz.values()):raise ValueError('Invalid source position.')
        clean.append(dict(base=o['base'],**xyz,**shape))
    editor=arm_copy(workspace,clean[0]);editor.reference_group=clean
    editor.reference_group_master=master
    (workspace.app.status if editor is workspace.app else editor.note if hasattr(editor,'note') else editor.info).set(f'{len(clean)} reference objects ready · click to place · R rotates arrangement')
    return editor


def arm_prefab(editor,prefab,angle,scale,lift):
    from ftt.construction.prefabs import resolve
    from original_scenery import allowed_base
    app=editor.app;ids=resolve(prefab,app.game_master)
    if not all(allowed_base(app.game_master,b) for b in ids):raise ValueError('Prefab contains a record that cannot be placed safely.')
    group=[dict(base=b,x=o['x'],y=o['y'],offset=o['z'],angle=o['angle'],angle_x=o['angle_x'],angle_y=o['angle_y'],scale=o['scale']) for b,o in zip(ids,prefab['objects'])]
    if app.locations.busy():raise ValueError('Finish the active edit first.')
    if editor.assembly_original:
        editor.commit_fields()
        if editor.fields_dirty:raise ValueError('Finish the current transform edit first.')
    elif not editor.cell():raise ValueError('Create or select an interior first.')
    editor.asset=app.game_master.entries[ids[0]];editor.place_selected()
    editor.reference_group=group;editor.reference_group_master=app.game_master;editor.reference_prefab=(deepcopy(prefab),scale,lift)
    editor.placement_angle=angle%360;editor.prefab_pending=prefab
    if hasattr(editor,'place_angle_label'):editor.place_angle_label.set(f'{editor.placement_angle:g}°')
    (editor.note if editor.assembly_original else editor.info).set(f'{prefab["name"]} · {len(group)} objects · click to place · R rotates')
    editor.canvas.focus_set();editor.schedule()
    return editor


def group_objects(editor,anchor,kind):
    """Compute and validate all members before any destination mutation."""
    from ftt.construction.construction import rotate_vertex
    from original_scenery import allowed_base,position
    from interiors import EXTENT
    app=editor if kind=='exterior' else editor.app
    group=editor.reference_group
    if editor.reference_group_master is not app.game_master:raise ValueError('Game data changed; copy the reference selection again.')
    first=group[0];delta=anchor['angle']-first['angle'];x,y,z=(anchor[k] for k in ('x','y','offset'))
    if kind=='exterior':z+=app.world.height(x,y)
    prefab=getattr(editor,'reference_prefab',None)
    if prefab:
        _,scale,lift=prefab;delta=anchor['angle'];z+=lift
        # Placement candidates add a lift for lights; a prefab has its own anchor.
        if app.game_master.entries[group[0]['base']].typ=='LIGH':z-=128.
    else:scale=1.
    result=[]
    for src in group:
        if not allowed_base(app.game_master,src['base']):raise ValueError('A reference asset is no longer available.')
        relative=(src['x'],src['y'],src['offset']) if prefab else (src['x']-first['x'],src['y']-first['y'],src['offset']-first['offset'])
        dx,dy,dz=rotate_vertex(tuple(v*scale for v in relative),z=delta)
        px,py,pz=x+dx,y+dy,z+dz
        if kind in ('exterior','interior'):
            limit=app.world.size*4096 if kind=='exterior' else extent(editor.cell())
            if not 0<=px<limit or not 0<=py<(app.world.extent[1] if kind=='exterior' else limit):raise ValueError('Arrangement extends outside the editable location.')
            if kind=='exterior':pz-=app.world.height(px,py)
        if not all(isfinite(v) for v in (px,py,pz)) or abs(pz)>(100000 if kind=='interior' else 1000000):raise ValueError('Arrangement elevation exceeds placement limits.')
        o=dict(src,x=px,y=py,offset=pz,angle=(src['angle']+delta)%360,scale=src['scale']*scale)
        if not .01<=o['scale']<=10:raise ValueError('Arrangement exceeds scale limits.')
        if kind=='original':position(app.game_master,editor.cell_id,o);o['disabled']=False
        result.append(o)
    return result


def place_group(editor,anchor,kind):
    from original_scenery import allocate,LIMIT
    from interiors import MAX_OBJECTS
    app=editor if kind=='exterior' else editor.app
    new=group_objects(editor,anchor,kind)
    label='Place prefab' if getattr(editor,'reference_prefab',None) else 'Copy reference arrangement'
    if kind=='original':
        start=int(allocate(app.world))
        if start+len(new)>LIMIT:raise ValueError('Not enough original scenery IDs.')
        table=deepcopy(editor.area().get('objects',{}));table.update({str(start+i):o for i,o in enumerate(new)})
        editor.commit(label,objects=table,next_object=start+len(new));editor.sync_from_project();editor.select_many(tuple(-start-i for i in range(len(new))))
    else:
        target=app.world.objects if kind=='exterior' else editor.cell()['objects']
        used={o['slot'] for o in target};free=[i for i in range(MAX_EXTERIOR_OBJECTS if kind=='exterior' else MAX_OBJECTS) if i not in used]
        if len(new)>len(free):raise ValueError('Not enough object slots for this arrangement.')
        new=[dict(o,slot=s) for o,s in zip(new,free)]
        if kind=='exterior':
            app.snapshot_scene(label);start=len(target);target.extend(new);app.select_many(range(start,len(target)));app.refresh_objects();app.finish_edit();app.redraw()
        else:
            def apply():target.extend(new);editor.select_many(tuple(o['slot'] for o in new))
            if not editor.commit(label,apply):return False
    (app.status if kind=='exterior' else editor.note if kind=='original' else editor.info).set(f'Copied {len(new)} objects · click to place again or Esc to stop')
    return True


def group_overlay(editor,anchor,kind):
    if not anchor or not getattr(editor,'reference_group',None):return
    try:items=group_objects(editor,anchor,kind);color='#82c5f4';message=f'{len(items)} objects · click to place'
    except ValueError as exc:items=[];color='#f28c87';message=str(exc)
    c=editor.canvas
    for o in items[:512]:
        if kind=='exterior' and editor.mapbox:
            a,b,s=editor.mapbox;limit=editor.world.size*4096;x,y=a+o['x']/limit*s,b+s-o['y']/editor.world.extent[1]*s
        else:
            cam=editor.view.camera if kind=='exterior' else editor.camera
            z=o['offset']+(editor.world.height(o['x'],o['y']) if kind=='exterior' else 0);x,y=cam.project(o['x'],o['y'],z)[:2]
        c.create_rectangle(x-5,y-5,x+5,y+5,outline=color,width=2,dash=(3,2),tags='reference_group')
    c.create_text(12,30,anchor='nw',text=message,fill=color,tags='reference_group')


def cancel_group(editor):
    if editor is not None and getattr(editor,'reference_group',None):
        editor.reference_group=None;editor.reference_shape=None;editor.reference_prefab=None
        if editor.tool.get()=='Place':editor.tool.set('Select')


class ReferenceDock(tk.Frame):
    def __init__(self,workspace):
        self.workspace=workspace;self.app=workspace.app
        super().__init__(self.app,bg=BG,highlightbackground='#9474b3',highlightthickness=2,width=480)
        self.source=None;self.source_master=None;self.refs=[];self.terrain=None;self.selected=None;self.selection=set();self.rows=[];self.timer=None;self.drag=None;self.camera=Camera(exaggeration=1);self.camera.unbounded=True;self.camera.background=(48/255,38/255,62/255,1.);self.gl_failed=False;self.gpu_scene=[];self.photo=None;self.local_meshes={};self.width_fraction=.38;self.loader=None;self.load_job=None;self.load_library=None;self.load_generation=0;self.mesh_poll=None;self.mesh_weight=0;self.render_owner=None;self.render_geometry=OrderedDict();self.render_buffers={};self.render_textures=OrderedDict();self.render_texture_sizes={};self.texture_sources={};self.texture_weight=0;self.texture_limited=False;self.terrain_loaded=False;self.closed=False;self.mode=tk.StringVar(self,value=RENDER_MODES[0]);self.render_mode=RENDER_MODES[0]
        self.pack_propagate(False)
        grip=tk.Frame(self,bg='#9474b3',cursor='sb_h_double_arrow',width=5);grip.pack(side='left',fill='y');grip.bind('<B1-Motion>',self.resize)
        bar=tk.Frame(self,bg=BG);bar.pack(fill='x',padx=5,pady=4)
        tk.Label(bar,text='REFERENCE  /  READ ONLY',bg=BG,fg=ACCENT,font=('TkDefaultFont',11,'bold')).pack(side='left')
        ttk.Button(bar,text='×',width=3,command=workspace.close_reference).pack(side='right')
        bar=ttk.Frame(self);bar.pack(fill='x',padx=4)
        ttk.Button(bar,text='Choose scene…',command=self.choose).pack(side='left');ttk.Button(bar,text='Reload',command=self.reload).pack(side='left');ttk.Button(bar,text='Fit',command=self.fit).pack(side='left');ttk.Button(bar,text='Top',command=self.top).pack(side='left')
        modebar=ttk.Frame(self);modebar.pack(fill='x',padx=4,pady=(3,0))
        ttk.Label(modebar,text='Shading').pack(side='left',padx=(0,5))
        self.mode_picker=ttk.Combobox(modebar,textvariable=self.mode,values=RENDER_MODES,state='readonly',width=12)
        self.mode_picker.pack(side='left');self.mode_picker.bind('<<ComboboxSelected>>',lambda e:self.change_mode());self.mode_picker.bind('<MouseWheel>',lambda e:'break')
        cutbar=ttk.Frame(self);cutbar.pack(fill='x',padx=4);self.cut=tk.BooleanVar(self,False);self.cut_z=tk.StringVar(self,'180');ttk.Checkbutton(cutbar,text='Cutaway',variable=self.cut,command=self.schedule).pack(side='left');ttk.Label(cutbar,text='Ceiling Z').pack(side='left',padx=4);ceiling=ttk.Entry(cutbar,textvariable=self.cut_z,width=9);ceiling.pack(side='left');self.cut_z.trace_add('write',lambda *_:self.schedule())
        from cutaway_slider import CutawaySlider,height_range
        self.cut_slider=CutawaySlider(cutbar,self.cut_z,self.cut,lambda value:height_range(self.refs,value,terrain=self.terrain),self.schedule);self.cut_slider.pack(side='left',fill='x',expand=True,padx=4)
        self.title_var=tk.StringVar(self,value='Choose an original or project scene.');tk.Label(self,textvariable=self.title_var,bg=BG,fg=ACCENT,anchor='w',wraplength=420).pack(fill='x',padx=5,pady=3)
        self.canvas=tk.Canvas(self,bg=BG,highlightthickness=0,takefocus=True);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self.schedule());self.canvas.bind('<Button-1>',self.pick);self.canvas.bind('<Double-Button-1>',self.double_pick)
        for b,mode in [(2,'pan'),(3,'orbit')]:
            self.canvas.bind(f'<Button-{b}>',lambda e,m=mode:self.start(e,m));self.canvas.bind(f'<B{b}-Motion>',self.motion);self.canvas.bind(f'<ButtonRelease-{b}>',lambda e:setattr(self,'drag',None))
        for ev in ('<MouseWheel>','<Button-4>','<Button-5>'):self.canvas.bind(ev,self.zoom)
        self.keys=CameraMovement(self.canvas,lambda:self.camera,lambda:True,lambda:False,self.schedule,lambda:self.app.camera_speed('exterior' if self.terrain is not None else 'interior'),lambda:self.app.camera_boost,lambda:self.app.camera_smoothing)
        self.canvas.bind('<KeyPress>',self.key);self.canvas.bind('<KeyRelease>',self.keys.release);self.canvas.bind('<FocusOut>',lambda e:self.keys.stop())
        # Never propagate destructive or editor-global shortcuts from the reference.
        for ev in ('<Delete>','<BackSpace>','<Control-z>','<Control-y>','<Control-d>','<Control-s>','<Escape>'):self.canvas.bind(ev,lambda e:'break')
        bar=ttk.Frame(self);bar.pack(fill='x',padx=4);ttk.Label(bar,text='Filter scene objects').pack(side='left');self.query=tk.StringVar(self);ttk.Entry(bar,textvariable=self.query).pack(side='left',fill='x',expand=True);self.query.trace_add('write',lambda *_:self.filter())
        self.list=tk.Listbox(self,height=5,selectmode='extended',bg='#241d30',fg='#eae0f3',selectbackground='#75558e',exportselection=False);self.list.pack(fill='x',padx=4);self.list.bind('<<ListboxSelect>>',self.list_pick);self.list.bind('<Double-Button-1>',lambda e:self.copy());self.list.bind('<Delete>',lambda e:'break')
        bar=ttk.Frame(self);bar.pack(fill='x',padx=4,pady=4);self.copy_btn=ttk.Button(bar,text='← Copy to editable scene',command=self.copy,state='disabled');self.copy_btn.pack(side='left',fill='x',expand=True);ttk.Button(bar,text='Focus',command=self.focus).pack(side='right')
        bar=ttk.Frame(self);bar.pack(fill='x',padx=4);ttk.Button(bar,text='Select filtered',command=lambda:self.select_set(self.selection.union(self.rows))).pack(side='left');ttk.Button(bar,text='Clear',command=lambda:self.select(None)).pack(side='left');ttk.Button(bar,text='Save prefab…',command=self.save_prefab).pack(side='right')
        self.note=tk.StringVar(self,value='Click an object or choose it from the list.');tk.Label(self,textvariable=self.note,bg=BG,fg='#e0d1eb',anchor='w',justify='left',wraplength=420).pack(fill='x',padx=5,pady=4)
        self.render_note=tk.StringVar(self);tk.Label(self,textvariable=self.render_note,bg=BG,fg='#bba9ce',anchor='w',wraplength=420).pack(fill='x',padx=5)
    def resize(self,e):
        w=max(1,self.app.winfo_width());self.width_fraction=max(.25,min(.55,(self.app.winfo_rootx()+w-e.x_root)/w));self.workspace.show_reference();return 'break'
    def ceiling(self):
        try:z=float(self.cut_z.get());return z if self.cut.get() and isfinite(z) else inf
        except ValueError:return inf
    def choose(self):
        if getattr(self,'picker',None) and self.picker.winfo_exists():self.picker.lift();return
        from reference_picker import ReferencePicker
        self.picker=ReferencePicker(self)
    def load(self,key):
        try:
            from processing import processing
            with processing(self.app,'Loading read-only reference…'):refs,terrain,skipped=snapshot(self.app,key)
        except (ValueError,OSError,KeyError,StopIteration,TypeError) as exc:self.note.set(str(exc) or 'Reference is unavailable.');return False
        self.cancel_load();self.release_render_cache();self.load_library=None;self.mesh_weight=0;self.reset_texture_budget();self.source=key;self.source_master=self.app.game_master;self.refs=refs;self.terrain=terrain;self.selected=None;self.selection.clear();self.skipped=skipped;self.local_meshes.clear();self.gpu_scene=[];self.gl_failed=False;self.cut.set(terrain is None);self.cut_z.set(str(min((o['offset'] for o in refs),default=0)+180));self.cut_slider.refresh_range();self.title_var.set(locations(self.app)[key]);self.query.set('');self.filter();self.select(None);self.fit();return True
    def reload(self):
        if self.source is not None:self.load(self.source)
    def label(self,o):
        e=getattr(self.app.game_master,'entries',{}).get(o['base']);return (e.name or e.edid or f'{e.id:08X}')+' · '+e.edid if e else f'Asset {o["base"]:08X}'
    def filter(self):
        q=self.query.get().casefold().split();self.rows=[i for i,o in enumerate(self.refs) if all(t in self.label(o).casefold() for t in q)];self.list.delete(0,'end')
        for i in self.rows:self.list.insert('end',self.label(self.refs[i]))
        for j,i in enumerate(self.rows):
            if i in self.selection:self.list.selection_set(j)
    def select(self,i,add=False):
        keys=set(self.selection) if add else set()
        if i is not None:
            if add and i in keys:keys.remove(i)
            else:keys.add(i)
        self.select_set(keys,i)
    def select_set(self,keys,primary=None):
        self.selection={i for i in keys if 0<=i<len(self.refs)}
        self.selected=primary if primary in self.selection else min(self.selection,default=None)
        self.list.selection_clear(0,'end')
        for j,i in enumerate(self.rows):
            if i in self.selection:self.list.selection_set(j)
        if self.selected in self.rows:self.list.see(self.rows.index(self.selected))
        self.copy_btn.state(['disabled'])
        self.copy_btn.configure(text=f'← Copy {len(self.selection)} objects' if len(self.selection)>1 else '← Copy to editable scene')
        if not self.selection:self.note.set('Select objects to copy. Ctrl-click adds or removes objects.');self.schedule();return
        try:
            for i in self.selection:
                if self.refs[i].get('disabled'):raise ValueError('Disabled references cannot be copied.')
                copy_shape(self.refs[i],self.app.game_master)
            self.copy_btn.state(['!disabled']);self.note.set(f'{len(self.selection)} objects selected · ready to copy' if len(self.selection)>1 else self.label(self.refs[self.selected])+' · ready to copy')
        except ValueError as e:self.note.set(str(e))
        self.schedule()
    def list_pick(self,e=None):
        keys=(self.selection-set(self.rows))|{self.rows[j] for j in self.list.curselection()}
        if keys!=self.selection:self.select_set(keys)
    def objects(self):
        return [self.refs[i] for i in ([self.selected]+sorted(self.selection-{self.selected}) if self.selected is not None else [])]
    def copy(self):
        if not self.selection:return 'break'
        if self.source_master is not self.app.game_master:self.note.set('Game data changed. Reload the reference first.');return 'break'
        try:
            objs=self.objects()
            if any(o.get('disabled') for o in objs):raise ValueError('Disabled references cannot be copied.')
            if len(objs)>1:arm_group(self.workspace,objs)
            else:arm_copy(self.workspace,objs[0])
            self.note.set(f'{len(objs)} selected · copy ready on left. Click to place; repeat as needed.')
        except ValueError as exc:self.note.set(str(exc))
        return 'break'
    def save_prefab(self):
        if not self.selection:return
        if self.source_master is not self.app.game_master:self.note.set('Reload the reference first.');return
        from dark_dialogs import simpledialog
        from ftt.construction.prefabs import capture,new_entry
        from types import SimpleNamespace
        name=simpledialog.askstring('Save reference prefab','Assembly name:',parent=self)
        if name is None:return
        try:
            objs=self.objects()
            for o in objs:
                if o.get('disabled'):raise ValueError('Disabled references cannot be copied.')
                copy_shape(o,self.app.game_master)
            item=new_entry(capture(SimpleNamespace(height=lambda x,y:0),objs,self.app.game_master,name))
            self.app.prefab_query.set('');self.app.prefab_write(self.app.prefabs+[item],item['id']);self.note.set('Saved prefab · '+item['name'])
        except (ValueError,OSError,TypeError) as exc:self.note.set(str(exc))
    def fit(self):
        pts=[(o['x'],o['y'],o['offset']) for o in self.refs]
        if self.terrain:
            m,o=self.terrain;b=m.bounds
            pts.extend((o['x']+x,o['y']+y,o['offset']+z) for x in b[0] for y in b[1] for z in b[2])
        if pts:
            lo=[min(p[i] for p in pts) for i in range(3)];hi=[max(p[i] for p in pts) for i in range(3)];self.camera.x,self.camera.y,self.camera.z=[(a+b)/2 for a,b in zip(lo,hi)];self.camera.extent=max(256,*(b-a for a,b in zip(lo,hi)))
        self.camera.zoom=1.1;self.schedule()
    def focus(self):
        if self.selected is None:return
        o=self.refs[self.selected];
        if self.cut.get() and self.ceiling()<o['offset']+80:self.cut_z.set(f'{o["offset"]+180:g}')
        self.camera.x,self.camera.y,self.camera.z=o['x'],o['y'],o['offset'];self.camera.zoom=max(self.camera.zoom,min(64,self.camera.extent/400));self.schedule()
    def top(self):self.camera.toggle_top();self.schedule()
    def key(self,e):
        if e.keysym.lower()=='t':self.top()
        elif e.keysym.lower()=='c':self.focus()
        else:self.keys.press(e)
        return 'break'
    def start(self,e,mode):self.canvas.focus_set();self.drag=(mode,e.x,e.y);return 'break'
    def motion(self,e):
        if self.drag:
            mode,x,y=self.drag;self.drag=(mode,e.x,e.y)
            if mode=='pan':pan(self.camera,e.x-x,e.y-y)
            else:self.camera.orbit(e.x-x,e.y-y)
            self.schedule()
        return 'break'
    def zoom(self,e):wheel(self.camera,e,128);self.schedule();return 'break'
    def double_pick(self,e):
        self.pick(e);return self.copy()
    def pick(self,e):
        self.canvas.focus_set();hits=self.canvas.find_overlapping(e.x-2,e.y-2,e.x+2,e.y+2)
        for item in reversed(hits):
            tag=next((t for t in self.canvas.gettags(item) if t.startswith('ref:')),None)
            if tag:self.select(int(tag[4:]),bool(getattr(e,"state",0)&4));return 'break'
        if self.gpu_scene and self.app.renderer and 0<=e.x<self.camera.width and 0<=e.y<self.camera.height:
            try:
                r=self.app.renderer;cam=self.camera
                with self.reference_render(r):
                    r.textured=False;r.begin(cam,pick=True);cut=self.ceiling();r.clip_ceiling(cut if isfinite(cut) else None)
                    try:
                        for m,t,i in self.gpu_scene:r.draw(m,t,pick=0 if i is None else i+1)
                        hit=r.pixel(int(e.x),int(e.y),cam.height)
                    finally:r.clip_ceiling()
                self.select(hit-1 if 0<hit<=len(self.refs) else None,bool(getattr(e,"state",0)&4));return 'break'
            except Exception:self.gl_failed=True;self.schedule()
        self.select(None);return 'break'
    def reset_texture_budget(self):
        self.texture_sources.clear();self.texture_weight=0;self.texture_limited=False;self.terrain_loaded=False
    def change_mode(self):
        mode=self.mode.get()
        if mode not in RENDER_MODES:self.mode.set(self.render_mode);return
        if mode==self.render_mode:return
        previous=self.render_mode;self.render_mode=mode
        if mode=='Shaded' and previous!='Shaded':
            # Geometry-only loads may have completed in the other modes.
            # Start a fresh, private, asynchronous textured working set.
            self.cancel_load();self.release_render_cache();self.local_meshes.clear();self.mesh_weight=0;self.reset_texture_budget();self.gpu_scene=[]
            if self.terrain:
                mesh=copy(self.terrain[0]);mesh.textures={};self.terrain=(mesh,self.terrain[1])
        self.schedule()
    def admit_textures(self,mesh,terrain=False):
        accepted={}
        for path,raw in mesh.textures.items():
            if len(raw)<128 or raw[:4]!=b'DDS ':continue
            h,w=struct.unpack_from('<II',raw,12)
            if not 0<w<=8192 or not 0<h<=8192:continue
            key=(path,len(raw),hash(raw),terrain)
            if key in self.texture_sources:
                accepted[path]=self.texture_sources[key];continue
            # Worst-case RGBA allocation plus terrain mipmaps, with room for
            # the source bytes retained in RAM. Duplicate diffuse data is shared.
            weight=(w*h*4*4//3 if terrain else w*h*4)+len(raw)
            if len(self.texture_sources)>=REFERENCE_TEXTURE_COUNT or self.texture_weight+weight>REFERENCE_TEXTURE_LIMIT:
                self.texture_limited=True;continue
            self.texture_sources[key]=raw;self.texture_weight+=weight;accepted[path]=raw
        mesh.textures=accepted
    def cancel_load(self):
        self.load_generation+=1
        if self.load_job is not None:
            self.load_job[2].cancel()
            # An already running parse can finish, but cannot publish a result.
    def pause(self):
        self.keys.stop()
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.mesh_poll is not None:self.after_cancel(self.mesh_poll);self.mesh_poll=None
        self.cancel_load()
    def poll_mesh(self):
        self.mesh_poll=None
        if self.closed or not self.winfo_ismapped():return
        if self.load_job is None:return
        if self.load_job[2].done():self.schedule()
        else:self.mesh_poll=self.after(100,self.poll_mesh)
    def collect_mesh(self):
        if self.load_job is None:return
        generation,base,job=self.load_job
        if not job.done():return
        self.load_job=None
        if generation!=self.load_generation or job.cancelled():return
        try:mesh=job.result()
        except Exception:mesh=None
        if base is None:
            self.terrain_loaded=True
            if mesh is not None and self.terrain is not None:
                self.admit_textures(mesh,terrain=True);self.terrain=(mesh,self.terrain[1])
            return
        weight=len(mesh.vertices)+len(mesh.faces) if mesh else 0
        if self.mesh_weight+weight>450000:mesh=None;weight=0
        if mesh is not None:self.admit_textures(mesh)
        self.local_meshes[base]=mesh;self.mesh_weight+=weight
    def request_mesh(self,base):
        if base in self.local_meshes:return self.local_meshes[base]
        if self.load_job is not None or len(self.local_meshes)>=128 or self.mesh_weight>=450000:return None
        asset=self.app.game_master.entries.get(base)
        if not asset or not asset.model:self.local_meshes[base]=None;return None
        self.ensure_loader()
        self.load_job=(self.load_generation,base,self.loader.submit(self.load_library.load,asset.model,load_textures=self.render_mode=='Shaded'))
        return None
    def ensure_loader(self):
        if self.loader is None:self.loader=ThreadPoolExecutor(max_workers=1,thread_name_prefix='ReferenceNIF')
        if self.load_library is None:
            from meshes import MeshLibrary
            self.load_library=MeshLibrary.for_project(getattr(self.app.game_master,'data_dir',self.app.game_master.path.parent),self.app.world)
    def request_terrain_textures(self):
        if self.render_mode!='Shaded' or self.terrain_loaded or self.load_job is not None or not self.terrain:return
        mesh=self.terrain[0]
        if not any(p[2] for p in mesh.parts):self.terrain_loaded=True;return
        self.ensure_loader()
        self.load_job=(self.load_generation,None,self.loader.submit(terrain_textures,self.load_library,mesh))
    def release_render_cache(self):
        r=self.render_owner
        if r is not None and not r.closed:
            old=r.buffers;r.buffers=self.render_buffers
            try:
                for key in list(r.buffers):r.release_buffers(key)
            finally:r.buffers=old
            from native_gl import U
            for name in self.render_textures.values():
                if name:r.DeleteTextures(1,ctypes.byref(U(name)))
        self.render_owner=None;self.render_geometry.clear();self.render_buffers.clear();self.render_textures.clear();self.render_texture_sizes.clear()
    @contextmanager
    def reference_render(self,r):
        # Separate GPU geometry AND texture namespaces on the same GL context.
        if self.render_owner is not r:self.release_render_cache();self.render_owner=r
        old=(r.geometry,r.buffers,r.textures,r.texture_sizes,r.textured,r.last_draw_textures,r.texture_uploads,r.texture_evictions)
        r.geometry,r.buffers,r.textures,r.texture_sizes,r.textured=self.render_geometry,self.render_buffers,self.render_textures,self.render_texture_sizes,self.render_mode=='Shaded'
        try:yield
        finally:
            r.geometry,r.buffers,r.textures,r.texture_sizes,r.textured,r.last_draw_textures,r.texture_uploads,r.texture_evictions=old
            r.PolygonMode(0x0408,0x1B02)
    def schedule(self):
        if not self.closed and self.timer is None and self.winfo_manager():self.timer=self.after(80,self.draw_when_idle)
    def draw_when_idle(self):
        self.timer=None
        if self.closed or not self.winfo_ismapped():return
        if self.workspace.busy() or editor_priority(self.app):self.timer=self.after(150,self.draw_when_idle);return
        self.draw()
    @timed('Reference viewport redraw')
    def draw(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.closed or not self.winfo_ismapped():return
        if self.workspace.busy():self.timer=self.after(150,self.draw_when_idle);return
        self.collect_mesh()
        c=self.canvas;cam=self.camera;cam.width=max(1,c.winfo_width());cam.height=max(1,c.winfo_height());c.delete('all')
        if self.source is None:c.create_text(cam.width/2,cam.height/2,text='Choose a reference scene',fill=ACCENT);return
        if self.source_master is not self.app.game_master:c.create_text(cam.width/2,cam.height/2,text='Reload reference after game data change',fill=ACCENT,width=cam.width-20);return
        self.gpu_scene=[];faces=[];proxies=[];pending=False;meshes={};cut=self.ceiling()
        renderer=self.app.renderer if self.app.use_gl.get() and not self.gl_failed else None
        budget=350000 if renderer else 24000;scene=[]
        if self.terrain:
            if renderer:self.request_terrain_textures()
            m,o=self.terrain;scene.append((m,o,None))
        # Prefer selected and screen-center objects for bounded rendering and loading.
        ordered=sorted(enumerate(self.refs),key=lambda it:(it[0] not in self.selection, sum((v-u)**2 for v,u in zip(cam.project(it[1]['x'],it[1]['y'],it[1]['offset'])[:2],(cam.width/2,cam.height/2)))))
        for i,o in ordered:
            x,y,d=cam.project(o['x'],o['y'],o['offset']);base=o['base']
            if not (-220<x<cam.width+220 and -220<y<cam.height+220):continue
            if base not in meshes:
                meshes[base]=self.request_mesh(base)
            m=meshes[base];selected=i in self.selection
            if base not in self.local_meshes and len(self.local_meshes)<128 and self.mesh_weight<450000:pending=True
            if m and m.vertices and len(m.faces)<=budget:
                budget-=len(m.faces);scene.append((m,o,i));continue
            if o['offset']<=cut and 0<=x<=cam.width and 0<=y<=cam.height:proxies.append((i,x,y,selected))
        rendered=False
        if renderer:
            try:
                with self.reference_render(renderer):
                    renderer.begin(cam,wire=self.render_mode=='Wireframe');renderer.clip_ceiling(cut if isfinite(cut) else None)
                    try:
                        for m,o,i in scene:
                            t=(o['x'],o['y'],o['offset'],o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0))
                            renderer.draw(m,t,selected=i is not None and i in self.selection,terrain=i is None);self.gpu_scene.append((m,t,i))
                    finally:renderer.clip_ceiling()
                    data=renderer.image(cam.width,cam.height)
                if self.photo is None:self.photo=tk.PhotoImage(master=c,data=data,format='PPM')
                else:self.photo.configure(data=data,format='PPM')
                c.create_image(0,0,anchor='nw',image=self.photo);rendered=True
            except Exception:
                self.gl_failed=True;self.gpu_scene=[];c.delete('all')
        if not rendered:
            remaining=24000
            for m,o,i in scene:
                if len(m.faces)>remaining:
                    if i is not None and o['offset']<=cut:
                        x,y,_=cam.project(o['x'],o['y'],o['offset']);proxies.append((i,x,y,i in self.selection))
                    continue
                q=projected_faces(m,world_vertices(m,o,o['offset']),cam,remaining,i is not None and i in self.selection,cut if isfinite(cut) else None);remaining-=len(m.faces)
                faces.extend((depth,points,col,i) for depth,points,col in q)
            for _,q,col,i in sorted(faces,key=lambda f:f[0],reverse=True):c.create_polygon(*(v for p in q for v in p[:2]),fill='' if self.render_mode=='Wireframe' else col,outline=col if self.render_mode=='Wireframe' else '',tags=(() if i is None else (f'ref:{i}',)))
        for i,x,y,selected in proxies:c.create_rectangle(x-5,y-5,x+5,y+5,outline=ACCENT if selected else '#9b88ae',width=2 if selected else 1,tags=(f'ref:{i}',))
        self.render_note.set(f'{len(self.refs)} objects · {len(proxies)} marker proxies · {self.skipped} skipped source records · '+('OpenGL · '+self.render_mode if rendered else 'Software · '+('Solid (Shaded needs OpenGL)' if self.render_mode=='Shaded' else self.render_mode))+(' · texture budget reached' if self.texture_limited and self.render_mode=='Shaded' else '')+(' · loading assets…' if pending or self.load_job is not None else ''))
        if self.load_job is not None and self.mesh_poll is None:self.mesh_poll=self.after(100,self.poll_mesh)
    def destroy(self):
        self.closed=True;self.pause();self.release_render_cache()
        if self.loader is not None:self.loader.shutdown(wait=False,cancel_futures=True)
        self.load_job=None;self.local_meshes.clear();self.gpu_scene=[];self.refs=[];self.terrain=None
        self.load_library=None;self.texture_sources.clear();self.photo=None;super().destroy()
