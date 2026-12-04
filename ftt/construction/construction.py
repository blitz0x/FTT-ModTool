"""Object construction helpers. Angles in degrees, clockwise in game Z-up space."""
from world_capacity import MAX_EXTERIOR_OBJECTS
import math

AXES={'X':'angle_x','Y':'angle_y','Z':'angle'}

def snapped(value,step):
    return math.copysign(math.floor(abs(value)/step+.5)*step,value) if step else value

def rotate_vertex(v, x=0., y=0., z=0.):
    a,b,c=v
    cx,sx=math.cos(math.radians(x)),math.sin(math.radians(x))
    cy,sy=math.cos(math.radians(y)),math.sin(math.radians(y))
    cz,sz=math.cos(math.radians(z)),math.sin(math.radians(z))
    b,c=b*cx+c*sx,-b*sx+c*cx
    a,c=a*cy-c*sy,a*sy+c*cy
    return a*cz+b*sz,-a*sz+b*cz,c

def copies(world, original, count, dx,dy,dz, turn=0., follow_ground=True):
    """Build an entire linear array without mutating the project on error."""
    if type(count) is not int or not 1<=count<MAX_EXTERIOR_OBJECTS:raise ValueError(f'Copies must be 1–{MAX_EXTERIOR_OBJECTS-1}')
    if not all(map(math.isfinite,(dx,dy,dz,turn))):raise ValueError('Array values must be finite')
    used={o['slot'] for o in world.objects};slots=[i for i in range(MAX_EXTERIOR_OBJECTS) if i not in used]
    if count>len(slots):raise ValueError('Not enough free object slots')
    limit=world.size*4096; result=[]; start_z=world.height(original['x'],original['y'])+original['offset']
    for i in range(1,count+1):
        x=original['x']+i*dx;y=original['y']+i*dy
        if not (0<=x<limit and 0<=y<world.extent[1]):raise ValueError(f'Copy {i} would be outside the world')
        off=original['offset']+i*dz if follow_ground else start_z+i*dz-world.height(x,y)
        if not math.isfinite(off) or abs(off)>1000000:raise ValueError(f'Copy {i} exceeds elevation limits')
        new=dict(original,slot=slots[i-1],x=x,y=y,offset=off,angle=(original['angle']+i*turn)%360);new.pop('script_uid',None);new.pop('original_home_link',None);result.append(new)
    return result


def pivot(world, objects):
    points=[(o['x'],o['y'],world.height(o['x'],o['y'])+o['offset']) for o in objects]
    return tuple(sum(axis)/len(points) for axis in zip(*points))


def composed_angles(old, rotation):
    """Compose world-axis rotation with existing clockwise Rz Ry Rx orientation."""
    a,b,c=[rotate_vertex(rotate_vertex(v,*old),*rotation) for v in ((1,0,0),(0,1,0),(0,0,1))]
    y=math.asin(max(-1,min(1,a[2])))
    if abs(math.cos(y))>1e-8:
        x=math.atan2(-b[2],c[2]);z=math.atan2(-a[1],a[0])
    else:
        x=0.;z=math.atan2(b[0],b[1])
    return tuple(math.degrees(v)%360 for v in (x,y,z))


def transform_group(world, originals, center, translation=(0,0,0), rotation=(0,0,0), factor=1., follow_ground=False):
    """Return transformed copies atomically, preserving rigid offsets by default."""
    if not all(map(math.isfinite,(*center,*translation,*rotation,factor))) or factor<=0:
        raise ValueError('Invalid group transform')
    result=[];limit=world.size*4096
    for o in originals:
        pos=(o['x'],o['y'],world.height(o['x'],o['y'])+o['offset'])
        relative=rotate_vertex(tuple((v-c)*factor for v,c in zip(pos,center)),*rotation)
        x,y,z=(c+r+d for c,r,d in zip(center,relative,translation));scale=o['scale']*factor
        off=o['offset']+translation[2] if follow_ground else z-world.height(x,y)
        if not (0<=x<limit and 0<=y<world.extent[1] and .01<=scale<=10 and abs(off)<=1000000):
            raise ValueError('Group transform would exceed world, elevation or scale limits')
        new=dict(o,x=x,y=y,offset=off,scale=scale)
        if any(rotation):
            ax,ay,az=composed_angles((o.get('angle_x',0),o.get('angle_y',0),o['angle']),rotation)
            new.update(angle_x=ax,angle_y=ay,angle=az)
        result.append(new)
    return result


def group_copies(world, originals, count, dx,dy,dz,turn=0.,follow_ground=True):
    if type(count) is not int or not 1<=count<MAX_EXTERIOR_OBJECTS:raise ValueError(f'Copies must be 1–{MAX_EXTERIOR_OBJECTS-1}')
    if not all(map(math.isfinite,(dx,dy,dz,turn))):raise ValueError('Array values must be finite')
    used={o['slot'] for o in world.objects};slots=[i for i in range(MAX_EXTERIOR_OBJECTS) if i not in used]
    if count*len(originals)>len(slots):raise ValueError('Not enough free object slots')
    center=pivot(world,originals);result=[]
    for n in range(1,count+1):
        batch=transform_group(world,originals,center,(n*dx,n*dy,n*dz),(0,0,n*turn),follow_ground=follow_ground)
        for o in batch:
            o['slot']=slots[len(result)];o.pop('script_uid',None);o.pop('original_home_link',None);result.append(o)
    return result
