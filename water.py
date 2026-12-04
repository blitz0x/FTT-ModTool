"""Persistent exterior-cell water. Heights are absolute game Z units."""
import math
CELL=4096

def cell_key(x,y):return f'{x},{y}'

def validate_water(world):
    if not isinstance(world.water,dict):raise ValueError('Invalid water cell map')
    for key,entry in world.water.items():
        try:
            x,y=map(int,key.split(','))
            if key!=cell_key(x,y) or not (0<=x<world.size and 0<=y<world.height_cells):raise ValueError()
            if set(entry)!= {'height','type'}:raise ValueError()
            h,t=entry['height'],entry['type']
            if type(h) not in (float,int) or not math.isfinite(h) or not -100000<=h<=100000 or type(t) is not int or not 0<=t<=0xffffffff:raise ValueError()
        except (AttributeError,TypeError,ValueError):raise ValueError(f'Invalid water cell: {key}') from None
    return {v['type'] for v in world.water.values() if v['type']}

def point_cell(world,p):
    if p is None:return None
    x,y=map(lambda v:int(math.floor(v/CELL)),p)
    return (x,y) if 0<=x<world.size and 0<=y<world.height_cells else None

def stroke_cells(world,start,end,radius=0):
    """Interpolate fast pointer motion so no cells are skipped."""
    a=point_cell(world,start);b=point_cell(world,end)
    if a is None or b is None:return set()
    dx,dy=b[0]-a[0],b[1]-a[1];n=max(1,abs(dx),abs(dy));out=set()
    for i in range(n+1):
        x,y=round(a[0]+dx*i/n),round(a[1]+dy*i/n)
        for yy in range(max(0,y-radius),min(world.height_cells,y+radius+1)):
            for xx in range(max(0,x-radius),min(world.size,x+radius+1)):out.add((xx,yy))
    return out

def set_cells(world,cells,entry):
    changed=False
    for x,y in sorted(cells):
        key=cell_key(x,y)
        if entry is None:
            if key in world.water:del world.water[key];changed=True
        elif world.water.get(key)!=entry:world.water[key]=dict(entry);changed=True
    return changed

def water_mesh(world):
    """Cache one plane mesh; terrain depth testing reveals the submerged parts."""
    from meshes import Mesh
    vertices=[];faces=[]
    for key,data in sorted(world.water.items()):
        x,y=map(int,key.split(','));x*=CELL;y*=CELL;h=data['height'];i=len(vertices)
        vertices.extend(((x,y,h),(x+CELL,y,h),(x+CELL,y+CELL,h),(x,y+CELL,h)))
        faces.extend(((i,i+1,i+2),(i,i+2,i+3)))
    m=Mesh(vertices,faces);m.colors=[(.18,.48,.66)]*len(vertices);m.unlit=True
    return m

def wet_polygons(world,step=4):
    """Approximate shoreline in the map/software views by clipping sampled land triangles."""
    for key,data in world.water.items():
        cx,cy=map(int,key.split(','));h=data['height'];sx,sy=cx*32,cy*32
        region=[row[sx:sx+33] for row in world.heights[sy:sy+33]]
        if min(map(min,region))*8>=h:continue
        if max(map(max,region))*8<h:
            yield [(x*128,y*128,h) for x,y in ((sx,sy),(sx+32,sy),(sx+32,sy+32),(sx,sy+32))];continue
        for y in range(sy,sy+32,step):
            for x in range(sx,sx+32,step):
                points=[(i*128,j*128,world.heights[j][i]*8) for i,j in ((x,y),(x+step,y),(x+step,y+step),(x,y+step))]
                for tri in ((0,1,2),(0,2,3)):
                    poly=[]
                    for i,j in zip(tri,tri[1:]+tri[:1]):
                        a,b=points[i],points[j];inside=a[2]<h;next_inside=b[2]<h
                        if inside:poly.append((a[0],a[1],h))
                        if inside!=next_inside:
                            t=(h-a[2])/(b[2]-a[2]);poly.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1]),h))
                    if len(poly)>=3:yield poly
