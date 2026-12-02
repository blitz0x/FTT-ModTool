"""Stable original-game location identities and explicit or edited project contents.
Original NPC placements use world=-1 and the actual base-game CELL FormID.
Merely browsing a location never creates a project modification.
"""
import math
import re
from collections import defaultdict
from core import fid,record,COMP

ORIGINAL=-1

def landmarks(master):
    """Read-only map landmarks, resolved by their actual world coordinates."""
    if not master:return {}
    cached=getattr(master,'_original_landmarks',None)
    if cached is not None:return cached
    result=defaultdict(list)
    cells=getattr(master,'mojave_cells',{})
    for name,x,y in getattr(master,'mojave_markers',[]):
        xy=(math.floor(x/4096),math.floor(y/4096))
        if xy in cells and (name,x,y) not in result[xy]:result[xy].append((name,x,y))
    # Named CELL records also help where no map marker is defined.
    for xy,r in cells.items():
        e=getattr(master,'entries',{}).get(r.id)
        if e:
            name=(e.name or e.edid).strip()
            if name and not re.fullmatch(r'(?:wilderness|wasteland(?:nv)?|cell|unnamed|mojave)[_\s\d,()\-]*',name,re.I) and not result.get(xy):
                result[xy].append((name,(xy[0]+.5)*4096,(xy[1]+.5)*4096))
    result={xy:tuple(sorted(items,key=lambda v:(v[0].casefold(),v[1],v[2]))) for xy,items in result.items()}
    try:master._original_landmarks=result
    except (AttributeError,TypeError):pass
    return result

def exterior_title(master,xy):
    names=list(dict.fromkeys(v[0] for v in landmarks(master).get(xy,())))
    return ' / '.join(names)+f'  ({xy[0]}, {xy[1]})' if names else f'Mojave ({xy[0]}, {xy[1]})'

def search_text(master,cid,entry):
    name,kind,xy,_=entry;e=getattr(master,'entries',{}).get(cid)
    return ' '.join((name,kind,f'{cid:08X}',e.edid if e else '',e.name if e else '',e.source if e else '',f'{xy[0]},{xy[1]} {xy[0]} {xy[1]}' if xy is not None else '')).casefold()

def browse_status(master,cid,entry):
    """Cheap advisory status, not an export guard. Actions recheck sources."""
    if not scenery_ready_hint(master,cid,entry):return 'Preview only'
    available={0,*getattr(master,'location_master_names',{}),*getattr(master,'sources',{})}
    ctx=getattr(master,'scenery_cells',{}).get(cid,(None,getattr(master,'location_contexts',{}).get(cid,[0])))[1]
    if any(s not in available for s in ctx):return 'Preview only'
    if entry[2] is not None and any(s not in available for s in getattr(master,'scenery_world',(None,[0]))[1]):return 'Preview only'
    # Official DLC and compatible profile CELL overrides are eligible. The
    # definitive source/context validation happens before editing and export.
    return 'NPC placement ready'

def scenery_ready_hint(master,cid,entry):
    if cid in getattr(master,'scenery_deleted',set()):return False
    if cid in getattr(master,'location_blocked',{}) and cid not in getattr(master,'scenery_cells',{}):return False
    if entry[2] is not None and getattr(master,'scenery_world_deleted',False):return False
    return True

def catalog(master):
    if not master:return {}
    # The master is replaced whenever the game/profile index is reloaded.
    cached=getattr(master,'_original_location_catalog',None)
    if cached is not None:return cached
    result={}
    for cid,r in getattr(master,'interiors',{}).items():
        e=getattr(master,'entries',{}).get(cid);name=(e.name or e.edid) if e else f'CELL {cid:08X}'
        result[cid]=(name,'Interior',None,r)
    for xy,r in getattr(master,'mojave_cells',{}).items():
        result[r.id]=(exterior_title(master,xy),'Exterior',xy,r)
    try:master._original_location_catalog=result
    except (AttributeError,TypeError):pass
    return result

def title(master,cid):
    return catalog(master).get(cid,(f'CELL {cid:08X}',))[0]

def checked(master,cid):
    from original_scenery import sources
    v,records=sources(master,cid)
    available={0,*getattr(master,'location_master_names',{}),*getattr(master,'sources',{})}
    for _,ctx in records:
        if any(s not in available for s in ctx):raise ValueError('Original location requires a missing master; reload game data.')
    return v

def validate_position(master,cid,x,y,z,angle):
    v=checked(master,cid)
    if not all(math.isfinite(n) and abs(n)<1e8 for n in (x,y,z,angle)):raise ValueError('Invalid original-game coordinates')
    if v[2] is not None and (math.floor(x/4096),math.floor(y/4096))!=v[2]:raise ValueError('NPC coordinates must be inside the selected Mojave cell. Use absolute game coordinates.')
    return v

def npc_contexts(world,master):
    from narrative import state
    from original_scenery import sources
    ids=getattr(world,'_export_npc_cells',None)
    if ids is None:ids={p['cell'] for d in state(world)['npcs'].values() if (p:=d.get('placement')) and p['world']==ORIGINAL} | __import__('ftt.actors.npc_schedule', fromlist=["*"]).original_ids(world)
    for cid in sorted(ids):
        checked(master,cid)
        _,records=sources(master,cid)
        for _,ctx in records:yield ctx
    persistent=getattr(world,'_export_persistent_npc_cells',None)
    if persistent is None:persistent=persistent_npc_cells(world)
    for cid in sorted(persistent):
        if catalog(master)[cid][2] is not None:
            _,_,ss=persistent_sources(master,cid)
            for _,ctx in ss:yield ctx

def persistent_sources(master,cid):
    """The persistent CELL owns actor references that must survive cell unload."""
    from original_scenery import sources
    from core import PERSIST
    v,records=sources(master,cid)
    if v[2] is None:raise ValueError('Choose an original outdoor location.')
    cell=getattr(master,'mojave_persistent',None)
    if cell is None:raise ValueError('The game world is missing its persistent cell. Reload the game data.')
    if cell.id in getattr(master,'scenery_deleted',set()):raise ValueError('The original world persistent cell is deleted or has an unsupported override.')
    winning=getattr(master,'scenery_cells',{}).get(cell.id)
    if winning is None and cell.id in getattr(master,'location_blocked',{}):raise ValueError('The original world persistent cell has an unsupported override.')
    source,ctx=winning or (cell,[0])
    if not source.flags&PERSIST:raise ValueError('The original world persistent cell is not persistent.')
    return cell.id,('Mojave persistent cell','Exterior',v[2],cell),[(source,list(ctx)),records[1]]

def ensure_persistent_cell(nodes,master,cid,lookup):
    from original_scenery import ensure_source_cell
    from multiworld_export import find_group,Group
    from core import U
    n,v,ss=persistent_sources(master,cid)
    target=ensure_source_cell(nodes,master,n,v,ss,lookup)
    # Keep the persistent CELL and its children before exterior blocks.
    parent=find_group(nodes,1,lookup[master.mojave.id>>24]<<24 | master.mojave.id&0xffffff)
    if parent is not None:
        cell_id=U('<I',target.label)[0]
        pair=[r for r in parent.children if r is target or (not isinstance(r,Group) and U('<I',r,12)[0]==cell_id)]
        parent.children=pair+[r for r in parent.children if r not in pair]
    return target


def persistent_npc_cells(world):
    from narrative import state
    s=state(world)
    targets={k for q in s['quests'].values() for row in q['objectives'] for k in row.get('targets',[])}
    return {p['cell'] for k,d in s['npcs'].items() if (p:=d.get('placement')) and p['world']==ORIGINAL and (d.get('companion') or k in targets or 'repair' in d.get('services',{}).get('entries',{}))}

def ensure_cell(nodes,master,cid,x,y,z,angle,lookup=None):
    from original_scenery import sources,ensure_source_cell
    validate_position(master,cid,x,y,z,angle)
    v,records=sources(master,cid)
    return ensure_source_cell(nodes,master,cid,v,records,lookup or {0:0})

# Explicitly included areas are project metadata, not CELL overrides. The
# saved label and grid keep them identifiable before game data is loaded.
def validate_areas(world):
    areas=world.original_areas
    if not isinstance(areas,dict):raise ValueError('Invalid original locations collection')
    for key,d in areas.items():
        if not isinstance(key,str) or not key.isdecimal() or str(int(key))!=key or not 0<int(key)<=0xffffffff or not isinstance(d,dict):raise ValueError('Invalid original location identity')
        if not isinstance(d.get('name'),str) or not d['name'].strip():raise ValueError('Invalid original location name')
        grid=d.get('grid')
        if grid is not None and (not isinstance(grid,list) or len(grid)!=2 or any(type(n)!=int for n in grid)):raise ValueError('Invalid original location grid')

def include(world,master,cid):
    v=catalog(master).get(cid)
    if v is None:raise ValueError('Original location is missing. Reload game data.')
    key=str(cid)
    if key in world.original_areas:return False
    world.original_areas={**world.original_areas,key:{'name':v[0],'grid':list(v[2]) if v[2] is not None else None}}
    return True

def exclude(world,cid):
    key=str(cid)
    if key not in world.original_areas:return False
    if any(d["cell"]==cid for d in world.map_markers.get("items",{}).values()):return False
    if world.original_areas[key].get('objects') or world.original_areas[key].get('overrides') or world.original_areas[key].get('environment') or world.original_areas[key].get('landscape'):return False
    world.original_areas={k:v for k,v in world.original_areas.items() if k!=key}
    return True

def has_changes(row):return bool(row.get('gates') or row.get('npcs') or row.get('moves') or row.get('objects') or row.get('environment') or row.get('landscape') or row.get('map_markers'))

def major_landmark(name):
    return name.strip().casefold() in {'goodsprings','novac','primm','the strip','new vegas strip','freeside','boulder city','nipton','jacobstown','nelson','camp mccarran','hoover dam','the fort','188 trading post','ncr correctional facility','black mountain','hidden valley','red rock canyon'}

def modified(world,master):
    from types import SimpleNamespace
    from world_gates import gates
    from narrative import state
    entries=defaultdict(lambda:{'gates':[],'npcs':[],'moves':0,'included':False})
    cat=catalog(master)
    by_xy=getattr(master,'mojave_cells',{})
    for k,d in world.original_areas.items():
        cid=int(k);v=cat.get(cid);xy=v[2] if v else d.get('grid')
        key=('mojave',*xy) if xy is not None else ('cell',cid)
        row=entries[key];row.update(cell=cid,included=True,saved_name=d['name'],objects=len(d.get('objects',{})),scenery_overrides=len(d.get('overrides',{})),environment=len(d.get('environment',{})),landscape=bool(d.get('landscape')));row['moves']+=row['scenery_overrides'];row['map_markers']=sum(d['cell']==cid for d in world.map_markers.get('items',{}).values())
    locations=[(world.world_slot,world),*((int(k),SimpleNamespace(route=v.get("route"),extra_gates=v.get("extra_gates",[]),arrival=v.get("arrival",{}))) for k,v in world.other_worlds.items())]
    for slot,w in sorted(locations):
        for g,q,_ in gates(w):
            if q.get('kind')=='mojave':
                xy=(math.floor(q['x']/4096),math.floor(q['y']/4096));cell=by_xy.get(xy);cid=cell.id if cell is not None else None;key=('mojave',*xy)
            else:cid=q['cell'];key=('cell',cid)
            row=entries[key];row['gates'].append((slot,g));row['moves']+=len(q.get('moves',{}));row['cell']=cid if cid is not None else row.get('cell')
    for k,d in state(world)['npcs'].items():
        p=d.get('placement')
        if not p or p['world']!=ORIGINAL:continue
        cid=p['cell'];v=cat.get(cid);xy=v[2] if v else p.get('grid')
        key=('mojave',*xy) if xy is not None else ('cell',cid)
        row=entries[key];row['npcs'].append(k);row['cell']=cid
    for key,row in entries.items():
        row['name']=exterior_title(master,(key[1],key[2])) if key[0]=='mojave' else cat.get(key[1],(f'CELL {key[1]:08X}',))[0]
        if row.get('saved_name') and row['cell'] not in cat:row['name']=row['saved_name']
        row['kind']='Exterior' if key[0]=='mojave' else 'Interior'
    return dict(sorted(entries.items()))
