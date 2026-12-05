"""Winning placed actors indexed by location and stable owner/record identity."""
import math
import mmap
from collections import defaultdict
from pathlib import Path
from core import HEADER, Rec, U, fields, string, walk, record, COMP
from location_sources import identity, check_sources
from dlc import SLOTS

ACTORS={'NPC_','CREA','LVLN','LVLC'}


def key_for(pair):
    return f'resident:{pair[0]}:{pair[1]:06X}'


def read_records(buf, groups, types, start=0, end=None, parents=()):
    end=len(buf) if end is None else end
    while start<end:
        tag,size=U('<4sI',buf,start)
        if tag==b'GRUP':
            label,kind=U('<4si',buf,start+8)
            if size<24 or start+size>end:raise ValueError('Malformed actor group')
            if kind or label in groups:
                yield from read_records(buf,groups,types,start+24,start+size,parents+((kind,label),))
            start+=size
        else:
            stop=start+24+size
            if stop>end:raise ValueError('Malformed actor record')
            if tag in types:
                _,_,flags,num,_,ver,_=HEADER.unpack_from(buf,start)
                yield Rec(tag.decode(),num,flags,ver,bytes(buf[start+24:stop]),parents)
            start=stop


def build(master):
    bases={}; refs={}
    paths=getattr(master,'location_sources',[(master.path,('falloutnv.esm',))])
    grid=getattr(master,'mojave_cells',{})
    main=getattr(master,'mojave',None)
    definitions={t.encode() for t in ACTORS}
    for path,ctx in paths:
        with Path(path).open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as buf:
            for r in read_records(buf,definitions,definitions):
                pair=identity(r.id,ctx)
                if r.flags&32:bases.pop(pair,None)
                elif pair:bases[pair]=(r,ctx)
    for path,ctx in paths:
        with Path(path).open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as buf:
            for r in read_records(buf,{b'CELL',b'WRLD'},{b'ACHR',b'ACRE',b'REFR'}):
                pair=identity(r.id,ctx)
                if not pair:continue
                refs.pop(pair,None)
                if r.flags&32:continue
                tags=r.fields()
                if len(tags.get('NAME',b''))!=4 or len(tags.get('DATA',b''))!=24:continue
                base=identity(U('<I',tags['NAME'])[0],ctx)
                if r.typ=='REFR' and base not in bases:continue
                x,y,z,_,_,angle=U('<6f',tags['DATA'])
                if not all(map(math.isfinite,(x,y,z,angle))):continue
                parent=next((identity(U('<I',label)[0],ctx) for kind,label in r.path if kind==6),None)
                world=next((identity(U('<I',label)[0],ctx) for kind,label in r.path if kind==1),None)
                if world:
                    if not main or world!=('falloutnv.esm',main.id):continue
                    cell=grid.get((math.floor(x/4096),math.floor(y/4096)))
                    if not cell:continue
                    cid=cell.id
                elif parent and parent[0] in SLOTS:cid=SLOTS[parent[0]]<<24|parent[1]
                else:continue
                refs[pair]=(cid,base,string(tags.get('EDID',b'')),x,y,z,math.degrees(angle)%360)
    by_cell=defaultdict(dict);by_key={}
    for pair,(cid,base,ed,x,y,z,angle) in refs.items():
        if base not in bases:continue
        r,ctx=bases[base];tags=r.fields()
        name=string(tags.get('FULL',b'')) or string(tags.get('EDID',b'')) or r.typ
        key=key_for(pair)
        d=dict(name=name,edid=ed or f'{name} {pair[1]:06X}',placement=dict(world=-1,cell=cid,x=x,y=y,z=z,angle=angle),
               owner=list(pair),definition=list(base),kind=r.typ,model=string(tags.get('MODL',b'')))
        by_cell[cid][key]=d;by_key[key]=d
    return by_cell,by_key,bases


def index(master):
    if not hasattr(master,'placed_population'):master.placed_population=build(master)
    return master.placed_population


def local(master,cid):
    return index(master)[0].get(cid,{}) if master is not None else {}


def resident(world,master,key):
    from narrative import state
    if not key or not key.startswith('resident:'):return state(world)['npcs'].get(key,{})
    d=index(master)[1].get(key) if master else None
    if not d:return {}
    return dict(d,patrol=state(world).get('resident_patrols',{}).get(key))


def owners(master,base,ancestors=()):
    """Resolve leveled actors and the template that actually supplies AI packages."""
    if base in ancestors:raise ValueError('Cyclic actor template in patrol assignment')
    entry=index(master)[2].get(base)
    if not entry:raise ValueError('Patrol actor definition is missing')
    r,ctx=entry;tags=r.fields();children=[]
    if r.typ in ('LVLN','LVLC'):
        children=[identity(U('<I',v,4)[0],ctx) for t,v in fields(r.data()) if t=='LVLO' and len(v)>=8]
    elif len(tags.get('ACBS',b''))>=24 and U('<H',tags['ACBS'],22)[0]&32 and len(tags.get('TPLT',b''))==4:
        children=[identity(U('<I',tags['TPLT'])[0],ctx)]
    else:return {base}
    if not children:raise ValueError('Patrol spawn has no actor entries.')
    return set().union(*(owners(master,c,ancestors+(base,)) for c in children))


def bindings(master,routes):
    for key,route in routes.items():
        d=index(master)[1].get(key)
        if not d or route['location']!=[-1,d['placement']['cell']]:raise ValueError('Patrol actor was removed or moved by the loaded game files: '+key)
        yield d,route,owners(master,tuple(d['definition']))


def contexts(master,routes):
    from original_scenery import sources
    from original_locations import persistent_sources
    from dlc import master_names
    if routes:check_sources(master)
    slots={v.lower():k for k,v in master_names(master).items()}
    for d,route,targets in bindings(master,routes):
        cid=route['location'][1]
        _,src=sources(master,cid)
        for _,ctx in src:yield ctx
        if cid not in master.interiors:
            for _,ctx in persistent_sources(master,cid)[2]:yield ctx
        refslot=slots[d['owner'][0]]
        if refslot:yield [0,*[v for v in getattr(master,'location_dependencies',{}).get(refslot,[]) if v!=0],refslot]
        for base in targets:
            _,ctx=index(master)[2][base]
            yield [slots[n] for n in ctx]


def publish(nodes,world,master,lookup,form,add,add_name,routes):
    from narrative import condition
    from ftt.actors.patrol import emit
    from dlc import master_names
    from multiworld_export import take_record
    slots={v.lower():lookup[k] for k,v in master_names(master).items() if k in lookup}
    def number(pair):return slots[pair[0]]<<24|pair[1]
    additions=defaultdict(list)
    for d,route,targets in bindings(master,routes):
        package=emit(nodes,route,world,master,lookup,form,add,add_name,condition(136,number(d['owner']),1))
        for base in targets:additions[base].append(package)
    for base,packages in additions.items():
        r,ctx=index(master)[2][base]
        if [slots[n] for n in ctx]!=list(range(len(ctx))):raise ValueError('Patrol actor master order changed')
        num=number(base)
        current=take_record(nodes,num)
        if current:r=next(walk(current))
        parts=list(fields(r.data()))
        pos=next((i for i,(t,_) in enumerate(parts) if t=='AIDT'),None)
        if pos is None:raise ValueError('Missing AI data for '+str(base))
        parts[pos+1:pos+1]=packages
        add(r.typ,[record(r.typ,num,parts,r.flags&~COMP,r.version)])
