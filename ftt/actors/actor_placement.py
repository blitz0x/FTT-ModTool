"""Registry-backed actor placement without copying actor definitions into world assets.
Canonical IDs use the same reserved local range as the final registry compiler.
"""
from world_capacity import exterior_reference_id
TYPES={'NPC_':'ACHR','CREA':'ACRE','LVLN':'REFR','LVLC':'REFR'}
BASE=0x01700000

def is_actor_id(n):
    return type(n) is int and BASE+0x800<=n<0x01800000

def catalog(registry):
    from core import Entry
    from ftt.records.record_usage import labels
    return {BASE+k[1]:Entry(BASE+k[1],typ,name,'','', 'Custom project objects')
            for k,name,typ,_ in labels(registry) if k[0]=='project' and typ in TYPES}

def ids(world):return set(catalog(world.record_registry))

def validate(world,registry=None):
    from world_records import entries_used
    valid=set(catalog(world.record_registry if registry is None else registry))
    for n in entries_used(world):
        if is_actor_id(n) and n not in valid:raise ValueError(f'Placed actor definition {n:08X} is missing; restore it or remove its placements.')

def reference_type(typ):return TYPES.get(typ,'REFR')

def placeable(entry):
    from core import BASE_TYPES
    return entry.typ in BASE_TYPES or (entry.typ in TYPES and is_actor_id(entry.id))

def verify_export(records,slot,registry):
    """Verify each generated actor reference resolves to its actual registry definition."""
    from core import U
    records=list(records)
    expected={(slot<<24)|(n&0xffffff):e.typ for n,e in catalog(registry).items()}
    actual={r.id:r.typ for r in records}
    for r in records:
        if r.typ not in ('REFR','ACHR','ACRE'):continue
        b=r.fields().get('NAME',b'')
        if len(b)!=4:continue
        n=U('<I',b)[0]
        if n>>24!=slot or not is_actor_id(0x01000000|(n&0xffffff)):continue
        if n not in expected or actual.get(n)!=expected[n] or r.typ!=reference_type(expected[n]):raise ValueError(f'Unresolved or incompatible placed actor {n:08X}')

def apply_zones(nodes,world,slot,existing,lookup=None,m=None):
    """Apply assigned location encounter zones to generated actor placements.
    Resolve after final relocation; never modify original placed references.
    """
    from multiworld import worlds
    from world_allocation import canonical_id
    from interiors import object_id
    from core import P,fields,walk,record
    from multiworld_export import Group
    placements={}
    def add(o,ref,zone):
        if not is_actor_id(o['base']) or not zone:return
        from location_environment import resolve
        n=resolve(zone,'ECZN',slot,existing,lookup or {0:0},m)
        placements[(slot<<24)|(ref&0xffffff)]=n
    for index,v in worlds(world).items():
        for o in v.objects:add(o,canonical_id(world,index,exterior_reference_id(o['slot'])),v.environment.get('encounter'))
        for c in v.interiors:
            for o in c['objects']:add(o,canonical_id(world,index,object_id(c,o)),c.get('environment',{}).get('encounter'))
    def visit(items):
        for i,node in enumerate(items):
            if isinstance(node,Group):visit(node.children);continue
            r=next(walk(node))
            if r.id not in placements:continue
            zone=placements.pop(r.id)
            parts=list(fields(r.data()));j=next(j for j,(k,b) in enumerate(parts) if k=='NAME')
            parts.insert(j+1,('XEZN',P('<I',zone)))
            items[i]=record(r.typ,r.id,parts,r.flags,r.version)
    if placements:visit(nodes)
    if placements:raise ValueError('Missing actor placement for encounter zone')

def marker(canvas,cam,entry,position,tag,selected=False,ghost=False):
    if not entry or entry.typ not in TYPES or not is_actor_id(entry.id):return
    x,y=cam.project(*position)[:2]
    if not (-20<x<cam.width+20 and -20<y<cam.height+20):return
    label={'CREA':'Creature','NPC_':'NPC','LVLN':'NPC spawn','LVLC':'Creature spawn'}[entry.typ]
    color='#f9cb80' if selected else '#85cbe9' if ghost else '#d8a2e8' if entry.typ in ('LVLN','LVLC') else '#83d7b4'
    canvas.create_oval(x-9,y-9,x+9,y+9,outline=color,width=2,tags=tag)
    canvas.create_line(x-4,y,x+4,y,fill=color,tags=tag);canvas.create_line(x,y-4,x,y+4,fill=color,tags=tag)
    canvas.create_text(x+13,y-12,anchor='w',text=label+' · '+entry.edid,fill=color,tags=tag)
