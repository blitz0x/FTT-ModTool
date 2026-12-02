"""Project registry links for independent narrative actors.
Local registry IDs are deliberately not temporary game FormIDs. Resolve only
at native publish, after the existing actor and DLC translations.
"""
from core import U,P,fid
from ftt.projects.project_records import LOCAL_BASE
from ftt.records.record_usage import labels

SCALARS={'race':('RACE','Race (matching template)','RNAM'), 'class':('CLAS','Class','CNAM'), 'style':('CSTY','Combat style','ZNAM')}
COLLECTIONS={'factions':('FACT','Faction membership'), 'abilities':('SPEL','Actor ability'), 'packages':('PACK','AI package')}

def options(w,typ):
    return [(key,name,t,kind) for key,name,t,kind in labels(w.record_registry) if key[0]=='project' and t==typ]

def matching_race(w,local,base_race):
    # Race geometry is retained from the Record Studio source. Only permit a
    # duplicate of the actor's actual race, not an arbitrary FaceGen transplant.
    return any(e.get('local')==local and e.get('source')=='falloutnv.esm' and e.get('id')==base_race for e in w.record_registry.get('patch',{}).get('edits',[]))

def check_race(w,d,seed):
    local=d.get('record_links',{}).get('race')
    if local is None:return
    raw=seed.fields().get('RNAM',b'') if seed else b''
    if len(raw)!=4 or not matching_race(w,local,U('<I',raw)[0]):raise ValueError('Choose a project race duplicated from this NPC’s starting race; arbitrary race/FaceGen swaps are not supported.')

def edges(d):
    a=d.get('record_links',{})
    for field,(_,label,_) in SCALARS.items():
        if field in a:yield a[field],label
    for field,(_,label) in COLLECTIONS.items():
        for row in a.get(field,[]):
            yield (row['id'],f"{label} (rank {row['rank']})") if field=='factions' else (row,label)

def validate(w,types=None):
    if types is None:types={int(k):v for k,v in w.record_registry.get('types',{}).items()}
    for d in w.narrative.get('npcs',{}).values():
        a=d.get('record_links',{})
        if not isinstance(a,dict) or set(a)-set(SCALARS)-set(COLLECTIONS) or (a and not d.get('clone')):raise ValueError('Project record links require a new independent NPC')
        def check(n,typ):
            if type(n)!=int or types.get(n)!=typ:raise ValueError(f"{d['name']}: missing or incompatible project actor record ({typ}): {n}. Remove the assignment before deleting its record.")
        for field,(typ,_,_) in SCALARS.items():
            if field in a:check(a[field],typ)
        for field,(typ,_) in COLLECTIONS.items():
            rows=a.get(field,[])
            if not isinstance(rows,list) or len(rows)>256:raise ValueError('Invalid actor record collection')
            seen=set()
            for row in rows:
                if field=='factions':
                    if not isinstance(row,dict) or set(row)!={'id','rank'} or type(row['rank'])!=int or not 0<=row['rank']<=127:raise ValueError('Faction rank must be 0–127')
                    n=row['id']
                else:n=row
                check(n,typ)
                if n in seen:raise ValueError('Duplicate actor record assignment')
                seen.add(n)

def form(n,slot):return (slot<<24)|(LOCAL_BASE+n)

def apply(parts,d,slot):
    from ftt.actors.npc_behavior import replace
    a=d.get('record_links',{})
    if not a:return parts
    out=list(parts)
    if 'race' in a:out=replace(out,'RNAM',fid(form(a['race'],slot)),('SPLO','EITM','EAMT','SCRI','CNTO','AIDT'))
    if 'class' in a:out=replace(out,'CNAM',fid(form(a['class'],slot)),('DATA','DNAM','PNAM','HNAM','FGGS'))
    if 'style' in a:out=replace(out,'ZNAM',fid(form(a['style'],slot)),('NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7'))
    def append_group(tag,rows,after=(),before=()):
        if not rows:return
        positions=[i for i,(k,b) in enumerate(out) if k==tag]
        if positions:pos=positions[-1]+1
        else:
            pos=next((i for i,(k,b) in enumerate(out) if k in before),len(out))
            anchors=[i for i,(k,b) in enumerate(out) if k in after]
            if anchors:pos=anchors[-1]+1
        out[pos:pos]=rows
    append_group('SNAM',[('SNAM',P('<Ib3x',form(r['id'],slot),r['rank'])) for r in a.get('factions',[])],after=('ACBS',))
    append_group('SPLO',[('SPLO',fid(form(n,slot))) for n in a.get('abilities',[])],before=('EITM','EAMT','INAM','SCRI','CNTO','AIDT','PKID','CNAM','DATA','FGGS'))
    return out

def packages(d,slot):return [('PKID',fid(form(n,slot))) for n in d.get('record_links',{}).get('packages',[])]
