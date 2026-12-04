"""Shared precision construction: absolute object origins, atomic candidate edits."""
from interiors import extent
import math
from copy import deepcopy
from ftt.construction.construction import rotate_vertex, composed_angles

AXES = ('X', 'Y', 'Z')
FIELDS = ('x','y','offset','angle','angle_x','angle_y','scale')


def points(items, height=None):
    return [(o['x'], o['y'], o['offset'] + (height(o['x'],o['y']) if height else 0)) for o in items]


def dimensions(positions):
    if not positions: return (0,0,0)
    return tuple(max(a)-min(a) for a in zip(*positions))


def candidates(items, operation, *, axis='X', target='Center', primary=0, translation=(0,0,0), rotation=(0,0,0), factor=1., height=None, bounds=None, pivot='Selection center', custom=(0,0,0), use_bounds=False):
    """No mutation. Distribution keeps endpoints; all axes use world coordinates."""
    if not items: raise ValueError('Select at least one object.')
    if operation in ('align','distribute') and len(items)<(2 if operation=='align' else 3):
        raise ValueError('Select at least '+('two' if operation=='align' else 'three')+' objects.')
    if operation not in ('align','distribute','group','reset_rotation','reset_scale','reset_both','mirror'):
        raise ValueError('Unknown construction operation.')
    if axis not in AXES or target not in ('Minimum','Center','Maximum','Primary'):
        raise ValueError('Invalid alignment options.')
    if not all(math.isfinite(v) for v in (*translation,*rotation,factor)) or factor<=0:
        raise ValueError('Use finite values and a positive scale multiplier.')
    pos=points(items,height); out=[dict(o) for o in items]; coords=[list(p) for p in pos]; a=AXES.index(axis)
    from ftt.construction.advanced_construction import world_boxes, bounds_coordinates, pivot_point
    boxes=world_boxes(items,pos,bounds or (lambda b:None)) if (use_bounds and operation in ('align','distribute')) or (pivot=='Bounds center' and operation in ('group','mirror')) else None
    if use_bounds and operation in ('align','distribute'):
        coords=bounds_coordinates(pos,boxes,a,operation,target,primary)
    elif operation=='align':
        low=min(p[a] for p in pos);high=max(p[a] for p in pos)
        value={'Minimum':low,'Center':(low+high)/2,'Maximum':high,'Primary':pos[primary][a]}[target]
        for p in coords:p[a]=value
    elif operation=='distribute':
        order=sorted(range(len(pos)),key=lambda i:pos[i][a]);low=pos[order[0]][a];high=pos[order[-1]][a]
        for n,i in enumerate(order):coords[i][a]=low+(high-low)*n/(len(order)-1)
    elif operation=='group':
        if not any(translation) and not any(rotation) and factor==1:return out
        center=pivot_point(pos,pivot,primary,custom,boxes)
        for i,(p,o) in enumerate(zip(pos,out)):
            r=rotate_vertex(tuple((v-c)*factor for v,c in zip(p,center)),*rotation)
            coords[i]=[c+v+t for c,v,t in zip(center,r,translation)]
            o['scale']*=factor
            if any(rotation):
                o['angle_x'],o['angle_y'],o['angle']=composed_angles((o.get('angle_x',0),o.get('angle_y',0),o['angle']),rotation)
    elif operation=='mirror':
        center=pivot_point(pos,pivot,primary,custom,boxes)
        for p in coords:p[a]=2*center[a]-p[a]
    else:
        for o in out:
            if operation in ('reset_rotation','reset_both'):o.update(angle=0.,angle_x=0.,angle_y=0.)
            if operation in ('reset_scale','reset_both'):o['scale']=1.
        return out
    for o,p,old in zip(out,coords,pos):
        if p==list(old):continue
        x,y,z=p
        if not all(math.isfinite(v) for v in p):raise ValueError('Transform exceeds numeric limits.')
        o.update(x=x,y=y,offset=z-(height(x,y) if height else 0))
    return out


def kind(editor):
    return 'original' if getattr(editor,'assembly_original',False) else 'interior' if hasattr(editor,'assembly_original') else 'exterior'


def editable(editor):
    k=kind(editor)
    if k=='original':return editor.editable_selection() and not editor.busy() and not editor.fields_dirty
    if k=='interior':return bool(editor.selected_items()) and not editor.drag
    return bool(editor.selected_items()) and not editor.stroke and not editor.generated_object() and not editor.history_pending


def primary_index(editor,items):
    k=kind(editor);primary=editor.world.objects[editor.selected] if k=='exterior' else editor.obj() if k=='interior' else editor.target()
    key='ref' if k=='original' else 'slot'
    return next((i for i,o in enumerate(items) if primary and o[key]==primary[key]),0)


def terrain_height(app):
    def height(x,y):
        if not (0<=x<app.world.size*4096 and 0<=y<app.world.height_cells*4096):raise ValueError('Keep objects inside the world.')
        return app.world.height(x,y)
    return height


def mesh_bounds(editor,base):
    k=kind(editor);app=editor if k=='exterior' else editor.app
    mesh=(getattr(editor,'local_meshes',{}).get(base) if k=='original' else None) or app.mesh_cache.get(base,(None,''))[0]
    if mesh is None:mesh=app.mesh_for(base,True)
    return mesh.bounds if mesh and mesh.vertices else None


def apply(editor, operation, **kwargs):
    """Commit through the relevant history/validation adapter, never mutate source masters."""
    k=kind(editor); app=editor if k=='exterior' else editor.app
    if not editable(editor):raise ValueError('Select editable objects and finish the active edit first.')
    items=editor.selected_items()
    new=candidates(items,operation,primary=primary_index(editor,items),height=terrain_height(app) if k=='exterior' else None,bounds=lambda b:mesh_bounds(editor,b),**kwargs)
    if all(all(o.get(f,0)==n.get(f,0) for f in FIELDS) for o,n in zip(items,new)):return False
    label={'align':'Align objects','distribute':'Distribute objects','group':'Precision group transform','reset_rotation':'Reset rotation','reset_scale':'Reset scale','reset_both':'Reset rotation and scale','mirror':'Reflect object positions'}[operation]
    if k=='original':
        from original_scenery import position,commit_area
        objects=deepcopy(editor.area().get('objects',{}));overrides=deepcopy(editor.area().get('overrides',{}))
        for o in new:
            data={f:o.get(f,0) for f in FIELDS};data['disabled']=o.get('disabled',False);position(app.game_master,editor.cell_id,data)
            if o['ref']<0:objects[str(-o['ref'])]=dict(data,base=o['base'])
            else:
                old=editor.originals[o['ref']];key=str(o['ref'])
                if all(abs(old.get(f,0)-data[f])<1e-5 for f in FIELDS) and old.get('disabled',False)==data['disabled']:overrides.pop(key,None)
                else:overrides[key]=data
        keys=editor.selection_keys();selected=editor.selected
        if not commit_area(app,editor.cell_id,label,objects,overrides):return False
        editor.sync_from_project();editor.select_many(keys,selected);editor.note.set(label);return True
    limit=app.world.size*4096 if k=='exterior' else extent(editor.cell())
    for o in new:
        if not all(math.isfinite(o.get(f,0)) for f in FIELDS) or not (0<=o['x']<limit and 0<=o['y']<(app.world.extent[1] if k=='exterior' else limit) and .01<=o['scale']<=10 and abs(o['offset'])<=(1000000 if k=='exterior' else 100000)):
            raise ValueError('Transform would exceed location, elevation or scale limits.')
    def update():
        for o,n in zip(items,new):o.update(n)
    if k=='interior':
        def checked():
            update();app.validate_door_transforms()
        return editor.commit(label,checked)
    previous=[dict(o) for o in items];app.snapshot_scene(label)
    try:update();app.validate_door_transforms()
    except (ValueError,TypeError,KeyError):
        for o,old in zip(items,previous):o.clear();o.update(old)
        app.history_pending=None;raise
    app.finish_edit();app.refresh_objects();app.request_redraw();app.status.set(label);return True
