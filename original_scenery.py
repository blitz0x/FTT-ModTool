"""Project-owned edits to original cells. Source records are never changed on disk."""
import math
from copy import deepcopy
from core import BASE_TYPES,COMP,P,U,fid,fields,record,walk,node_count,z,string
START=0x700000
LIMIT=0x800000
KEYS=('x','y','offset','angle','angle_x','angle_y','scale')

def edits(w):
    return any(a.get('objects') or a.get('overrides') or a.get('environment') or a.get('landscape') for a in w.original_areas.values()) or any(d['cell'] is not None for d in w.map_markers.get('items',{}).values())

def validate(w):
    ids=set()
    for a in w.original_areas.values():
        from original_landscape import validate as validate_landscape
        validate_landscape(a)
        n=a.get('next_object',START)
        if type(n)!=int or not START<=n<=LIMIT:raise ValueError('Invalid scenery allocator')
        for name in ('objects','overrides'):
            table=a.get(name,{})
            if not isinstance(table,dict):raise ValueError('Invalid original scenery collection')
            for k,o in table.items():
                if not isinstance(k,str) or not k.isdecimal() or str(int(k))!=k or not isinstance(o,dict):raise ValueError('Invalid scenery identity')
                n=int(k)
                if name=='objects':
                    if not START<=n<LIMIT or n in ids or type(o.get('base'))!=int or not 0<o['base']<=0xffffffff:raise ValueError('Invalid new scenery ID or base')
                    ids.add(n)
                    from world_records import is_custom
                    if is_custom(o['base']) and 'variant_token' not in w.custom_records.get(str(o['base']),{}):raise ValueError('Original scenery requires a shared project asset variant: '+format(o['base'],'08X'))
                elif not 0<n<0x1000000:raise ValueError('Only safe base-game reference overrides are supported')
                if not all(type(o.get(t)) in (int,float) and math.isfinite(o[t]) and abs(o[t])<1e8 for t in KEYS) or not .01<=o['scale']<=100:raise ValueError('Invalid scenery transform')
                if type(o.get('disabled',False))!=bool:raise ValueError('Invalid scenery visibility')
                if o.get('arrival_marker'):
                    from ftt.gameplay.script_references import token,PREFIX
                    if name!='objects' or o.get('disabled') or not token(o.get('script_uid')).startswith(PREFIX):raise ValueError('Invalid private arrival marker')

def allocate(w):
    # Monotonic within the saved project, including deletions.
    high=max((a.get('next_object',START) for a in w.original_areas.values()),default=START)
    high=max(high,max((int(k)+1 for a in w.original_areas.values() for k in a.get('objects',{})),default=START))
    if high>=LIMIT:raise ValueError('Original scenery ID range exhausted')
    return str(high)

def sources(m,cid):
    from original_locations import catalog
    from location_sources import check_sources
    check_sources(m);v=catalog(m).get(cid)
    if not v:raise ValueError('Original location is missing. Reload game data.')
    if cid in getattr(m,'scenery_deleted',set()):raise ValueError('The winning cell is deleted or has an unsupported group.')
    cell,ctx=getattr(m,'scenery_cells',{}).get(cid,(v[3],getattr(m,'location_contexts',{}).get(cid,[0])))
    if cid in getattr(m,'location_blocked',{}) and cid not in getattr(m,'scenery_cells',{}):raise ValueError('Cannot safely preserve the winning CELL override from '+str(m.location_blocked[cid])+'.')
    result=[(cell,list(ctx))]
    if v[2] is not None:
        if not m.mojave or getattr(m,'scenery_world_deleted',False):raise ValueError('Mojave worldspace unavailable.')
        wr,wctx=getattr(m,'scenery_world',(m.mojave,[0]));result.append((wr,list(wctx)))
    return v,result

def contexts(w,m):
    for k,a in w.original_areas.items():
        if a.get('objects') or a.get('overrides') or a.get('environment') or a.get('landscape'):
            _,ss=sources(m,int(k))
            for _,ctx in ss:yield ctx
            if a.get('grid') is not None and any(o.get('arrival_marker') for o in a.get('objects',{}).values()):
                from original_locations import persistent_sources
                _,_,ss=persistent_sources(m,int(k))
                for _,ctx in ss:yield ctx
    from ftt.travel.original_home_links import links
    from original_locations import persistent_sources
    from ftt.travel.map_markers import active as active_markers
    for _,d in active_markers(w):
        if d["cell"] is not None:
            _,_,ss=persistent_sources(m,d["cell"])
            for _,ctx in ss:yield ctx
    for _,_,_,_,l in links(w):
        _,_,ss=persistent_sources(m,l['cell'])
        for _,ctx in ss:yield ctx

def allowed_base(m,base):
    e=m.entries.get(base)
    return bool(e and e.typ in BASE_TYPES and (base in getattr(m,'_original_variants',()) or (base>>24!=1 and (base>>24==0 or base>>24 in getattr(m,'sources',{})))))

def position(m,cid,o):
    v,_=sources(m,cid)
    if v[2] is not None and (math.floor(o['x']/4096),math.floor(o['y']/4096))!=v[2]:raise ValueError('Keep scenery inside the selected exterior cell.')
    return v

def movable_records(m,cid,refs=None,rs=None):
    from vanilla_interior import load_scene
    from original_locations import catalog
    v=catalog(m)[cid]
    if refs is None or rs is None:
        rs={};refs,_=load_scene(m,cid,rs,source=v[3],scenery=True)
    # Temporary base-game references only; avoid persistent, linked, scripted,
    # enable-parented, and source-local override payloads.
    allowed={}
    for o in refs:
        r=rs.get(o['ref'])
        if not r or not o['movable'] or r.flags&0x400 or r.path[-1][0]!=9 or r.id>>24:continue
        if set(r.fields())&{'XTEL','XESP','XOWN','XGLB','XRNK','XLOC','XTRG','XLRL','XAPR','XAPD','XEMI','XMBR','XLCM','XACT','XATO','XRTM'}:continue
        allowed[r.id]=r
    return allowed

def ensure_source_cell(nodes,m,cid,v,ss,lookup):
    from multiworld_export import Group,find_group,merge
    def local(n):
        if n>>24 not in lookup:raise ValueError('Missing original location master')
        return lookup[n>>24]<<24|n&0xffffff
    for _,ctx in ss:
        if any(s not in lookup for s in ctx) or [lookup[s] for s in ctx]!=list(range(len(ctx))):raise ValueError('Cannot preserve original CELL/WRLD master context')
    c=local(cid);cell,_=ss[0]
    raw=record('CELL',c,cell.data(),cell.flags&~COMP,cell.version)
    def existing_record(items,form):
        for n in items:
            if isinstance(n,Group):
                found=existing_record(n.children,form)
                if found is not None:return found
            elif U('<I',n,12)[0]==form:return n
    # Existing gate or NPC groups may already own the cell. Never duplicate
    # or replace a different record silently, including an existing WRLD.
    old=existing_record(nodes,c)
    if old is not None and old!=raw:raise ValueError('Conflicting original CELL override')
    if v[2] is not None:
        wr,_=ss[1];wid=local(m.mojave.id);worldraw=record('WRLD',wid,wr.data(),wr.flags&~COMP,wr.version)
        oldworld=existing_record(nodes,wid)
        if oldworld is not None and oldworld!=worldraw:raise ValueError('Conflicting original WRLD override')
    target=find_group(nodes,6,c)
    if target is not None:
        if old is None:raise ValueError('Original CELL group has no parent record')
        return target
    children=[raw,Group(6,fid(c))]
    for kind,label in reversed(v[3].path):
        if kind==1:children=[worldraw,Group(kind,fid(wid),children)]
        else:children=[Group(kind,label,children)]
    merge(nodes,children);target=find_group(nodes,6,c)
    if target is None:raise ValueError('Missing original location cell group')
    return target

def merge_into(blob,w,m):
    from multiworld_export import parse,merge,encode,Group,find_group,take_record
    from dlc import master_names
    from records import ORDER
    validate(w)
    from world_records import attach,is_custom
    m=attach(w,m);head=next(walk(blob));names=[string(v).lower() for k,v in fields(head.data()) if k=='MAST'];slot=len(names);lookup={s:names.index(n.lower()) for s,n in master_names(m).items() if n.lower() in names}
    def local(n):
        if is_custom(n):
            if n not in getattr(m,'_original_variants',()):raise ValueError('Missing shared project asset variant')
            target=slot<<24|n&0xffffff
            if target not in used:raise ValueError('Missing published project asset variant')
            return target
        if n>>24 not in lookup:raise ValueError('Missing original scenery master')
        return lookup[n>>24]<<24|n&0xffffff
    from ftt.travel.original_home_links import links,arrivals
    from world_allocation import local_id
    from original_locations import ensure_persistent_cell
    from interiors import object_id,cell_id
    from core import PERSIST
    home_links={(str(l['cell']),l['object']):(ws,c,o,l) for ws,_,c,o,l in links(w)}
    nodes=parse(blob);used={r.id for r in walk(blob) if r.id};nextid=U('<I',head.fields()['HEDR'],8)[0]
    for k,a in w.original_areas.items():
        if not (a.get('objects') or a.get('overrides') or a.get('environment') or a.get('landscape')):continue
        cid=int(k);v,ss=sources(m,cid);c=local(cid);cell,ctx=ss[0]
        if (v[2] is None)!=(a.get('grid') is None):raise ValueError('Original location type changed; review the saved area.')
        target=ensure_source_cell(nodes,m,cid,v,ss,lookup)
        if not (a.get('objects') or a.get('overrides') or a.get('landscape')):continue
        temp=next((g for g in target.children if isinstance(g,Group) and g.kind==9),None)
        if temp is None:temp=Group(9,fid(c));target.children.append(temp)
        if a.get('landscape'):
            from original_landscape import source,encode as encode_land
            land=source(m,cid)
            if land.id in used:raise ValueError('Conflicting original LAND override.')
            temp.children.append(encode_land(land,a['landscape'],m));used.add(land.id)
        def pose(o):return P('<6f',o['x'],o['y'],o['offset'],*(math.radians(o[t]) for t in ('angle_x','angle_y','angle')))
        for key,o in a.get('objects',{}).items():
            position(m,cid,o)
            if not allowed_base(m,o['base']):raise ValueError('Original scenery asset missing or unsupported')
            n=slot<<24|int(key)
            if n in used:raise ValueError('Original scenery FormID collision')
            used.add(n);nextid=max(nextid,int(key)+1)
            parts=[('NAME',fid(local(o['base']))),('XSCL',P('<f',o['scale'])),('DATA',pose(o))]
            link=home_links.get((k,key))
            if o.get('arrival_marker'):
                from ftt.travel.map_markers import heading_base
                if o['base']!=heading_base(m):raise ValueError('Invalid arrival marker base')
                dest=ensure_persistent_cell(nodes,m,cid,lookup) if v[2] is not None else target
                per=next((g for g in dest.children if isinstance(g,Group) and g.kind==8),None)
                if per is None:per=Group(8,dest.label);dest.children.insert(0,per)
                per.children.append(record('REFR',n,[('EDID',z(o['script_uid'])),*parts],PERSIST,cell.version))
            elif link:
                ws,room,inside,l=link
                if any(m.entries.get(v['base']) is None or m.entries[v['base']].typ!='DOOR' for v in (o,inside)):raise ValueError('Home links require two doors.')
                interior=(slot<<24)|local_id(w,ws,object_id(room,inside)&0xffffff);icell=(slot<<24)|local_id(w,ws,cell_id(room)&0xffffff)
                outside,arrival=arrivals(room,inside,l,o)
                raw=take_record(nodes,interior)
                if raw is None:raise ValueError('Home interior door missing from build.')
                r=next(walk(raw));ip=list(fields(r.data()))
                if 'XTEL' in dict(ip):raise ValueError('Home door is already linked.')
                ip.insert(-1,('XTEL',P('<I6fI',n,*outside,0)))
                def persistent(group):
                    per=next((g for g in group.children if isinstance(g,Group) and g.kind==8),None)
                    if per is None:per=Group(8,group.label);group.children.insert(0,per)
                    return per
                itarget=find_group(nodes,6,icell)
                if itarget is None:raise ValueError('Home interior cell missing from build.')
                persistent(itarget).children.append(record('REFR',interior,ip,r.flags|PERSIST,r.version))
                parts.insert(-1,('XTEL',P('<I6fI',interior,*arrival,0)))
                persistent(ensure_persistent_cell(nodes,m,cid,lookup)).children.append(record('REFR',n,parts,PERSIST,cell.version))
            else:temp.children.append(record('REFR',n,parts,0x800 if o.get('disabled') else 0,cell.version))
        if a.get('overrides'):
            allowed=movable_records(m,cid)
            for key,o in a['overrides'].items():
                position(m,cid,o);r=allowed.get(int(key))
                if r is None:raise ValueError('Original reference is no longer safe to edit: '+key)
                if r.id in used:raise ValueError('Conflicting original reference edit: '+key)
                used.add(r.id);parts=[(t,pose(o)+b[24:] if t=='DATA' else P('<f',o['scale']) if t=='XSCL' else b) for t,b in fields(r.data())]
                if 'XSCL' not in dict(parts):parts.insert(next(i for i,(t,b) in enumerate(parts) if t=='DATA'),('XSCL',P('<f',o['scale'])))
                temp.children.append(record('REFR',r.id,parts,(r.flags&~(COMP|0x800))|(0x800 if o.get('disabled') else 0),r.version))
    body=b''.join(encode(n) for n in sorted(nodes[1:],key=lambda n:ORDER.index(n.label.decode()) if isinstance(n,Group) and n.kind==0 and n.label.decode() in ORDER else len(ORDER)))
    h=[(k,P('<fII',U('<f',b)[0],node_count(body),nextid) if k=='HEDR' else b) for k,b in fields(head.data())];final=record('TES4',0,h,head.flags&~1,head.version)+body
    ids=[r.id for r in walk(final) if r.id]
    if len(ids)!=len(set(ids)):raise ValueError('Original scenery export contains duplicate records')
    return final


def preview_refs(w,cid,refs):
    """Overlay project scenery in other read-only location and NPC previews."""
    a=w.original_areas.get(str(cid),{});result=[]
    for o in refs:
        item=dict(o);override=a.get('overrides',{}).get(str(o['ref']))
        if override:item.update(override);item['movable']=False
        result.append(item)
    result.extend(dict(o,ref=-int(k),movable=False) for k,o in a.get('objects',{}).items())
    return result


def commit_area(app,cid,label,objects=None,overrides=None,next_object=None,landscape=None,environment=None):
    """One validated, undoable change shared by the original scene editors."""
    from copy import copy
    from app import OriginalAreasHistory
    from original_locations import include
    w=app.world;before=deepcopy(w.original_areas);candidate=copy(w);candidate.original_areas=deepcopy(before)
    include(candidate,app.game_master,cid);a=candidate.original_areas[str(cid)]
    if objects is not None:
        from ftt.gameplay.script_references import require_not_targeted
        old=a.get('objects',{})
        require_not_targeted(w,[o for k,o in old.items() if o.get('script_uid') and (k not in objects or objects[k].get('script_uid')!=o['script_uid'])])
        a['objects']=objects
    if overrides is not None:a['overrides']=overrides
    if next_object is not None:a['next_object']=next_object
    if landscape is not None:
        if landscape:a['landscape']=landscape
        else:a.pop('landscape',None)
    if environment is not None:
        if environment:a['environment']=environment
        else:a.pop('environment',None)
    validate(candidate)
    from location_environment import validate as validate_environment
    validate_environment(candidate)
    if candidate.original_areas==before:return False
    from ftt.travel.original_home_links import links,prune_missing,validate as validate_home
    if any(l['cell']==cid for _,_,_,_,l in links(w)):
        # A deleted outdoor door must also unlink its indoor partner in the same undo.
        candidate=deepcopy(candidate);prune_missing(candidate);validate_home(candidate)
        app.commit_scoped_world(label,candidate);app._original_area_changed();return True
    app.finish_edit();w.original_areas=candidate.original_areas;app.undo.append((label,OriginalAreasHistory(before)));del app.undo[:-app.HISTORY_LIMIT];app.redo.clear();app._original_area_changed();return True


def preview_transform(app,cid,old,out):
    """Resolve fresh winning references before editing; never trust a pick ID."""
    from preview_travel import editable_cell_refs
    if str(cid) not in app.world.original_areas:raise ValueError('Open the original cell in World Builder before editing.')
    refs,_,_,_,baseline=editable_cell_refs(app.world,cid,app.game_master)
    current=next((o for o in refs if o['ref']==old['ref']),None)
    if not current or not current['movable'] or current.get('disabled'):raise ValueError('Reference is protected or no longer available.')
    if any(current.get(k)!=old.get(k) for k in (*KEYS,'base','disabled')):raise ValueError('Object changed in another editor; select it again.')
    data={k:out[k] for k in KEYS};data['disabled']=current.get('disabled',False);position(app.game_master,cid,data)
    area=app.world.original_areas[str(cid)];ref=current['ref']
    if ref<0:
        table=deepcopy(area.get('objects',{}));table[str(-ref)]=dict(table[str(-ref)],**data,base=current['base']);return commit_area(app,cid,'Game Preview original object transform',objects=table)
    table=deepcopy(area.get('overrides',{}));source=baseline[ref]
    if all(abs(source.get(k,0)-data[k])<1e-5 for k in KEYS) and source.get('disabled',False)==data['disabled']:table.pop(str(ref),None)
    else:table[str(ref)]=data
    return commit_area(app,cid,'Game Preview original object transform',overrides=table)
