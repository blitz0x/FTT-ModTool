"""Bounded, visual-bounds fitting for interior structural placement.

Only upright cardinal kit pieces are eligible; never mutate the project or
load a model on pointer motion. Alt bypasses this at the calling site.
"""
from ftt.construction.interior_snap import local_box, translated, snap_position

FLOOR='Floors'
WALL='Walls'
CEILING='Ceilings & roofs'
OPENING='Doorways & windows'
STRUCTURAL={FLOOR,WALL,CEILING,OPENING,'Doors'}
UPRIGHT={WALL,OPENING,'Doors'}
EPS=1e-5


def category(master,base):
    from interior_assets import interior_category
    entry=master.entries.get(base)
    if entry and entry.typ in ('STAT','DOOR'):
        return interior_category(entry)


def fit_piece(obj, neighbors, bounds_for, category_for, tolerance=32, *, extent=8192):
    """Return a fitted copy and supporting slot, or an unchanged copy.

    Same-class tile edges and panel ends magnetize; wall/door bottoms can
    meet floors, ceilings can meet wall tops. Only small, nearby corrections
    are allowed. Explicit tilted pieces and missing bounds are left alone.
    """
    out=dict(obj);kind=category_for(obj['base']);local=local_box(bounds_for(obj['base']),obj)
    if kind not in STRUCTURAL or local is None or tolerance<=0:return out,None
    raw=(obj['x'],obj['y'],obj['offset']);box=translated(local,raw);rows=[]
    for n in neighbors:
        if n.get('slot')==obj.get('slot') and obj.get('slot') is not None:continue
        if n.get('disabled'):continue
        nk=category_for(n['base'])
        if nk not in STRUCTURAL:continue
        b=local_box(bounds_for(n['base']),n)
        if b is None:continue
        b=translated(b,(n['x'],n['y'],n['offset']))
        if any(a[0]>c[1]+tolerance or c[0]>a[1]+tolerance for a,c in zip(box,b)):continue
        rows.append((n,nk,b))
    # Horizontal edge fit only with compatible structural classes. Align the
    # elevation first, so offset model origins do not defeat edge snapping.
    best=None
    for n,nk,b in rows:
        same=kind==nk or (kind in UPRIGHT and nk in UPRIGHT)
        overlap=[min(a[1],c[1])-max(a[0],c[0]) for a,c in zip(box,b)]
        if same:
            iz=1 if kind==FLOOR else 0
            dz=b[2][iz]-box[2][iz]
            if abs(dz)>tolerance:continue
            adjusted=dict(obj,offset=raw[2]+dz)
            x,y,target=snap_position(adjusted,*raw[:2],[n],bounds_for,0,tolerance)
            if target is None:continue
            p=(x,y,adjusted['offset'])
            rank=(sum((a-c)**2 for a,c in zip(p,raw)),0,n['slot'])
        elif (kind in UPRIGHT and nk==FLOOR) or (kind==CEILING and nk in UPRIGHT):
            dz=b[2][1]-box[2][0]
            if abs(dz)>tolerance:continue
            x,y=raw[:2]
            if kind in UPRIGHT and nk==FLOOR:
                # A narrow upright piece can center its thickness on a floor
                # perimeter, rather than sitting fully outside the room.
                spans=[hi-lo for lo,hi in box[:2]];axis=min(range(2),key=lambda i:spans[i]);j=1-axis
                if spans[axis]<spans[j]*.5 and overlap[j]>EPS:
                    mid=sum(box[axis])/2;d=min((edge-mid for edge in b[axis]),key=abs)
                    if abs(d)<=tolerance:
                        if axis==0:x+=d
                        else:y+=d
                if min(overlap[:2])< -tolerance or max(overlap[:2])<=EPS:continue
                # A corner alone cannot support a panel. Check the corrected
                # horizontal overlap after the optional perimeter snap.
                final=translated(local,(x,y,raw[2]+dz))
                if any(min(a[1],c[1])-max(a[0],c[0])<=EPS for a,c in zip(final[:2],b[:2])):continue
            elif min(overlap[:2])<=EPS:continue
            p=(x,y,raw[2]+dz)
            rank=(sum((a-c)**2 for a,c in zip(p,raw)),1,n['slot'])
        else:continue
        if best is None or rank<best[0]:best=(rank,p,n['slot'])
    if best:
        _,p,target=best
        if 0<=p[0]<extent and 0<=p[1]<extent and abs(p[2])<=100000:
            out.update(zip(('x','y','offset'),p));return out,target
    return out,None


def fit_assembly(anchor, items, neighbors, bounds_for, category_for, tolerance=32, *, extent=8192):
    """Join a single-level prefab to an existing floor without deforming it."""
    floors=[];heights=[]
    for item in items:
        if category_for(item['base'])!=FLOOR:continue
        b=local_box(bounds_for(item['base']),item)
        if b is None:return dict(anchor),None
        floors.append(item);heights.append(b[2][1]+item['offset'])
    if not floors or max(heights)-min(heights)>1:return dict(anchor),None
    # Actual tile edges, not a potentially misleading L-shaped envelope.
    best=None
    for item in floors:
        fitted,slot=fit_piece(item,neighbors,bounds_for,category_for,tolerance,extent=extent)
        if slot is None:continue
        d=tuple(fitted[k]-item[k] for k in ('x','y','offset'))
        rank=(sum(v*v for v in d),slot)
        if best is None or rank<best[0]:best=(rank,d,slot)
    if best:
        _,d,slot=best
        return dict(anchor,**{k:anchor[k]+v for k,v in zip(('x','y','offset'),d)}),slot
    return dict(anchor),None
