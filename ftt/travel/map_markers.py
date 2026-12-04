"""Project-owned native map markers and separate linked fast-travel arrivals."""
import math
from copy import deepcopy

ICONS={'Settlement':2,'Town':1,'Landmark':4,'Camp':3,'Ruins':10,'Vault':14,'Generic':7}
AVAILABILITY={'Discover by visiting':0,'Visible, not discovered':1,'Fast travel immediately':3}
MAX_MARKERS=256

def rows(w):return w.map_markers.get('items',{})

def validate(w):
    from multiworld import worlds
    from core import z
    data=w.map_markers
    if not isinstance(data,dict):raise ValueError('Invalid map markers')
    table=rows(w);n=data.get('next',0);ws=worlds(w)
    if not isinstance(table,dict) or type(n)!=int or not 0<=n<=MAX_MARKERS:raise ValueError('Invalid map marker allocator')
    for key,d in table.items():
        if not isinstance(key,str) or not key.isdecimal() or str(int(key))!=key or not 0<=int(key)<n or not isinstance(d,dict):raise ValueError('Invalid map marker ID')
        name=d.get('name');slot=d.get('world');cid=d.get('cell')
        if not isinstance(name,str) or not name.strip() or '\0' in name or len(z(name))>256:raise ValueError('Enter a map name (maximum 255 bytes).')
        if type(slot)!=int or slot not in ws or type(d.get('icon'))!=int or d['icon'] not in ICONS.values() or type(d.get('flags'))!=int or d['flags'] not in AVAILABILITY.values():raise ValueError('Invalid map marker location or settings')
        if not all(type(d.get(k)) in (int,float) and math.isfinite(d[k]) and abs(d[k])<1e8 for k in ('x','y','z','angle')):raise ValueError('Invalid map marker position')
        if cid is None:
            v=ws[slot]
            if v.draft_anchor or not v.contains(d['x'],d['y']):raise ValueError('Fast travel arrival must be inside an outdoor area.')
        else:
            a=w.original_areas.get(str(cid),{})
            if type(cid)!=int or tuple(a.get('grid') or ())!=tuple(math.floor(d[k]/4096) for k in ('x','y')):raise ValueError('Fast travel arrival must stay inside its selected original exterior cell.')

def put(w,slot,cid,name,pose,icon=2,flags=0,key=None):
    old=w.map_markers;data=deepcopy(old);table=data.setdefault('items',{})
    if key is None:
        i=data.get('next',0)
        if i>=MAX_MARKERS:raise ValueError('Map marker limit reached (256 per project).')
        key=str(i);data['next']=i+1
    elif key not in table:raise ValueError('Map marker no longer exists.')
    table[key]=dict(world=slot,cell=cid,name=name.strip(),icon=icon,flags=flags,**{k:float(pose[k]) for k in ('x','y','z','angle')})
    w.map_markers=data
    try:validate(w)
    except Exception:w.map_markers=old;raise
    return key

def included(w,d):
    from export_selection import excluded
    if d['cell'] is None:return not excluded(w,'location:'+str(d['world']))
    grid=w.original_areas.get(str(d['cell']),{}).get('grid')
    return grid is not None and not excluded(w,'original:mojave:'+':'.join(map(str,grid)))

def active(w):return [(k,d) for k,d in rows(w).items() if included(w,d)]

def home_pose(w,door,reverse,original=False):
    from ftt.travel.landing_visual import transform
    zz=door['offset']+(0 if original else w.height(door['x'],door['y']))
    x,y,z,_,_,a=transform(door['x'],door['y'],zz,door['angle'],-96 if reverse else 96,180 if reverse else 0)
    if not original:z=w.height(x,y)+8
    # Face the house, opposite the outward displacement.
    return dict(x=x,y=y,z=z,angle=math.degrees(math.atan2(door["x"]-x,door["y"]-y))%360)

def heading_base(m):
    matches=[e.id for e in getattr(m,'entries',{}).values() if e.typ=='STAT' and e.id>>24==0 and e.edid.casefold()=='xmarkerheading']
    if len(matches)!=1:raise ValueError('Cannot find XMarkerHeading in FalloutNV.esm; reload the original game data.')
    return matches[0]

def merge_into(blob,w,m):
    from core import walk,fields,record,z,string,P,U,fid,PERSIST,node_count
    from multiworld_export import parse,Group,find_group,encode
    from world_allocation import local_id
    from dlc import master_names
    from original_locations import ensure_persistent_cell
    items=active(w)
    if not items:return blob
    validate(w);heading=heading_base(m);head=next(walk(blob));masters=[string(b).casefold() for k,b in fields(head.data()) if k=='MAST'];own=len(masters);prefix=own<<24
    lookup={s:masters.index(name.casefold()) for s,name in master_names(m).items() if name.casefold() in masters}
    nodes=parse(blob);used={r.id for r in walk(blob) if r.id};nextid=U('<I',head.fields()['HEDR'],8)[0]
    for key,d in items:
        slot=d['world'];base=local_id(w,slot,0xA00+2*int(key));mid=prefix|base;hid=mid+1
        if mid in used or hid in used:raise ValueError('Fast travel FormID collision; report this project to FTT support.')
        used.update((mid,hid));nextid=max(nextid,base+2)
        if d['cell'] is None:
            cid=prefix|local_id(w,slot,0x801);parent=find_group(nodes,1,prefix|local_id(w,slot,0x800))
            if parent is None:raise ValueError('Fast travel worldspace is missing from export.')
            target=find_group(nodes,6,cid)
            if target is None:target=Group(6,fid(cid));parent.children.insert(1,target)
        else:target=ensure_persistent_cell(nodes,m,d['cell'],lookup)
        per=next((g for g in target.children if isinstance(g,Group) and g.kind==8),None)
        if per is None:per=Group(8,target.label);target.children.insert(0,per)
        pose=P('<6f',d['x'],d['y'],d['z'],0.,0.,math.radians(d['angle']))
        label=f'FTTMap_{slot}_{key}'
        per.children.append(record('REFR',mid,[('EDID',z(label)),('NAME',fid(0x10)),('XMRK',b''),('FNAM',bytes([d['flags']])),('FULL',z(d['name'])),('TNAM',bytes([d['icon'],0])),('XLKR',fid(hid)),('DATA',pose)],PERSIST,m.version))
        per.children.append(record('REFR',hid,[('EDID',z(label+'_Arrival')),('NAME',fid(heading)),('DATA',pose)],PERSIST,m.version))
    body=b''.join(encode(n) for n in nodes[1:]);parts=[(k,P('<fII',U('<f',b)[0],node_count(body),nextid) if k=='HEDR' else b) for k,b in fields(head.data())]
    return record('TES4',0,parts,head.flags,head.version)+body


def draw(canvas,project,world,*,cell=None):
    """Distinct cyan map pins with arrival-facing indicators in World Builder."""
    for key,d in rows(world).items():
        if d['cell']!=cell or (cell is None and d['world']!=world.world_slot):continue
        x,y=project(d['x'],d['y'],d['z'])[:2]
        if not (0<x<canvas.winfo_width() and 0<y<canvas.winfo_height()):continue
        a=math.radians(d['angle']);tx,ty=project(d['x']+96*math.sin(a),d['y']+96*math.cos(a),d['z'])[:2]
        tag=('fast-travel-marker','fast-travel:'+key);color='#80d9ee'
        canvas.create_polygon(x,y-10,x+7,y-3,x,y+6,x-7,y-3,outline=color,fill='#183f50',width=2,tags=tag)
        dx,dy=tx-x,ty-y;n=math.hypot(dx,dy)
        if n>0.001:canvas.create_line(x,y,x+dx/n*26,y+dy/n*26,fill=color,width=2,arrow='last',tags=tag)
        canvas.create_text(x+11,y-12,anchor='sw',fill=color,text='Fast travel · '+d['name'],tags=tag)


def original_height(w,m,cid,x,y):
    from original_landscape import source,edit_parts
    from core import decode_height
    r=source(m,cid);area=w.original_areas[str(cid)];f=dict(edit_parts(r,area['landscape'],m)) if area.get('landscape') else r.fields();h=decode_height(f['VHGT'])
    gx,gy=area['grid'];a=max(0,min(32,(x-gx*4096)/128));b=max(0,min(32,(y-gy*4096)/128));i=min(31,int(a));j=min(31,int(b));u=a-i;v=b-j
    return 8*((1-u)*(1-v)*h[j][i]+u*(1-v)*h[j][i+1]+(1-u)*v*h[j+1][i]+u*v*h[j+1][i+1])


def coverage_warnings(w):
    from multiworld import worlds
    from ftt.navigation.navigation import export_meshes
    from ftt.navigation.nav_doors import triangle_at
    by_world={};ws=worlds(w);out=[]
    for _,d in active(w):
        if d['cell'] is not None:continue
        slot=d['world'];v=ws[slot]
        if slot not in by_world:by_world[slot]=export_meshes(v)
        mesh=by_world[slot].get((math.floor(d['x']/4096),math.floor(d['y']/4096)))
        tri,status=triangle_at(mesh['vertices'],mesh['triangles'],(d['x'],d['y'],d['z'])) if mesh else (None,'No exported walkable mesh in arrival cell')
        if tri is None:out.append(d['name']+': '+status+'. Review the fast travel landing in 3D.')
    return out
