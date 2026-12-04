"""Sparse vertex material weights and Fallout LAND alpha layer encoding.
All shared cell/quadrant edges use the same world-space vertices.
"""
import math, struct, zlib

MAX_LAYERS = 6  # conservative global budget for this first editor


def validate_paint(world):
    p=world.paint
    if not isinstance(p,dict):raise ValueError('Invalid landscape paint data')
    ids=set()
    for k,weights in p.items():
        if not isinstance(k,str) or not k.isdigit() or str(int(k))!=k or not 0<=int(k)<world.n*world.ny:raise ValueError('Invalid painted vertex')
        if not isinstance(weights,dict) or not weights:raise ValueError('Invalid paint weights')
        for tex,v in weights.items():
            if not isinstance(tex,str) or not tex.isdigit() or str(int(tex))!=tex or not 0<int(tex)<=0x18ffffff or type(v) is not int or not 1<=v<=255:raise ValueError('Invalid paint material')
            ids.add(int(tex))
        if sum(weights.values())>255:raise ValueError('Paint weights exceed 100%')
    if len(ids)>MAX_LAYERS:raise ValueError(f'At most {MAX_LAYERS} painted materials per world in this version')
    return ids


def paint_ids(world):return {int(t) for weights in world.paint.values() for t in weights}


def dab(world,point,radius,power,texture,*,remember=None,ids=None):
    """Texture=0 erases toward the base; radius in game units."""
    if not 0<=texture<=0x18ffffff:raise ValueError('Invalid landscape texture')
    ids=(paint_ids(world) if texture else set()) if ids is None else ids
    if texture and texture not in ids and len(ids)>=MAX_LAYERS:raise ValueError(f'Paint material limit ({MAX_LAYERS}) reached. Erase a material or clear paint first.')
    x,y=(v/128 for v in point);r=max(1,radius/128);n=world.n;power=max(1,min(20,power));target=str(texture);changed=0
    for j in range(max(0,math.ceil(y-r)),min(world.ny,math.floor(y+r)+1)):
        for i in range(max(0,math.ceil(x-r)),min(n,math.floor(x+r)+1)):
            d=math.hypot(i-x,j-y)/r
            if d>=1:continue
            a=(1-d*d)**2*power/20;k=str(j*n+i);old=world.paint.get(k,{})
            new={t:int(v*(1-a)) for t,v in old.items() if int(v*(1-a))>0}
            if texture:
                v=min(255-sum(new.values())+new.get(target,0),new.get(target,0)+max(1,round(255*a)))
                if v:new[target]=v
            if new!=old:
                changed+=1
                if remember:remember(k,old if k in world.paint else None)
                if texture:ids.add(texture)
                if new:world.paint[k]=new
                else:world.paint.pop(k,None)
    return changed


def layer_parts(world,cx,cy,base):
    """BTXT/ATXT/VTXT, with row-major 17x17 local quadrant indices."""
    if not world.paint:
        return [('BTXT',struct.pack('<IBBh',base,q,0,-1)) for q in range(4)]+[('VTEX',struct.pack('<I',base))] if base else []
    parts=[];used=set()
    for q in range(4):
        x0=cx*32+(q%2)*16;y0=cy*32+(q//2)*16
        points=[world.paint.get(str((y0+j)*world.n+x0+i),{}) for j in range(17) for i in range(17)]
        materials=sorted({int(t) for p in points for t in p if int(t)!=base})
        if base:parts.append(('BTXT',struct.pack('<IBBh',base,q,0,-1)))
        for layer,tex in enumerate(materials):
            values=[];key=str(tex)
            for pos,p in enumerate(points):
                value=p.get(key,0)
                if value:
                    # Sequential source-over alpha: later layers cover earlier layers.
                    denominator=255-sum(v for t,v in p.items() if int(t)>tex and int(t)!=base)
                    values.append(struct.pack('<H2xf',pos,value/denominator))
            parts.extend([('ATXT',struct.pack('<IBBh',tex,q,0,layer)),('VTXT',b''.join(values))]);used.add(tex)
    if base:used.add(base)
    if used:parts.append(('VTEX',b''.join(struct.pack('<I',t) for t in sorted(used))))
    return parts


def swatch(tex,entry=None):
    """Approximate material colors for editor masks, not sampled game textures."""
    name=(getattr(entry,'edid','')+' '+getattr(entry,'name','')).lower()
    if any(s in name for s in ('grass','moss','green')):base=(104,128,70)
    elif any(s in name for s in ('road','asphalt','concrete','pave')):base=(108,110,113)
    elif any(s in name for s in ('rock','stone','cliff','gravel')):base=(139,132,122)
    elif any(s in name for s in ('sand','dune')):base=(204,175,117)
    elif any(s in name for s in ('snow','ice')):base=(217,226,230)
    elif any(s in name for s in ('dirt','soil','mud')):base=(150,108,76)
    else:base=(165,143,112)
    shift=(zlib.crc32(str(tex).encode())%31)-15
    return tuple(max(0,min(255,c+shift)) for c in base)


def preview_weights(world,i,j,step=1):
    if step<=1:return world.paint.get(str(j*world.n+i),{})
    if not world.paint:return {}
    # Sample the footprint around this coarse vertex instead of dropping
    # all painted vertices which don't happen to fall on the coarse grid.
    lo_i=max(0,i-step//2);hi_i=min(world.n,i+(step+1)//2)
    lo_j=max(0,j-step//2);hi_j=min(world.ny,j+(step+1)//2)
    area=(hi_i-lo_i)*(hi_j-lo_j);totals={}
    for y in range(lo_j,hi_j):
        for x in range(lo_i,hi_i):
            for t,v in world.paint.get(str(y*world.n+x),{}).items():totals[t]=totals.get(t,0)+v
    return {t:v//area for t,v in totals.items() if v//area}


def vertex_color(world,i,j,fallback,colors,shade=1,weights=None):
    if weights is None:weights=world.paint.get(str(j*world.n+i),{})
    if not weights:return fallback
    rgb=tuple(int(fallback[k:k+2],16) for k in (1,3,5));remain=255-sum(weights.values())
    out=[c*remain for c in rgb]
    for t,v in weights.items():
        col=colors.get(int(t)) or swatch(int(t))
        for k in range(3):out[k]+=col[k]*v*shade
    return '#%02x%02x%02x'%tuple(max(0,min(255,round(c/255))) for c in out)
