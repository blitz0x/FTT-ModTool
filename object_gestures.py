"""Pure GECK-style single-reference transform calculations (absolute Z)."""
import math
from ftt.construction.construction import snapped
from mesh_view import axis_delta
from vanilla_interior import plane_position

FIELDS=('x','y','offset')
ANGLES=('angle_x','angle_y','angle')

def gesture_mode(kind,held,alt=False):
    return (next((a for a in 'xyz' if a in held),None),kind=='move' and 's' in held,bool(alt))

def transform_values(camera,old,dx,dy,kind,mode,grid=0,angle=0,max_scale=10):
    axis,scale,alt=mode
    if alt:grid=angle=0
    if kind=='rotate':
        field=ANGLES['xyz'.index(axis or 'z')]
        return {field:(old.get(field,0)+snapped(dx*.7,angle))%360}
    if scale:
        return {'scale':max(.01,min(max_scale,old['scale']*math.exp(max(-8,min(8,(dx-dy)/100)))))}
    center=tuple(old[k] for k in FIELDS)
    if axis:
        i='xyz'.index(axis);p=list(center);p[i]+=128
        a=camera.project(*center);b=camera.project(*p);vec=((b[0]-a[0])/128,(b[1]-a[1])/128)
        if math.hypot(*vec)<1e-8:return {}
        return {FIELDS[i]:snapped(center[i]+axis_delta(vec,dx,dy),grid)}
    sx,sy,_=camera.project(*center)
    try:a=plane_position(camera,sx,sy,center[2]);b=plane_position(camera,sx+dx,sy+dy,center[2])
    except ValueError:return {}
    if a is None or b is None:return {}
    return {k:snapped(center[i]+b[i]-a[i],grid) for i,k in enumerate(FIELDS[:2])}


def absolute_group_values(originals,anchor,values):
    """Rigid group transform around an absolute-coordinate pivot (no terrain)."""
    from ftt.construction.construction import composed_angles,rotate_vertex
    center=tuple(anchor[k] for k in FIELDS)
    delta=tuple(values.get(k,anchor[k])-anchor[k] for k in FIELDS)
    rotation=tuple(values.get(k,anchor.get(k,0))-anchor.get(k,0) for k in ANGLES)
    factor=values.get('scale',anchor['scale'])/anchor['scale']
    result=[]
    for o in originals:
        relative=rotate_vertex(tuple((o[k]-c)*factor for k,c in zip(FIELDS,center)),*rotation)
        n=dict(o,**{k:c+d+r for k,c,d,r in zip(FIELDS,center,delta,relative)},scale=o['scale']*factor)
        if any(rotation):n.update(zip(ANGLES,composed_angles(tuple(o.get(k,0) for k in ANGLES),rotation)))
        result.append(n)
    return result
