"""Project-native quest targets and interior visit script references."""
from core import P, U, fid, walk, record, fields, PERSIST, string
from multiworld import worlds, STRIDE
from world_allocation import local_id
from records import valid_name


def locations(w,m):
    out={}
    for slot,v in sorted(worlds(w).items()):
        for c in v.interiors:out[f'{v.name} / {c["name"]} [{slot}:{c["slot"]}]']=['interior',slot,c['slot']]
    for n,r in getattr(m,'interiors',{}).items():
        ed=string(r.fields().get('EDID',b''))
        try:valid_name(ed)
        except ValueError:continue
        out[f'Original / {ed} [{n:08X}]']=['original',n]
    return out


def register(s,w,m,target):
    if target not in locations(w,m).values():raise ValueError('Select an available interior destination')
    if target[0]=='interior':
        c=next(c for c in worlds(w)[target[1]].interiors if c['slot']==target[2]);ed=c['edid']
    else:ed=string(m.interiors[target[1]].fields()['EDID'])
    key='cell:'+':'.join(map(str,target))
    s.setdefault('visit_cells',{})[key]={'target':target,'edid':valid_name(ed)}
    return key


def label(s,key):
    if key not in s.get('visit_cells',{}):raise ValueError('Missing visit destination')
    return valid_name(s['visit_cells'][key]['edid'])


def resolve(s,name):
    hits=[k for k in s.get('visit_cells',{}) if label(s,k).casefold()==name.casefold()]
    if len(hits)!=1:raise ValueError('Unknown or ambiguous visit destination: '+name)
    return hits[0]


def validate_cell(w,d):
    from ftt.actors.npc_schedule import target_valid
    t=d['target'];target_valid(t,w);valid_name(d['edid'])
    if t[0] not in ('interior','original'):raise ValueError('Visit objectives currently require an interior')
    if t[0]=='interior':
        c=next(c for c in worlds(w)[t[1]].interiors if c['slot']==t[2])
        if c['edid']!=d['edid']:raise ValueError('Visit destination identity changed; restore the original cell or update the quest')


def cell_form(s,key,w,m,lookup,form):
    d=s['visit_cells'][key];validate_cell(w,d);t=d['target']
    if t[0]=='interior':return form(local_id(w,t[1],0x4000+t[2]))
    n=t[1];r=getattr(m,'interiors',{}).get(n)
    if r is None or n>>24 not in lookup or string(r.fields().get('EDID',b''))!=d['edid']:raise ValueError('Missing or changed original visit cell')
    return (lookup[n>>24]<<24)|(n&0xffffff)


def can_mark_npc(d):
    p=d.get('placement');return bool(d.get('clone') and p and (p['world']>=0 or (p['world']==-1 and 'grid' not in p)))


def validate_markers(row,s,w):
    targets=row.get('targets',[])
    if not isinstance(targets,list) or len(targets)>32 or len(set(targets))!=len(targets):raise ValueError('Invalid objective marker list')
    for k in targets:
        if k in s.get('npcs',{}) and can_mark_npc(s['npcs'][k]):continue
        if k in s.get('visit_cells',{}) and s['visit_cells'][k]['target'][0]=='interior':validate_cell(w,s['visit_cells'][k]);continue
        raise ValueError('Objective marker needs a placed project NPC or created interior')


def marker_ids(s,key,form,lookup=None,w=None):
    if key in s['npcs']:
        p=s['npcs'][key]['placement']
        if p['world']==-1:
            n=p['cell'];return form(int(key)+1),((lookup or {0:0})[n>>24]<<24)|(n&0xffffff),False,-1
        local=0x801 if p['cell']==-1 else 0x4000+p['cell']
        return form(int(key)+1),form(local_id(w,p['world'],local)),p['cell']==-1,p['world']
    t=s['visit_cells'][key]['target'];return form(local_id(w,t[1],0x4100+t[2])),form(local_id(w,t[1],0x4000+t[2])),False,t[1]


def promote(nodes,s,key,form,lookup,m,w=None):
    from multiworld_export import find_group,take_record,Group
    n,cid,exterior,slot=marker_ids(s,key,form,lookup,w)
    original_exterior=slot==-1 and s['npcs'][key]['placement']['cell'] not in getattr(m,'interiors',{})
    g=None
    if original_exterior:
        from original_locations import ensure_persistent_cell
        g=ensure_persistent_cell(nodes,m,s['npcs'][key]['placement']['cell'],lookup)
        cid=U('<I',g.label)[0]
    raw=take_record(nodes,n)
    if raw is None:raise ValueError('Quest marker reference missing from exported world')
    r=next(walk(raw));g=g or find_group(nodes,6,cid)
    if g is None and exterior:
        parent=find_group(nodes,1,form(local_id(w,slot,0x800)))
        if parent is None:raise ValueError('Missing quest marker worldspace')
        g=Group(6,fid(cid));parent.children.insert(1,g)
    if g is None:raise ValueError('Missing quest marker cell group')
    per=next((a for a in g.children if isinstance(a,Group) and a.kind==8),None)
    if per is None:per=Group(8,fid(cid));g.children.insert(0,per)
    per.children.append(record(r.typ,n,list(fields(r.data())),r.flags|PERSIST,r.version))


def marker_choices(s):
    out={f"NPC / {d['name']} [{d['edid']}]":k for k,d in s['npcs'].items() if can_mark_npc(d)}
    out.update({f"Interior / {d['edid']}":k for k,d in s.get('visit_cells',{}).items() if d['target'][0]=='interior'})
    return out

def used_cells(s):
    from ftt.narrative.quest_actions import compile_topic
    streams=[(d,None,False) for q in s['quests'].values() for d in q['topics'].values()]
    streams.extend((r,None,False) for q in s['quests'].values() for r in q['stages'] if r.get('actions'))
    streams.extend((q['script'],k,False) for k,q in s['quests'].items() if 'script' in q)
    streams.extend(({'actions':rows},None,True) for d in s['npcs'].values() for rows in d.get('events',{}).values())
    streams.extend(({'actions':rows},None,True) for d in s.get('object_events',{}).values() for rows in d['events'].values())
    return {n for topic,scope,attached in streams for n in compile_topic(topic,s,scope,attached=attached)[1].refs if isinstance(n,str) and n.startswith('cell:')} | {n for q in s['quests'].values() for r in q['objectives'] for n in r.get('targets',[]) if n in s.get('visit_cells',{})}
