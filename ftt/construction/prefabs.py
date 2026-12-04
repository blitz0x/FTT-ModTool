"""Portable rigid object assemblies, independent of project and load order."""
from world_capacity import MAX_EXTERIOR_OBJECTS
import json, math, uuid
from pathlib import Path
from ftt.construction.construction import rotate_vertex
from core import BASE_TYPES
from dlc import SLOTS
from session import atomic_text, encode

MAX_OBJECTS=4096
MAX_LIBRARY=256
MAX_BYTES=32*1024*1024

def number(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):raise ValueError('Invalid prefab number')
    return float(v)

def validate(p):
    if not isinstance(p,dict) or not isinstance(p.get('name'),str) or not 1<=len(p['name'].strip())<=100:raise ValueError('Prefab name must contain 1–100 characters')
    items=p.get('objects')
    if not isinstance(items,list) or not 1<=len(items)<=MAX_OBJECTS:raise ValueError('Invalid prefab object count')
    for o in items:
        if not isinstance(o,dict):raise ValueError('Invalid prefab object')
        for k in ('base','source','edid','type','x','y','z','angle','angle_x','angle_y','scale'):
            if k not in o:raise ValueError('Incomplete prefab object')
        if type(o['base']) is not int or not 0<o['base']<=0xffffffff or o['type'] not in BASE_TYPES:raise ValueError('Invalid prefab asset')
        if not isinstance(o['source'],str) or not o['source'] or not isinstance(o['edid'],str):raise ValueError('Invalid prefab asset identity')
        if any(abs(number(o[k]))>2000000 for k in ('x','y','z')):raise ValueError('Prefab offsets exceed limits')
        for k in ('angle','angle_x','angle_y'):number(o[k])
        if not .01<=number(o['scale'])<=10:raise ValueError('Invalid prefab scale')
    return p

def capture(world,objects,master,name):
    if not objects:raise ValueError('Select at least one placed object first.')
    x=sum(o['x'] for o in objects)/len(objects);y=sum(o['y'] for o in objects)/len(objects)
    z=min(world.height(o['x'],o['y'])+o['offset'] for o in objects)
    result=[]
    for o in objects:
        e=master.entries.get(o['base'])
        if not e:raise ValueError(f'Missing asset {o["base"]:08X}')
        if e.source.casefold() not in SLOTS:raise ValueError('Project-owned assets require Project library transfer: '+(e.edid or hex(e.id)))
        result.append(dict(base=e.id,source=e.source,edid=e.edid,type=e.typ,x=o['x']-x,y=o['y']-y,z=world.height(o['x'],o['y'])+o['offset']-z,angle=o['angle'],angle_x=o.get('angle_x',0),angle_y=o.get('angle_y',0),scale=o['scale']))
    return validate(dict(name=name.strip(),objects=result))

def dependency_review(prefab,master):
    """Resolve each distinct asset once; never guess across plugins or local IDs."""
    validate(prefab);entries=getattr(master,'entries',{});review={};fallback=None
    for o in prefab['objects']:
        key=(o['base'],o['source'].casefold(),o['edid'].casefold(),o['type'])
        if key in review:continue
        base,source,edid,typ=key
        def matches(e):return e and (e.source.casefold(),e.edid.casefold(),e.typ)==(source,edid,typ)
        e=entries.get(base);status='Ready';resolved=None
        if source not in SLOTS:status='Project-owned or unsupported asset; use Project library transfer'
        elif matches(e):resolved=e.id
        else:
            # Official source + local FormID + type + EDID, never EDID alone.
            if fallback is None:
                fallback={}
                for candidate in entries.values():
                    k=(candidate.id&0xffffff,candidate.source.casefold(),candidate.edid.casefold(),candidate.typ)
                    fallback.setdefault(k,[]).append(candidate.id)
            candidates=fallback.get((base&0xffffff,source,edid,typ),[])
            if len(candidates)==1:resolved=candidates[0];status='Remapped'
            elif candidates:status='Ambiguous asset identity'
            else:status='Missing or changed asset'
        review[key]=dict(base=base,source=o['source'],edid=o['edid'],type=typ,resolved=resolved,status=status)
    return list(review.values())


def resolve(prefab,master):
    review=dependency_review(prefab,master)
    missing=[r for r in review if r['resolved'] is None]
    if missing:
        lines=[f"{r['edid'] or hex(r['base'])} ({r['source']}): {r['status']}" for r in missing[:12]]
        raise ValueError('Prefab cannot be placed. '+str(len(missing))+' unresolved asset(s):\n'+'\n'.join(lines)+('\nMore unresolved assets; review dependencies.' if len(missing)>12 else ''))
    mapping={(r['base'],r['source'].casefold(),r['edid'].casefold(),r['type']):r['resolved'] for r in review}
    return [mapping[(o['base'],o['source'].casefold(),o['edid'].casefold(),o['type'])] for o in prefab['objects']]

def positions(prefab,x,y,z,angle=0.,scale=1.):
    if not all(map(math.isfinite,(x,y,z,angle,scale))) or not .01<=scale<=10:raise ValueError('Invalid prefab placement settings')
    for o in prefab['objects']:
        dx,dy,dz=rotate_vertex((o['x']*scale,o['y']*scale,o['z']*scale),z=angle)
        yield x+dx,y+dy,z+dz

def instantiate(world,prefab,master,x,y,angle=0.,scale=1.,lift=0.):
    validate(prefab);ids=resolve(prefab,master)
    if not all(map(math.isfinite,(x,y,lift))) or not (0<=x<world.size*4096 and 0<=y<world.height_cells*4096):raise ValueError('Invalid placement anchor')
    used={o['slot'] for o in world.objects};free=[i for i in range(MAX_EXTERIOR_OBJECTS) if i not in used]
    if len(ids)>len(free):raise ValueError('Not enough free object slots for this prefab')
    z=world.height(x,y)+lift;result=[];lim=world.size*4096
    for i,(o,(px,py,pz)) in enumerate(zip(prefab['objects'],positions(prefab,x,y,z,angle,scale))):
        if not 0<=px<lim or not 0<=py<world.extent[1]:raise ValueError('Prefab would extend outside the world')
        s=o['scale']*scale;off=pz-world.height(px,py)
        if not .01<=s<=10 or abs(off)>1000000:raise ValueError('Prefab exceeds scale or elevation limits')
        result.append(dict(slot=free[i],base=ids[i],x=px,y=py,offset=off,angle=(o['angle']+angle)%360,angle_x=o['angle_x'],angle_y=o['angle_y'],scale=s))
    return result

def read_json(path):
    with Path(path).open('rb') as f:
        data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError('Prefab file exceeds 32 MB')
    return json.loads(data)

def load_library(path):
    if not Path(path).exists():return []
    data=read_json(path)
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('prefabs'),list):raise ValueError('Unsupported prefab library')
    items=data['prefabs'];check_library(items);return items

def check_library(items):
    if len(items)>MAX_LIBRARY:raise ValueError('Prefab library limit reached (256)')
    seen=set()
    for p in items:
        validate(p);key=p.get('id')
        if not isinstance(key,str) or not key or key in seen:raise ValueError('Invalid or duplicate prefab ID')
        seen.add(key)

def save_library(path,items):
    check_library(items);data=encode(dict(version=1,prefabs=items))
    if len(data.encode())>MAX_BYTES:raise ValueError('Prefab library exceeds 32 MB')
    atomic_text(path,data)

def new_entry(p):return dict(validate(p),id=uuid.uuid4().hex)

def import_prefab(path):
    data=read_json(path)
    if not isinstance(data,dict) or data.get('version')!=1:raise ValueError('Unsupported prefab file')
    return new_entry(data.get('prefab'))

def export_prefab(path,p):
    validate(p);atomic_text(path,encode(dict(version=1,prefab={k:v for k,v in p.items() if k!='id'})))
