"""Road drafting and atomic terrain/landscape edits; no new plugin record types."""
from dataclasses import dataclass, replace
import math
from landscape import paint_ids, MAX_LAYERS

MAX_POINTS = 128

@dataclass(frozen=True)
class RoadSettings:
    width: float = 768.0  # full carriageway width
    shoulder: float = 512.0  # each side
    smooth: bool = True
    grade: bool = True
    paint: bool = True
    def validate(self):
        if not math.isfinite(self.width) or not 256 <= self.width <= 8192:
            raise ValueError('Road width must be 256–8192 game units.')
        if not math.isfinite(self.shoulder) or not 128 <= self.shoulder <= 8192:
            raise ValueError('Shoulder width must be 128–8192 game units per side.')
        if not (self.grade or self.paint):raise ValueError('Enable grading, painting or both.')


def centerline(world, points, smooth=True):
    """Endpoint-preserving corner cutting; control-point elevations define grade."""
    if len(points)>MAX_POINTS:raise ValueError(f'Maximum {MAX_POINTS} control points per road.')
    limit=world.size*4096
    path=[]
    for x,y in points:
        if not (math.isfinite(x) and math.isfinite(y) and 0<=x<=limit and 0<=y<=world.extent[1]):
            raise ValueError('Road point is outside the world.')
        if not path or math.dist((x,y),path[-1][:2])>=1:
            path.append((x,y,world.height(x,y)))
    if smooth and len(path)>2:
        for _ in range(2):
            new=[path[0]]
            for a,b in zip(path,path[1:]):
                new.extend(tuple(x+(y-x)*t for x,y in zip(a,b)) for t in (.25,.75))
            path=new+[path[-1]]
    return path


def segments(path, step):
    for a,b in zip(path,path[1:]):
        length=math.dist(a[:2],b[:2])
        if length<1e-7:continue
        count=max(1,math.ceil(length/step))
        prev=a
        for i in range(1,count+1):
            end=tuple(x+(y-x)*i/count for x,y in zip(a,b))
            yield prev,end
            prev=end


def build_road(world, points, settings, texture=0, base=0):
    """Return a validated copy and counts. Never partially mutate the original.

    Grading uses nearest centerline elevation; shoulders blend back to original
    terrain. All materials share existing sparse vertex weights and LAND seams.
    """
    settings.validate()
    path=centerline(world,points,settings.smooth)
    if len(path)<2:raise ValueError('Place at least two distinct road points.')
    if settings.paint:
        if not base:raise ValueError('Choose a base landscape material first.')
        if not texture:raise ValueError('Choose a road material first.')
        if texture!=base and texture not in paint_ids(world) and len(paint_ids(world))>=MAX_LAYERS:
            raise ValueError('Overlay material limit reached. Choose an existing material or erase one first.')
    half=settings.width/2; outer=half+settings.shoulder;n=world.n
    nearest={};work=0
    # Short subsegments keep the raster work proportional to path corridor size.
    for a,b in segments(path,max(512,outer)):
        ax,ay,az=a;bx,by,bz=b;dx=bx-ax;dy=by-ay;den=dx*dx+dy*dy
        if den<=1e-12:continue
        i0=max(0,math.ceil((min(ax,bx)-outer)/128));i1=min(n-1,math.floor((max(ax,bx)+outer)/128))
        j0=max(0,math.ceil((min(ay,by)-outer)/128));j1=min(world.ny-1,math.floor((max(ay,by)+outer)/128))
        work+=max(0,i1-i0+1)*max(0,j1-j0+1)
        if work>8_000_000:raise ValueError('Road is too large for one operation. Apply shorter sections or narrower shoulders.')
        for j in range(j0,j1+1):
            y=j*128
            for i in range(i0,i1+1):
                x=i*128;t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/den));d2=(x-ax-t*dx)**2+(y-ay-t*dy)**2
                if d2>=outer*outer:continue
                k=j*n+i;prev=nearest.get(k)
                if prev is None or d2<prev[0]:nearest[k]=(d2,az+(bz-az)*t)
    heights=[r[:] for r in world.heights] if settings.grade else world.heights
    paint=dict(world.paint) if settings.paint else world.paint
    graded=painted=0
    for k,(d2,z) in nearest.items():
        j,i=divmod(k,n);t=max(0,min(1,(outer-math.sqrt(d2))/settings.shoulder));weight=t*t*(3-2*t)
        if settings.grade:
            old=world.heights[j][i];new=round(old+(z/8-old)*weight)
            if new!=old:heights[j][i]=new;graded+=1
        if settings.paint:
            key=str(k);old=world.paint.get(key,{})
            new={t:int(v*(1-weight)) for t,v in old.items() if int(v*(1-weight))>0}
            if texture!=base:
                target=str(texture);v=min(255-sum(new.values())+new.get(target,0),new.get(target,0)+round(255*weight))
                if v:new[target]=v
            if new!=old:
                painted+=1
                if new:paint[key]=new
                else:paint.pop(key,None)
    candidate=replace(world,heights=heights,paint=paint)
    # LAND's signed-byte height deltas are validated before any commit.
    try:candidate.validate()
    except ValueError as e:
        if 'LAND encoding' in str(e):raise ValueError('Road grade exceeds LAND slope limits. Increase shoulder width or use paint-only mode.') from e
        raise
    return candidate,graded,painted

# Road definitions and reversible sparse terrain patches are project metadata only.
MAX_ROADS = 128


def validate_saved_roads(world):
    roads=world.roads
    if not isinstance(roads,list) or len(roads)>MAX_ROADS:raise ValueError('Invalid saved road list')
    for r in roads:
        if not isinstance(r,dict) or not isinstance(r.get('name'),str) or not r['name'].strip() or len(r['name'])>80:raise ValueError('Invalid road name')
        try:
            cfg=RoadSettings(**r['settings']);cfg.validate()
            points=r['points'];path=centerline(world,points,False)
            if len(path)<2:raise ValueError('Invalid road path')
            for t in ('texture','base'):
                if type(r[t]) is not int or not 0<=r[t]<=0x18ffffff:raise ValueError('Invalid road material')
            if cfg.paint and not (r['texture'] and r['base']):raise ValueError('Missing road material')
            for kind in ('height_patch','paint_patch'):
                seen=set()
                for k,before,after in r[kind]:
                    if type(k) is not int or not 0<=k<world.n*world.ny or k in seen:raise ValueError('Invalid road patch vertex')
                    seen.add(k)
                    for v in (before,after):
                        if kind=='height_patch':
                            if type(v) is not int or abs(v)>100000:raise ValueError('Invalid road patch height')
                        elif not isinstance(v,dict) or any(not isinstance(t,str) or not t.isdigit() or str(int(t))!=t or not 0<int(t)<=0x18ffffff or type(a) is not int or not 1<=a<=255 for t,a in v.items()) or sum(v.values())>255:raise ValueError('Invalid road patch paint')
        except (KeyError,TypeError,OverflowError) as e:raise ValueError('Invalid saved road data') from e


def _record(before,after,name,points,settings,texture,base):
    heights=[];paint=[]
    if settings.grade:
        for j,(a,b) in enumerate(zip(before.heights,after.heights)):
            for i,(x,y) in enumerate(zip(a,b)):
                if x!=y:heights.append([j*before.n+i,x,y])
    if settings.paint:
        for k in sorted(before.paint.keys()|after.paint.keys(),key=int):
            a=before.paint.get(k,{});b=after.paint.get(k,{})
            if a!=b:paint.append([int(k),dict(a),dict(b)])
    return dict(name=name,points=[list(p) for p in points],settings=dict(settings.__dict__),texture=texture,base=base,height_patch=heights,paint_patch=paint)


def _unapply(world,road,force=False):
    # Reverse only values the road actually changed. Never overwrite later manual
    # terrain/paint edits without permission: overlapping edits block this action.
    for k,before,after in road['height_patch']:
        j,i=divmod(k,world.n)
        if world.heights[j][i]!=after and not force:raise RoadConflict(f"Later terrain edits overlap '{road['name']}'. Undo those edits before changing this road.")
        world.heights[j][i]=before
    for k,before,after in road['paint_patch']:
        key=str(k)
        if world.paint.get(key,{})!=after and not force:raise RoadConflict(f"Later landscape painting overlaps '{road['name']}'. Undo those edits before changing this road.")
        if before:world.paint[key]=dict(before)
        else:world.paint.pop(key,None)


class RoadConflict(ValueError):
    pass


def update_saved_road(world,index=None,*,name=None,points=None,settings=None,texture=0,base=0,delete=False,force=False):
    """Atomic road insertion, edit or deletion. Roll back subsequent roads in
    reverse order, then replay them so intersections retain their original order.
    Unrelated manual edits and object placement are never rolled back.
    """
    if index is None:
        if delete:raise ValueError('Select a saved road first.')
        if len(world.roads)>=MAX_ROADS:raise ValueError('Saved road limit reached.')
        index=len(world.roads)
    elif not 0<=index<len(world.roads):raise ValueError('Select a saved road first.')
    if not delete:
        name=(name or '').strip()
        if not name or len(name)>80:raise ValueError('Enter a road name (1–80 characters).')
        settings.validate()
    original=world.roads
    current=replace(world,heights=[r[:] for r in world.heights],paint=dict(world.paint),roads=list(original[:index]))
    for r in reversed(original[index:]):_unapply(current,r,force)
    definitions=[]
    if not delete:definitions.append((name,points,settings,texture,base))
    for r in original[index+1:]:
        definitions.append((r['name'],r['points'],RoadSettings(**r['settings']),r['texture'],r['base']))
    graded=painted=0
    for nm,pts,cfg,tex,bas in definitions:
        candidate,g,p=build_road(current,pts,cfg,tex,bas)
        new=_record(current,candidate,nm,pts,cfg,tex,bas)
        current=replace(candidate,roads=current.roads+[new]);graded+=g;painted+=p
    current.validate()
    return current,graded,painted
