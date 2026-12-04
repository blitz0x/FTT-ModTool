"""World entrance anchor and shared landing transform (game units)."""
import math
from ftt.travel.landing_visual import transform

def anchor(w):
    a=w.arrival or {}
    return tuple(float(a.get(k,v)) for k,v in [('x',2048),('y',2048),('offset',0),('angle',0),('distance',160)])

def landing(w):
    manual=explicit_landing(w.arrival or {}) if w.route else None
    if manual is not None:return (*manual[:3],math.degrees(manual[5]))
    x,y,off,angle,d=anchor(w);a=math.radians(angle)
    if w.route:x+=d*math.sin(a);y-=d*math.cos(a)
    return x,y,w.height(x,y)+off+8,angle+float((w.arrival or {}).get("turn",0)) if w.route else angle

def explicit_landing(q):
    """Optional absolute arrival pose; old routes keep their offset behavior."""
    point=q.get('landing')
    if point is None:return None
    if not isinstance(point,dict) or set(point)!={'x','y','z','angle'}:raise ValueError('Invalid manual landing point')
    if not all(type(v) in (int,float) and math.isfinite(v) and abs(v)<1e8 for v in point.values()):raise ValueError('Invalid manual landing coordinates')
    return (point['x'],point['y'],point['z'],0.,0.,math.radians(point['angle']))

def vanilla_landing(q):
    manual=explicit_landing(q)
    if manual is not None:return manual
    return transform(*(float(q[k]) for k in ("x","y","z","angle")),float(q.get("distance",160)),float(q.get("turn",0)))

def validate(w):
    if not isinstance(w.arrival,dict):raise ValueError('Invalid arrival settings')
    try:x,y,off,a,d=anchor(w)
    except (ValueError,TypeError,OverflowError):raise ValueError('Enter numeric arrival settings') from None
    turn=float(w.arrival.get("turn",0))
    if turn not in (0,180):raise ValueError("Invalid project landing facing")
    limit=w.size*4096
    if not all(map(math.isfinite,(x,y,off,a,d))) or not (0<=x<limit and 0<=y<w.extent[1] and 16<=abs(d)<=2048 and abs(off)<=100000 and abs(a)<=36000):raise ValueError('Arrival must be inside the world; distance 16–2048 units (negative reverses side).')
    explicit_landing(w.arrival)
    lx,ly,*_=landing(w)
    if not (0<=lx<limit and 0<=ly<w.extent[1]):raise ValueError('Arrival lands outside the world; move the entrance or reverse its side.')
    if w.route:
        q=w.route
        if 'cell_source' in q and (not isinstance(q['cell_source'],str) or not q['cell_source'] or len(q['cell_source'])>255):raise ValueError('Invalid entrance source plugin')
        if q.get('kind','interior') not in ('interior','mojave'):raise ValueError('Unknown vanilla connection type')
        try:coords=[float(q[k]) for k in ('x','y','z','angle')]
        except (ValueError,TypeError,KeyError):raise ValueError('Invalid game entrance coordinates') from None
        if not all(math.isfinite(v) and abs(v)<1e8 for v in coords):raise ValueError('Invalid game entrance coordinates')
        d=float(q.get('distance',160));turn=float(q.get('turn',0))
        if not math.isfinite(d) or not 16<=abs(d)<=2048 or turn not in (0,180):raise ValueError('Invalid original-game landing distance or facing')

        explicit_landing(q)
        moves=q.get('moves',{})
        if not isinstance(moves,dict) or len(moves)>4096 or (moves and q.get('kind')=='mojave'):raise ValueError('Invalid original interior moves')
        for key,move in moves.items():
            if not isinstance(key,str) or not key.isdecimal() or not 0<int(key)<0x1000000 or key!=str(int(key)) or not isinstance(move,dict) or set(move)!={'x','y','offset','angle'}:raise ValueError('Invalid original reference move')
            if not all(isinstance(v,(int,float)) and math.isfinite(v) and abs(v)<1e8 for v in move.values()):raise ValueError('Invalid original reference transform')
