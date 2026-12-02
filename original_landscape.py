"""Conservative original LAND overrides: base-master winning records only.
Sparse vertex changes keep the cell border and its adjacent row unchanged.
All unedited subrecords, overlay textures, colors and opaque data are preserved.
"""
import hashlib, math
from core import P,U,fields,record,COMP,decode_height

def source(master,cid):
    from original_scenery import sources
    from vanilla_interior import load_scene
    v,_=sources(master,cid)
    if v[2] is None:raise ValueError('Landscape editing requires a Mojave exterior cell.')
    lands=[];load_scene(master,cid,source=v[3],land=lands,scenery=True)
    if len(lands)!=1:raise ValueError('A single winning LAND record is required.')
    r=lands[0];ctx=getattr(r,'preview_context',('falloutnv.esm',))
    if ctx!=('falloutnv.esm',) or r.id>>24 or r.path[-1][0]!=9:raise ValueError('Only unmodified base-game winning LAND records are supported.')
    f=r.fields()
    if len(f.get('VHGT',b''))!=1096 or len(f.get('VNML',b''))!=3267:raise ValueError('Unsupported LAND vertex layout.')
    return r

def digest(r):return hashlib.sha256(P('<II',r.id,r.flags)+r.data()).hexdigest()

def validate(a):
    d=a.get('landscape',{})
    if d=={}:return
    if a.get('grid') is None or not isinstance(d,dict) or set(d)!={'source','vertices','textures'} or not isinstance(d['source'],str) or len(d['source'])!=64:raise ValueError('Invalid original landscape settings.')
    if not isinstance(d['vertices'],dict) or not isinstance(d['textures'],dict):raise ValueError('Invalid landscape edits.')
    for k,n in d['vertices'].items():
        if not isinstance(k,str) or not k.isdecimal() or str(int(k))!=k or not 0<=int(k)<1089 or not (2<=int(k)%33<=30 and 2<=int(k)//33<=30) or type(n)!=int or not -8192<=n<=8192 or not n:raise ValueError('Invalid original landscape vertex delta.')
    for k,n in d['textures'].items():
        if k not in ('0','1','2','3') or type(n)!=int or not 0<n<0x1000000:raise ValueError('Invalid original landscape texture.')

def fresh(r):return {'source':digest(r),'vertices':{},'textures':{}}

def edit_parts(r,d,master):
    if d['source']!=digest(r):raise ValueError('Original LAND changed since editing. Revert the saved landscape edits and review the new source.')
    validate({'grid':[0,0],'landscape':d});parts=list(fields(r.data()));f=dict(parts);old=f['VHGT'];heights=decode_height(old)
    for k,n in d['vertices'].items():i=int(k);heights[i//33][i%33]+=n
    deltas=[]
    for y,row in enumerate(heights):
        for x,h in enumerate(row):
            prev=row[x-1] if x else heights[y-1][0] if y else U('<f',old)[0]
            delta=round(h-prev)
            if not -128<=delta<=127:raise ValueError('Landscape slope exceeds native LAND encoding; reduce the brush strength.')
            deltas.append(delta)
    normals=bytearray(f['VNML']);affected=set()
    for k in d['vertices']:
        i=int(k);x,y=i%33,i//33;affected.update(((x,y),(x-1,y),(x+1,y),(x,y-1),(x,y+1)))
    for x,y in affected:
        dx=(heights[y][x+1]-heights[y][x-1])/32;dy=(heights[y+1][x]-heights[y-1][x])/32;norm=math.sqrt(dx*dx+dy*dy+1)
        i=(y*33+x)*3;normals[i:i+3]=P('<3b',*(round(127*t/norm) for t in (-dx,-dy,1)))
    found=set();out=[]
    for tag,b in parts:
        if tag=='VHGT' and d['vertices']:b=old[:4]+P('<1089b',*deltas)+old[1093:]
        elif tag=='VNML' and d['vertices']:b=bytes(normals)
        elif tag=='BTXT' and len(b)==8 and str(b[4]) in d['textures']:
            q=str(b[4]);n=d['textures'][q];e=master.entries.get(n)
            if q in found or not e or e.typ!='LTEX':raise ValueError('Missing or ambiguous base landscape texture.')
            found.add(q);b=P('<I',n)+b[4:]
        out.append((tag,b))
    if found!=set(d['textures']):raise ValueError('Selected quadrant has no supported BTXT layer.')
    if d['textures']:
        extra=set(d['textures'].values());indices=[i for i,(t,b) in enumerate(out) if t=='VTEX']
        if len(indices)>1:raise ValueError('Unsupported duplicate VTEX layers.')
        if indices:
            i=indices[0];b=out[i][1]
            if len(b)%4:raise ValueError('Unsupported VTEX layout.')
            extra.difference_update(U('<I',b,j)[0] for j in range(0,len(b),4));out[i]=('VTEX',b+b''.join(P('<I',n) for n in sorted(extra)))
        else:
            ids={U('<I',b)[0] for t,b in out if t in ('BTXT','ATXT') and len(b)==8};out.append(('VTEX',b''.join(P('<I',n) for n in sorted(ids|extra) if n)))
    return out

def brush(r,d,master,x,y,radius,strength):
    from copy import deepcopy
    if not all(type(n) is int for n in (x,y,radius,strength)) or not 2<=x<=30 or not 2<=y<=30 or not 1<=radius<=16 or not -128<=strength<=128 or strength==0:raise ValueError('Brush center 2–30, radius 1–16, height steps ±1–128 required.')
    out=deepcopy(d)
    for j in range(2,31):
        for i in range(2,31):
            dist=math.hypot(i-x,j-y)
            if dist>=radius:continue
            k=str(j*33+i);n=out['vertices'].get(k,0)+round(strength*(1-dist/radius)**2)
            if n:out['vertices'][k]=n
            else:out['vertices'].pop(k,None)
    edit_parts(r,out,master);return out

def encode(r,d,m):return record('LAND',r.id,edit_parts(r,d,m),r.flags&~COMP,r.version)
