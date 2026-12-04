"""Local LAND brush operations, valid for dense and paged height grids.

Heights are stored in 8-game-unit steps, vertices are spaced 128 units.
Brush targets are evaluated against pre-dab heights; applying them clamps
against current neighbors to preserve the native signed LAND deltas.
"""
import math

SCULPT_TOOLS = ('Raise','Lower','Flatten','Smooth','Erosion','Noise','Ramp','Terrace')
ADVANCED_TOOLS = SCULPT_TOOLS[4:]
BRUSH_TOOLS = SCULPT_TOOLS + ('Paint','Erase')


def _noise(i,j,seed):
    # Stable coordinate-based noise, independent of Python hash randomization.
    n=(i*374761393+j*668265263+seed*1442695041)&0xffffffff
    n=((n^(n>>13))*1274126177)&0xffffffff
    return ((n^(n>>16))/0xffffffff)*2-1


def dab(world, point, tool, radius, power, *, anchor=None, heading=0,
        grade=10, terrace=128, remember=None, changed_bounds=None):
    """Apply a local dab. Ramp heading is clockwise from north (+Y)."""
    if tool not in SCULPT_TOOLS:raise ValueError('Unknown terrain sculpt tool')
    if not all(math.isfinite(v) for v in (*point,radius,power,heading,grade,terrace)):
        raise ValueError('Brush settings must be finite')
    radius=max(1,min(64,int(radius)));power=max(1,min(20,int(power)))
    if not -100<=grade<=100 or not 8<=terrace<=4096:
        raise ValueError('Ramp grade must be −100 to 100%; terrace step must be 8–4096 units')
    x,y=(v/128 for v in point);h=world.heights;n=world.n;ny=world.ny
    # Avoid constructing and indexing a TerrainRow proxy for each paged vertex.
    from paged_terrain import PagedTerrain
    if isinstance(h,PagedTerrain):
        get=h.get; put=h.set
    else:
        def get(i,j):return h[j][i]
        def put(i,j,value):h[j][i]=value
    ax,ay,az=anchor if anchor is not None else (*point,round(world.height(*point)/8))
    angle=math.radians(heading%360);east,north=math.sin(angle),math.cos(angle)
    step=max(1,round(terrace/8));strength=min(1,power/10)
    changes=[]
    for j in range(max(0,math.floor(y-radius)),min(ny,math.ceil(y+radius)+1)):
        for i in range(max(0,math.floor(x-radius)),min(n,math.ceil(x+radius)+1)):
            a=max(0,1-math.hypot(i-x,j-y)/radius)
            if not a:continue
            old=get(i,j)
            if tool=='Smooth':
                neighbors=[get(ii,jj) for jj in range(max(0,j-1),min(ny,j+2)) for ii in range(max(0,i-1),min(n,i+2))]
                delta=round((sum(neighbors)/len(neighbors)-old)*a*strength)
            elif tool=='Flatten':delta=round((az-old)*a*strength)
            elif tool=='Ramp':
                target=az+((i*128-ax)*east+(j*128-ay)*north)*grade/800
                delta=round((target-old)*a*strength)
            elif tool=='Terrace':
                delta=round((round(old/step)*step-old)*a*strength)
            elif tool=='Noise':delta=round(_noise(i,j,world.seed)*a*power)
            elif tool=='Erosion':
                # Thermal weathering approximation: relax steep slopes, but
                # leave gentle ones alone. This is not hydraulic simulation.
                flow=0.
                for ii,jj in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
                    if 0<=ii<n and 0<=jj<ny:
                        diff=get(ii,jj)-old
                        flow+=math.copysign(max(0,abs(diff)-8),diff)
                delta=round(flow*.125*a*strength)
            else:delta=round(a*power)*(1 if tool=='Raise' else -1)
            if delta:changes.append((i,j,delta))
    count=0
    for i,j,delta in changes:
        low,high=-100000,100000
        for ii,jj in ((i-1,j),(i,j-1),(i+1,j),(i,j+1)):
            if 0<=ii<n and 0<=jj<ny:
                v=get(ii,jj);low=max(low,v-127);high=min(high,v+127)
        old=get(i,j)
        if low<=high:
            value=max(low,min(high,old+delta))
            if value!=old:
                if remember:remember((j,i),old)
                put(i,j,value);count+=1
                if changed_bounds is not None:
                    if not changed_bounds:changed_bounds.extend((value,value))
                    else:changed_bounds[0]=min(changed_bounds[0],value);changed_bounds[1]=max(changed_bounds[1],value)
    return count
