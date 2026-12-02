"""Project-first travel index and validated edits using the existing door-link schema."""
import copy, math
from interiors import validate
from ftt.travel.door_network import is_travel_door


def door_rows(world, master, cell):
    rows=[]
    for o in cell['objects']:
        e=master.entries.get(o['base']) if master else None
        if is_travel_door(e) or o.get('link'):
            rows.append((o,e))
    return sorted(rows,key=lambda r:(bool(r[0].get('link')),r[0]['slot']))


def locations(world, master, query='', status='All locations'):
    from ftt.travel.door_network import pairs
    linked_pairs=pairs(world);result=[]
    for cell in world.interiors:
        doors=door_rows(world,master,cell); linked=sum(bool(o.get('link') or o.get('original_home_link')) or (cell['slot'],o['slot']) in linked_pairs for o,e in doors)
        text=' '.join([cell['name'],cell['edid']]+[f"{getattr(e,'edid','')} {getattr(e,'name','')} {(o.get('link') or {}).get('label','')}" for o,e in doors]).casefold()
        if not all(q in text for q in query.casefold().split()):continue
        if status=='Unconnected' and linked:continue
        if status=='Connected' and not linked:continue
        if status=='Has unlinked doors' and not any(not (o.get('link') or o.get('original_home_link')) and (cell['slot'],o['slot']) not in linked_pairs for o,e in doors):continue
        if status=='No doors placed' and doors:continue
        result.append((cell,len(doors),linked))
    return sorted(result,key=lambda r:(r[0]['name'].casefold(),r[0]['slot']))


def endpoints(world):
    return [(c,o,o['link']) for c in world.interiors for o in c['objects'] if o.get('link')]


def lookup(world, cell_slot, door_slot):
    c=next((c for c in world.interiors if c['slot']==cell_slot),None)
    o=next((o for o in c['objects'] if o['slot']==door_slot),None) if c else None
    return c,o


def set_link(world, master, cell_slot, door_slot, fields):
    """Atomic at the record level; the caller adds a project history entry."""
    c,o=lookup(world,cell_slot,door_slot)
    e=master.entries.get(o['base']) if o else None
    if fields is not None and not is_travel_door(e):raise ValueError('Choose a travel entrance, not a local interactive door.')
    if o is None:raise ValueError('Choose a placed door.')
    from ftt.travel.door_network import pairs
    cross={tuple(l[s][1:]) for l in getattr(world,'cross_links',[]) for s in ('a','b') if l[s][0]==getattr(world,'world_slot',0)}
    if (cell_slot,door_slot) in cross:raise ValueError('Disconnect this door in Project Explorer first.')
    if o.get('original_home_link'):raise ValueError('This door is connected to an original-game home. Edit it in Travel & connections.')
    if (cell_slot,door_slot) in pairs(world):raise ValueError('This door is connected to a placed door. Edit it in the door network.')
    old=copy.deepcopy(o.get('link'))
    if fields is not None:
        try:link={k:float(fields[k]) for k in ('x','y','offset','angle','distance')}
        except (ValueError,TypeError,KeyError):raise ValueError('Enter valid numerical coordinates, rotation and arrival distance.') from None
        label=str(fields.get('label','')).strip()
        if len(label)>100:raise ValueError('Entrance names must be 100 characters or fewer.')
        if label:link['label']=label
        for side in ('inside','outside'):
            if fields.get('reverse_'+side,False):link['reverse_'+side]=True
            if fields.get('turn_'+side,0):link['turn_'+side]=float(fields['turn_'+side])
        o['link']=link
    else:o.pop('link',None)
    try:validate(world)
    except (ValueError,TypeError,KeyError):
        if old is None:o.pop('link',None)
        else:o['link']=old
        raise
    return o


def warnings(world, cell, door, link):
    if not cell or not door:return []
    if not link:return ['No exterior entrance yet.']
    warnings=[]
    for c,o,l in endpoints(world):
        if (c['slot'],o['slot'])==(cell['slot'],door['slot']):continue
        if math.hypot(l['x']-link['x'],l['y']-link['y'])<64:
            warnings.append('Nearby entrance: '+c['name'])
    return warnings
