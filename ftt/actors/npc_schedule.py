"""Project-owned FNV AI packages. Native hourly schedules, ordered PKID stack.
Format: fopdoc FalloutNV PACK; xEdit wbDefinitionsFNV (POBA/POEA/POCA).
No runtime path simulation or compiled scripts are claimed.
"""
from world_capacity import terrain_cell_id
from core import P,fid,z
from multiworld import worlds,STRIDE
from world_allocation import local_id

TYPES={'Sleep':4,'Eat':3,'Wander':5,'Travel':6,'Sandbox':12,'Work (sandbox)':12}
DAYS={-1:'Every day',0:'Sunday',1:'Monday',2:'Tuesday',3:'Wednesday',4:'Thursday',5:'Friday',6:'Saturday',7:'Weekdays',8:'Weekends'}

def locations(w,m):
    from original_locations import catalog,modified
    result={'Near editor (spawn) location': ['spawn']}
    for slot,v in sorted(worlds(w).items()):
        for c in v.interiors:result[f'{v.name} [{slot}] / {c["name"]} [{c["slot"]}]']=['interior',slot,c['slot']]
        if v.draft_anchor:continue
        for y in range(v.height_cells):
            for x in range(v.size):result[f'{v.name} [{slot}] / Exterior cell {x}, {y}']=['exterior',slot,x,y]
    cats=catalog(m)
    included={r['cell'] for r in modified(w,m).values() if r.get('cell') is not None}
    for cid in sorted(included):
        if cid in cats:result[f'Original / {cats[cid][0]} [{cid:08X}]']=['original',cid]
    return result

def rows(d):return d.get('schedule',[])

def target_valid(t,w):
    if not isinstance(t,list) or not t:raise ValueError('Invalid AI package location')
    typ=t[0];length={'spawn':1,'interior':3,'exterior':4,'original':2}.get(typ) if isinstance(typ,str) else None
    if length!=len(t) or any(type(x)!=int for x in t[1:]):raise ValueError('Invalid AI package location')
    if typ=='spawn':return
    if typ=='original':
        if not 0<t[1]<=0xffffffff:raise ValueError('Invalid original schedule cell')
        return
    v=worlds(w).get(t[1])
    if v is None:raise ValueError('AI schedule exterior was removed')
    if typ=='interior' and not any(c['slot']==t[2] for c in v.interiors):raise ValueError('AI schedule interior was removed')
    if typ=='exterior' and (v.draft_anchor or not all(0<=i<bound for i,bound in zip(t[2:],v.dimensions))):raise ValueError('AI schedule exterior cell is outside its world')

def validate(d,w,s,identity=None):
    rs=rows(d)
    if not isinstance(rs,list) or len(rs)>128 or (rs and not d.get('clone')):raise ValueError('Invalid NPC schedule')
    seen=set()
    for r in rs:
        if not isinstance(r,dict) or set(r)!={'id','type','day','hour','duration','target','radius','services','quest','stage'}:raise ValueError('Invalid AI package fields')
        k=r['id']
        if identity:
            if not isinstance(k,str) or not k.isdecimal():raise ValueError('Missing or invalid AI package ID')
            identity(k)
        elif k is not None and (not isinstance(k,str) or not k.isdecimal()):raise ValueError('Invalid AI package ID')
        if k is not None:
            if k in seen:raise ValueError('Duplicate AI package ID')
            seen.add(k)
        if r['type'] not in TYPES or type(r['day'])!=int or r['day'] not in DAYS:raise ValueError('Invalid package type or day')
        if type(r['hour'])!=int or not -1<=r['hour']<=23 or type(r['duration'])!=int or not 1<=r['duration']<=24 or (r['hour']==-1 and r['duration']!=24):raise ValueError('Choose a start hour and duration of 1–24 hours (Any time = 24 hours)')
        if type(r['radius'])!=int or not 0<=r['radius']<=32768 or type(r['services'])!=bool:raise ValueError('Invalid package radius or service flag')
        target_valid(r['target'],w)
        if r['target'][0]!='spawn' and r['radius']!=0:raise ValueError('Cell targets do not use a radius')
        q=r['quest'];stage=r['stage']
        if q is None:
            if stage is not None:raise ValueError('Select a quest for the stage condition')
        elif not isinstance(q,str) or q not in s['quests'] or type(stage)!=int or stage not in {0,*[x['index'] for x in s['quests'][q]['stages']]}:raise ValueError('AI package quest or stage is missing')

def original_ids(w):
    from narrative import state
    return {r['target'][1] for d in state(w)['npcs'].values() for r in rows(d) if r['target'][0]=='original'}

def hours(r):
    days=range(7) if r['day']==-1 else range(1,6) if r['day']==7 else (0,6) if r['day']==8 else (r['day'],)
    return {(d*24+max(0,r['hour'])+i)%168 for d in days for i in range(r['duration'])}

def warnings(d,w,m=None):
    rs=rows(d);out=[];covered=set();unconditional=set();targets=set()
    for i,r in enumerate(rs,1):
        h=hours(r);overlap=h&covered
        if overlap and not (r['hour']==-1 and r['quest'] is None and i==len(rs) and not h<=unconditional):out.append(f'#{i}: overlaps a higher-priority package'+(' (entire window shadowed by unconditional packages)' if h<=unconditional else ''))
        covered|=h
        if r['quest'] is None:unconditional|=h
        t=r['target'];targets.add(tuple(t))
        if t[0]=='exterior':
            v=worlds(w)[t[1]];n=v.navigation
            from ftt.navigation.navigation import authored_count
            auto=getattr(w,'auto_navigation',True) and 'export' not in n
            if not authored_count(n,t[2],t[3]):
                out.append(f'#{i}: target exterior cell has no saved navmesh; '+('automatic publishing will attempt coverage.' if auto else 'generate navigation before publishing.'))
            elif not (n.get('export') or auto):out.append(f'#{i}: target exterior navigation export is disabled.')
        elif t[0]=='interior':
            c=next(c for c in worlds(w)[t[1]].interiors if c['slot']==t[2])
            if not c.get('navigation'):out.append(f'#{i}: target interior has no navigation draft; generate it in World Builder.')
            elif not c.get('navigation_export') and not getattr(w,'auto_navigation',True):out.append(f'#{i}: target interior navigation export is disabled.')
        elif t[0]=='original' and m is not None:
            from original_locations import catalog
            if t[1] not in catalog(m):out.append(f'#{i}: original cell is missing from loaded game data.')
        if r['type']=='Sleep':out.append(f'#{i}: requires an accessible bed.')
        if r['type']=='Eat':out.append(f'#{i}: requires food in inventory; without food the actor wanders.')
    if rs and not d.get('placement'):out.append('Place the NPC before playtesting; spawn target uses its placed editor location.')
    if rs and len(unconditional)<168:out.append('Some hours have no unconditional package; consider an all-time fallback at the bottom.')
    if len(targets)>1:out.append('Multiple destinations: verify connected doors and continuous navmesh; reachability is not proven by this editor.')
    # Authored door topology only; do not equate a connection with traversable navmesh.
    from ftt.travel.door_network import graph,VANILLA
    from world_gates import gates
    from collections import defaultdict
    adj=defaultdict(set)
    def edge(a,b):adj[a].add(b);adj[b].add(a)
    for slot,v in worlds(w).items():
        _,edges,_=graph(v,m)
        for a,b in edges:
            if a>=-1 and b>=-1:edge((slot,a),(slot,b))
        for _,q,_ in gates(v):
            cid=q.get('cell')
            if q.get('kind')=='mojave' and m is not None:
                from math import floor
                rec=getattr(m,'mojave_cells',{}).get((floor(q['x']/4096),floor(q['y']/4096)))
                cid=rec.id if rec else None
            if cid is not None:edge((slot,-1),(-1,cid))
    from ftt.travel.original_home_links import links
    for slot,_,c,_,l in links(w):edge((slot,c['slot']),(-1,l['cell']))
    for link in w.cross_links:edge(tuple(link['a'][:2]),tuple(link['b'][:2]))
    p=d.get('placement');start=(p['world'],p['cell']) if isinstance(p,dict) else tuple(p) if p else None
    if start:
        # Vanilla connectivity is not modeled. Treat known original endpoints
        # as potentially connected, while retaining the explicit project routes.
        originals={a for a in adj if a[0]==-1}
        if start[0]==-1:originals.add(start)
        visited={start};todo=[start]
        while todo:
            a=todo.pop()
            for b in (adj[a] | (originals if a[0]==-1 else set()))-visited:visited.add(b);todo.append(b)
        for i,r in enumerate(rs,1):
            t=r['target'];dst=(t[1],t[2]) if t[0]=='interior' else (t[1],-1) if t[0]=='exterior' else (-1,t[1]) if t[0]=='original' else start
            if dst not in visited and not (dst[0]==start[0]==-1):out.append(f'#{i}: no authored door route from NPC placement to destination (original-game paths not analyzed).')
    return out

def resolve_location(t,w,m,lookup,form):
    target_valid(t,w)
    if t[0]=='spawn':return 3,0
    if t[0]=='original':
        from original_locations import catalog
        n=t[1]
        if n not in catalog(m) or n>>24 not in lookup:raise ValueError(f'Missing schedule target CELL {n:08X}; reload its source.')
        return 1,(lookup[n>>24]<<24)|(n&0xffffff)
    slot=t[1];local=0x4000+t[2] if t[0]=='interior' else (terrain_cell_id(t[2],t[3])&0xffffff)
    return 1,form(local_id(w,slot,local))

def package_parts(r,w,m,lookup,form):
    from narrative import empty_script,condition
    typ=TYPES[r['type']];loc,n=resolve_location(r['target'],w,m,lookup,form)
    flags=int(r['services']);specific=3 if r['type']=='Work (sandbox)' else 0
    # Native work is sandbox without eating/sleeping, not a scripted job.
    parts=[('EDID',z('FTT_Package_'+format(int(r['id']),'06X'))),('PKDT',P('<IBxHH2x',flags,typ,0,specific)),('PLDT',P('<IIi',loc,n,r['radius'])),('PSDT',P('<bbbbI',-1,r['day'],0,r['hour'],0 if r['hour']==-1 else r['duration']))]
    if typ==3:parts.append(('PTDT',P('<iiif',2,18,1,0.)))
    if r['quest'] is not None:parts.append(('CTDA',condition(58,form(r['quest']),r['stage'])))
    parts.extend([('IDLF',b'\0'),('IDLC',b'\0'*4),('IDLT',P('<f',0.))])
    if typ==3:parts.append(('PKED',b''))
    for event in ('POBA','POEA','POCA'):parts.extend([(event,b''),('INAM',fid(0)),*empty_script(),('TNAM',fid(0))])
    return parts

def replace_packages(parts,packages):
    out=[(k,b) for k,b in parts if k!='PKID'];pos=next((i+1 for i,(k,b) in enumerate(out) if k=='AIDT'),None)
    if pos is None:
        if packages:raise ValueError('Scheduled NPC lacks native AI data')
        return out
    out[pos:pos]=packages;return out
