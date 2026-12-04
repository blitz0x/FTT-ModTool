"""World-space bounds, numeric pivots and atomic rectangular/radial arrays.
Only positive uniform scale is supported by REFR; reflection is positions-only.
"""
from interiors import extent
from world_capacity import MAX_EXTERIOR_OBJECTS
import math
from itertools import product
from copy import deepcopy
from ftt.construction.construction import rotate_vertex, composed_angles

PIVOTS=('Selection center','Primary origin','Bounds center','Custom XYZ')


def relative_bounds(item, bounds):
    """Conservative world-axis extents of the rotated local mesh bounding box."""
    if bounds is None:raise ValueError('Mesh bounds unavailable. Load the selected models and retry.')
    verts=[rotate_vertex(tuple(v*item['scale'] for v in p),item.get('angle_x',0),item.get('angle_y',0),item['angle']) for p in product(*bounds)]
    return tuple((min(a),max(a)) for a in zip(*verts))


def world_boxes(items, positions, bounds):
    return [tuple((v+lo,v+hi) for v,(lo,hi) in zip(p,relative_bounds(o,bounds(o['base'])))) for o,p in zip(items,positions)]


def envelope(boxes):
    return tuple((min(b[i][0] for b in boxes),max(b[i][1] for b in boxes)) for i in range(3))


def pivot_point(positions, mode='Selection center', primary=0, custom=(0,0,0), boxes=None):
    if mode=='Selection center':p=tuple(sum(a)/len(positions) for a in zip(*positions))
    elif mode=='Primary origin':p=positions[primary]
    elif mode=='Bounds center':
        if boxes is None:raise ValueError('Mesh bounds are required for this pivot.')
        p=tuple((a+b)/2 for a,b in envelope(boxes))
    elif mode=='Custom XYZ':p=tuple(custom)
    else:raise ValueError('Unknown pivot.')
    if len(p)!=3 or not all(math.isfinite(v) for v in p):raise ValueError('Enter finite XYZ pivot coordinates.')
    return p


def closest_boxes(a,b):
    """Closest points on axis-aligned bounding volumes (not on triangles)."""
    p=[];q=[]
    for (lo,hi),(l,h) in zip(a,b):
        if hi<l:p.append(hi);q.append(l)
        elif h<lo:p.append(lo);q.append(h)
        else:p.append((max(lo,l)+min(hi,h))/2);q.append(p[-1])
    return tuple(p),tuple(q)


def bounds_coordinates(positions, boxes, axis, operation, target, primary):
    coords=[list(p) for p in positions];a=axis;intervals=[b[a] for b in boxes]
    if operation=='align':
        def anchor(b):return {'Minimum':b[0],'Center':sum(b)/2,'Maximum':b[1],'Primary':sum(b)/2}[target]
        value=anchor(intervals[primary]) if target=='Primary' else anchor((min(b[0] for b in intervals),max(b[1] for b in intervals)))
        for p,b in zip(coords,intervals):p[a]+=value-anchor(b)
    else:
        order=sorted(range(len(intervals)),key=lambda i:sum(intervals[i])/2)
        # Preserve first and last objects; negative spacing is explicit overlap.
        first,last=intervals[order[0]],intervals[order[-1]]
        gap=(last[0]-first[1]-sum(intervals[i][1]-intervals[i][0] for i in order[1:-1]))/(len(order)-1)
        cursor=first[1]+gap
        for i in order[1:-1]:
            lo,hi=intervals[i];coords[i][a]+=cursor-lo;cursor+=hi-lo+gap
    return coords


def array_steps(mode, counts=(2,2,1), spacing=(128,128,128), total=8, sweep=360., axis='Z'):
    if axis not in ('X','Y','Z'):raise ValueError('Invalid radial axis.')
    if mode=='Rectangular':
        if len(counts)!=3 or any(type(n) is not int or not 1<=n<=4096 for n in counts) or not 2<=math.prod(counts)<=4096:raise ValueError('Grid must contain 2–4096 instances, including the original.')
        if len(spacing)!=3 or not all(math.isfinite(v) for v in spacing):raise ValueError('Enter finite grid spacing.')
        if any(n>1 and d==0 for n,d in zip(counts,spacing)):raise ValueError('Use nonzero spacing for repeated axes.')
        return [(tuple(i*d for i,d in zip(idx,spacing)),(0,0,0)) for idx in product(*(range(n) for n in counts)) if any(idx)]
    if mode!='Radial' or type(total) is not int or not 2<=total<=4096 or not math.isfinite(sweep) or not 0<abs(sweep)<=360:raise ValueError('Radial array needs 2–4096 instances and a nonzero sweep up to 360°.')
    step=sweep/(total if abs(sweep)==360 else total-1);a='XYZ'.index(axis)
    return [((0,0,0),tuple(step*i if j==a else 0 for j in range(3))) for i in range(1,total)]


def array_candidates(items, positions, center, steps, height=None, rotate_objects=True):
    out=[]
    for delta,rotation in steps:
        for o,p in zip(items,positions):
            r=rotate_vertex(tuple(v-c for v,c in zip(p,center)),*rotation)
            x,y,z=(c+v+d for c,v,d in zip(center,r,delta))
            n={k:o.get(k,0) for k in ('base','angle','angle_x','angle_y','scale')}
            n.update(x=x,y=y,offset=z-(height(x,y) if height else 0))
            if rotate_objects and any(rotation):n['angle_x'],n['angle_y'],n['angle']=composed_angles((o.get('angle_x',0),o.get('angle_y',0),o['angle']),rotation)
            out.append(n)
    return out


def create_array(editor,mode,*,pivot='Selection center',custom=(0,0,0),rotate_objects=True,**options):
    from ftt.construction.construction_tools import kind,editable,points,primary_index,mesh_bounds,terrain_height
    from original_scenery import allowed_base,position,allocate,LIMIT,commit_area,KEYS
    from interiors import EXTENT,MAX_OBJECTS
    if not editable(editor):raise ValueError('Select editable objects and finish the active edit first.')
    k=kind(editor);app=editor if k=='exterior' else editor.app;items=editor.selected_items();height=terrain_height(app) if k=='exterior' else None
    positions=points(items,height);steps=array_steps(mode,**options)
    if k=='original':start=int(allocate(app.world));capacity=min(4096,LIMIT-start)
    else:
        objects=app.world.objects if k=='exterior' else editor.cell()['objects'];used={o['slot'] for o in objects};free=[i for i in range(MAX_EXTERIOR_OBJECTS if k=='exterior' else MAX_OBJECTS) if i not in used];capacity=len(free)
    if len(steps)*len(items)>capacity:raise ValueError('Not enough free object slots for the entire array.')
    boxes=world_boxes(items,positions,lambda b:mesh_bounds(editor,b)) if pivot=='Bounds center' and mode=='Radial' else None
    center=pivot_point(positions,pivot,primary_index(editor,items),custom,boxes) if mode=='Radial' else (0,0,0)
    if mode=='Radial':
        a='XYZ'.index(options.get('axis','Z'))
        if all(math.hypot(*(p[i]-center[i] for i in range(3) if i!=a))<1e-7 for p in positions):raise ValueError('Choose a pivot away from the rotation axis of the selected origins.')
    new=array_candidates(items,positions,center,steps,height,rotate_objects)
    label=mode+' array'
    for n in new:
        if not all(math.isfinite(n[f]) for f in KEYS):raise ValueError('Array exceeds numeric limits.')
        if k=='original':
            if not allowed_base(app.game_master,n['base']) or not all(abs(n[f])<1e8 for f in KEYS) or not .01<=n['scale']<=100:raise ValueError('An asset cannot be duplicated safely.')
            position(app.game_master,editor.cell_id,n);n['disabled']=False
        else:
            limit=app.world.size*4096 if k=='exterior' else extent(editor.cell())
            if not (0<=n['x']<limit and 0<=n['y']<(app.world.extent[1] if k=='exterior' else limit) and abs(n['offset'])<=(1000000 if k=='exterior' else 100000) and .01<=n['scale']<=10):raise ValueError('Array exceeds location, elevation or scale limits.')
    if k=='original':
        table=deepcopy(editor.area().get('objects',{}));table.update({str(start+i):o for i,o in enumerate(new)})
        if not commit_area(app,editor.cell_id,label,objects=table,next_object=start+len(new)):return False
        editor.sync_from_project();editor.select_many(-start-i for i in range(len(new)));editor.note.set(f'Created {len(new)} copies');return True
    for o,s in zip(new,free):o['slot']=s
    if k=='interior':
        def update():objects.extend(new);editor.select_many(o['slot'] for o in new)
        if not editor.commit(label,update):return False
        editor.info.set(f'Created {len(new)} copies');return True
    app.snapshot_scene(label);start=len(objects);objects.extend(new);app.select_many(range(start,len(objects)));app.finish_edit();app.refresh_objects();app.request_redraw();app.status.set(f'Created {len(new)} copies');return True
