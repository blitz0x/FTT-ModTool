"""Transient placement candidates and visual-only ghost rendering."""
import math
from mesh_view import world_vertices,projected_faces
BLUE='#82c5f4'; GREEN='#81d6a8'; RED='#f28c87'

def transform(o,z):
    return (o['x'],o['y'],z,o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0))

def ghost_gl(renderer,mesh,o,z):
    if mesh and mesh.faces:renderer.draw(mesh,transform(o,z),ghost=True);return True
    return False

def ghost_overlay(canvas,cam,mesh,o,z,color=BLUE,software=False):
    """Screen-space outline, plus stippled model when no GL is available."""
    x,y=cam.project(o['x'],o['y'],z)[:2]
    if mesh and mesh.vertices:
        if software and len(mesh.faces)<=5000:
            faces=projected_faces(mesh,world_vertices(mesh,o,z),cam,5000)
            for _,tri,_ in sorted(faces,key=lambda p:p[0],reverse=True):
                canvas.create_polygon(*[v for p in tri for v in p[:2]],fill=color,stipple='gray50',outline='',tags='placement_ghost')
        from itertools import product
        from ftt.construction.construction import rotate_vertex
        points=[cam.project(o['x']+a,o['y']+b,z+c)[:2] for a,b,c in (rotate_vertex(tuple(k*o['scale'] for k in p),o.get('angle_x',0),o.get('angle_y',0),o['angle']) for p in product(*mesh.bounds))]
        # Twelve edges of the transformed local bounding box; no model copies.
        for i,p in enumerate(points):
            for bit in (1,2,4):
                j=i^bit
                if j>i:canvas.create_line(*p,*points[j],fill=color,dash=(3,3),tags='placement_ghost')
    else:
        canvas.create_rectangle(x-10,y-10,x+10,y+10,outline=color,dash=(3,3),tags='placement_ghost')
        canvas.create_text(x+14,y-12,anchor='sw',text='Model unavailable / loading',fill=color,tags='placement_ghost')
    canvas.create_text(x+12,y+12,anchor='nw',fill=color,text=ghost_label(o),tags='placement_ghost')

def ghost_label(o):
    return f"Place • X {o.get('angle_x',0):g}° Y {o.get('angle_y',0):g}° Z {o['angle']:g}°"

def rotation_delta(event,step=0):
    """Shared placement R / Shift+R rotation; do not intercept modified shortcuts."""
    from hotkeys import shortcut_modified
    if event.keysym.lower()!='r' or shortcut_modified(event.state,allow_shift=True):return None
    try:step=float(step)
    except (ValueError,TypeError):step=0
    if not math.isfinite(step) or step<=0:step=15
    return (-1 if event.state&1 else 1)*step

def scrub_value(key,start,delta,state,extent,*,unbounded=False):
    """Unity-style horizontal scrubbing in game units, degrees or scale."""
    rate=.01 if key=='scale' else .5 if key.startswith('angle') else 2.
    if state&1:rate*=.1
    if state&4:rate*=10
    value=start+delta*rate
    if key in ('x','y'):return value if unbounded else max(0,min(extent-.01,value))
    if key=='offset':return max(-100000,min(100000,value))
    if key=='scale':return max(.01,min(10,value))
    return value%360


def reset_rotation(editor):
    editor.placement_angle=0.
    editor.placement_tilt=(0.,0.)


def rotate_preview(editor,delta,axis):
    # Reference groups intentionally retain rigid upright arrangement rotation.
    if getattr(editor,'reference_group',None):axis='Z'
    if axis=='Z':
        editor.placement_angle=(editor.placement_angle+delta)%360
        if getattr(editor,'reference_group',None) and getattr(editor,'reference_prefab',None):editor.prefab_angle.set(str(editor.placement_angle))
    else:
        tilt=list(getattr(editor,'placement_tilt',(0.,0.)))
        i='XY'.index(axis);tilt[i]=(tilt[i]+delta)%360;editor.placement_tilt=tuple(tilt)


def preview_shape(editor,base):
    from reference_scene import placement_shape
    shape=placement_shape(editor,base)
    for key,delta in zip(('angle_x','angle_y'),getattr(editor,'placement_tilt',(0.,0.))):
        if delta:shape[key]=(shape.get(key,0.)+delta)%360
    return shape


def rotation_label(editor,base=None):
    shape=preview_shape(editor,base)
    return f"X {shape.get('angle_x',0):g}°  Y {shape.get('angle_y',0):g}°  Z {editor.placement_angle:g}°"


def exterior_snap(world,obj,x,y,bounds_for,grid,edge,axis_lock=None,*,absolute_z=None):
    """Use absolute Z for modular edge checks, retain terrain-relative storage.

    No NIF loading on pointer motion. Grid fallback is bounded by this world.
    """
    from ftt.construction.interior_snap import snap_position
    limit=world.size*4096-1e-4
    def clamp(v,axis=0):return max(0.,min(world.extent[axis]-1e-4,v))
    x,y=clamp(x),clamp(y,1)
    if not edge:
        from ftt.construction.construction import snapped
        return tuple(clamp(snapped(v,grid),i) if axis_lock in (None,i) else v for i,v in enumerate((x,y)))+(None,)
    source=dict(obj,offset=world.height(x,y)+obj['offset'] if absolute_z is None else absolute_z)
    neighbors=tuple(dict(o,offset=world.height(o['x'],o['y'])+o['offset']) for o in world.objects if o['slot']!=obj.get('slot') and bounds_for(o['base']) is not None)
    px,py,target=snap_position(source,x,y,neighbors,bounds_for,grid,edge,axis_lock,unbounded=True,extent=max(world.extent))
    return clamp(px),clamp(py,1),target
