"""Project-owned interior cells and stable, reciprocal exterior door references."""
from world_capacity import MAX_INTERIORS, MAX_INTERIOR_OBJECTS, interior_reference_id
import math,re
from collections import defaultdict
MAX_CELLS=MAX_INTERIORS; MAX_OBJECTS=MAX_INTERIOR_OBJECTS; EXTENT=8192  # legacy/default guide area, not a universal coordinate limit
MAX_EXTENT=262144

def extent(cell=None):
    value=cell.get('extent',EXTENT) if cell is not None else EXTENT
    if type(value)!=int or not EXTENT<=value<=MAX_EXTENT or value%128:
        raise ValueError('Interior extent must be 8192–262144 units in increments of 128.')
    return value

def location_extent(world,slot):
    cell=next((c for c in world.interiors if c['slot']==slot),None)
    if cell is None:raise ValueError('Interior no longer exists.')
    return extent(cell)

def expand(cell,value):
    current=extent(cell);new=extent({'extent':value})
    if new<current:raise ValueError('Interior expansion cannot shrink the existing construction area.')
    if new==current:return False
    cell['extent']=new
    if cell.get('navigation') is not None:cell['navigation']=dict(cell['navigation'],extent=new)
    # Existing coordinates, navigation geometry and FormIDs do not change.
    return True

def required_extent(objects,spawn):
    largest=max([0,*spawn[:2],*(o[k] for o in objects for k in ('x','y'))])
    return extent({'extent':max(EXTENT,(math.floor(largest/128)+1)*128)})

def cell_id(c):return 0x01004000+c['slot']
def marker_id(c):return 0x01004100+c['slot']
def object_id(c,o):return interior_reference_id(c['slot'],o['slot'])
def exterior_id(c,o):return interior_reference_id(c['slot'],o['slot'],generated=True)
def free_slot(items,limit):
    used={o['slot'] for o in items}
    for i in range(limit):
        if i not in used:return i
    raise ValueError(f'No free editing slots remain (capacity {limit:,}).')
def new_cell(world,name):
    slot=free_slot(world.interiors,MAX_CELLS)
    return dict(slot=slot,name=name,edid=f'{world.edid}_Interior{slot+1:02}',objects=[],spawn=[4096.,4096.,8.,0.],ambient=96)
def finite(v):return type(v) in (int,float) and math.isfinite(v)
def validate(world):
    if not isinstance(world.interiors,list) or len(world.interiors)>MAX_CELLS:raise ValueError('Invalid interior list')
    used=set(); names={world.edid.lower(),(world.edid+'_Arrival').lower()}
    names.update(f'{world.edid}_C{x:02}_{y:02}'.lower() for x in range(world.size) for y in range(world.height_cells))
    for c in world.interiors:
        s=c['slot']; ed=c['edid']; name=c['name']; boundary=extent(c)
        if type(s)!=int or not 0<=s<MAX_CELLS or s in used:raise ValueError('Invalid interior slot')
        used.add(s)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}',ed) or ed.lower() in names:raise ValueError('Invalid or duplicate interior Editor ID')
        names.add(ed.lower())
        if not isinstance(name,str) or not name.strip() or len(name)>255:raise ValueError('Invalid interior name')
        if type(c['ambient'])!=int or not 0<=c['ambient']<=255:raise ValueError('Invalid interior ambient light')
        sp=c['spawn'];
        if len(sp)!=4 or not all(map(finite,sp)) or not all(0<=v<boundary for v in sp[:2]) or abs(sp[2])>100000:raise ValueError('Invalid interior arrival')
        if any(type(c.get(k,False)) is not bool for k in ('navigation_export','navigation_door_links')):raise ValueError('Invalid interior navigation export option')
        if 'navigation' in c:
            from ftt.navigation.interior_navigation import validate_saved as validate_nav
            validate_nav(c['navigation'],extent=boundary)
        if len(c['objects'])>MAX_OBJECTS:raise ValueError('Too many interior objects')
        slots=set()
        for o in c['objects']:
            s=o['slot']; b=o['base']
            if type(s)!=int or not 0<=s<MAX_OBJECTS or s in slots or type(b)!=int or not 0<b<=0xffffffff:raise ValueError('Invalid interior object identity')
            slots.add(s)
            vals=[o['x'],o['y'],o['offset'],o['scale'],o['angle'],o.get('angle_x',0),o.get('angle_y',0)]
            if not all(map(finite,vals)) or not(0<=vals[0]<boundary and 0<=vals[1]<boundary and abs(vals[2])<=100000 and .01<=vals[3]<=10):raise ValueError('Invalid interior transform')
            if o.get('link') is not None:
                l=o['link'];vs=[l[k] for k in ('x','y','offset','angle','distance')]
                if not all(map(finite,vs)) or not(0<=vs[0]<world.size*4096 and 0<=vs[1]<world.height_cells*4096 and abs(vs[2])<=100000 and 16<=vs[4]<=2048):raise ValueError('Invalid exterior door location')
                for xx,yy,aa,limit,side in [(o['x'],o['y'],o['angle'],boundary,'inside'),(l['x'],l['y'],l['angle'],world.size*4096,'outside')]:
                    reverse=l.get('reverse_'+side,False);turn=l.get('turn_'+side,0)
                    if type(reverse)!=bool or type(turn) not in (int,float) or turn not in (0,180):raise ValueError('Invalid generated door arrival settings')
                    a=math.radians(aa);d=-l['distance'] if reverse else l['distance']
                    if not(0<=xx+d*math.sin(a)<limit and 0<=yy-d*math.cos(a)<(world.extent[1] if side=='outside' else limit)):raise ValueError('Door arrival offset extends beyond the editable area')
                if o.get('angle_x',0) or o.get('angle_y',0):raise ValueError('Linked doors must remain upright')

def base_ids(world):return [o['base'] for c in world.interiors for o in c['objects']]
def build(world,master,r,persistent,route_parts,door_fields=None):
    door_fields=door_fields or {}
    from core import z,P,fid,group,PERSIST,BASE_TYPES
    blocks=defaultdict(lambda:defaultdict(list))
    for b,s,records in route_parts or []:blocks[b][s].extend(records)
    known={e.edid.lower() for e in master.entries.values() if e.edid}
    for c in world.interiors:
        if c['edid'].lower() in known:raise ValueError('Interior Editor ID already exists: '+c['edid'])
        cid=cell_id(c); lights=c['ambient']; lighting=P('<4B4B4Bffiifff',lights,lights,lights,0,80,80,80,0,0,0,0,0,0.,30000.,0,0,1.,30000.,1.)
        cell=r('CELL',cid,[('EDID',z(c['edid'])),('FULL',z(c['name'])),('DATA',b'\x01'),('XCLL',lighting),('LTMP',fid(0)),('LNAM',fid(0))])
        x,y,h,a=c['spawn']; temp=[r('REFR',marker_id(c),[('EDID',z(c['edid']+'_Marker')),('NAME',fid(master.coc_marker())),('DATA',P('<6f',x,y,h,0,0,math.radians(a)))])]; per=[]
        for o in c['objects']:
            e=master.entries.get(o['base'])
            from ftt.actors.actor_placement import placeable,reference_type
            if not e or not placeable(e):raise ValueError('Missing interior asset: %08X'%o['base'])
            i=object_id(c,o); x,y,h=o['x'],o['y'],o['offset'];a=math.radians(o['angle']); link=o.get('link')
            parts=[('NAME',fid(o['base'])),('XSCL',P('<f',o['scale']))]
            if link:
                if e.typ!='DOOR':raise ValueError('Only DOOR assets may be linked')
                j=exterior_id(c,o); ex,ey=link['x'],link['y'];eh=world.height(ex,ey)+link['offset'];ea=math.radians(link['angle']);d=link['distance']
                from ftt.travel.landing_visual import transform
                arr=transform(ex,ey,eh,link['angle'],-d if link.get('reverse_outside') else d,link.get('turn_outside',0));inside=transform(x,y,h,o['angle'],-d if link.get('reverse_inside') else d,link.get('turn_inside',0))
                if not(0<=arr[0]<world.size*4096 and 0<=arr[1]<world.height_cells*4096 and 0<=inside[0]<extent(c) and 0<=inside[1]<extent(c)):raise ValueError('Door arrival offset extends beyond the editable area')
                parts.append(('XTEL',P('<I6fI',j,*arr,0)))
                persistent.append(r('REFR',j,[('NAME',fid(o['base'])),('XSCL',P('<f',o['scale'])),('XTEL',P('<I6fI',i,*inside,0)),('DATA',P('<6f',ex,ey,eh,0,0,ea))],PERSIST))
            xtel=door_fields.get((c['slot'],o['slot']))
            if xtel:
                if e.typ!='DOOR':raise ValueError('Only doors can have teleport links')
                parts.append(('XTEL',xtel))
            parts.append(('DATA',P('<6f',x,y,h,math.radians(o.get('angle_x',0)),math.radians(o.get('angle_y',0)),a)))
            (per if link or xtel else temp).append(r(reference_type(e.typ),i,parts,PERSIST if link or xtel else 0))
        if c.get('navigation_export'):
            from ftt.navigation.interior_nav_export import build as build_nav,nav_id
            parts,_=build_nav(c,getattr(master,'nav_version',12));temp.append(r('NAVM',nav_id(c),parts))
        children=([group(8,cid,*per)] if per else [])+[group(9,cid,*temp)]
        low=cid&0xffffff;blocks[low%10][(low//10)%10].extend([cell,group(6,cid,*children)])
    return group(0,'CELL',*(group(2,b,*(group(3,s,*cells) for s,cells in sorted(subs.items()))) for b,subs in sorted(blocks.items())))

def verify_export(world,master,recs):
    """Check the exact record IDs and grouping of every generated indoor asset."""
    from core import U,fid,PERSIST,z
    by_id={r.id:r for r in recs}
    from ftt.travel.door_network import pairs
    direct=pairs(world);nav_reports=[]
    for c in world.interiors:
        cid=cell_id(c);r=by_id[cid];d=r.fields()
        if r.typ!='CELL' or d['DATA']!=b'\1' or d['EDID']!=z(c['edid']) or 'XCLC' in d or len(d['XCLL'])!=40 or tuple(k for k,_ in r.path)!=(0,2,3):raise ValueError('Interior CELL validation failed')
        if c.get('navigation_export'):
            from ftt.navigation.interior_nav_export import build as build_nav,nav_id
            nav=by_id.get(nav_id(c));parts,report=build_nav(c,getattr(master,'nav_version',12));nav_reports.append(report)
            if not nav or nav.typ!='NAVM' or nav.fields()!=dict(parts) or nav.path[-2:]!=((6,fid(cid)),(9,fid(cid))):raise ValueError('Interior NAVM validation failed')
        mk=by_id[marker_id(c)]
        if mk.path[-2:]!=((6,fid(cid)),(9,fid(cid))) or U('<I',mk.fields()['NAME'])[0]!=master.coc_marker():raise ValueError('Interior arrival validation failed')
        for o in c['objects']:
            rr=by_id[object_id(c,o)];dd=rr.fields();linked=bool(o.get('link')) or (c['slot'],o['slot']) in direct
            if rr.path[-2:]!=((6,fid(cid)),(8 if linked else 9,fid(cid))) or U('<I',dd['NAME'])[0]!=o['base'] or bool(rr.flags&PERSIST)!=linked:raise ValueError('Interior reference validation failed')
            if o.get('link'):
                j=exterior_id(c,o);other=by_id[j];od=other.fields()
                if other.path[-2:]!=((6,fid(0x01000801)),(8,fid(0x01000801))) or not other.flags&PERSIST or U('<I',dd['XTEL'])[0]!=j or U('<I',od['XTEL'])[0]!=rr.id:raise ValueError('Interior door link validation failed')

    return nav_reports
