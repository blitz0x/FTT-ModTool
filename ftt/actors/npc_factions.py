"""Project faction identities and FNV FACT/XNAM/NPC_ SNAM serialization.
See xEdit wbDefinitionsFNV and wbDefinitionsCommon (SNAM <Ib3x>, XNAM <IiI>).
Project references are allocator keys (strings); official forms are canonical ints.
"""
from core import P,U,fields,string
from itertools import combinations
from records import textbytes
from dlc import NAMES

REACTIONS=('Neutral','Enemy','Ally','Friend')
FLAGS=('hidden','evil','special_combat','track_crime','allow_sell')

def catalog(m):return getattr(m,'npc_factions',{})
def factions(s):return s.get('factions',{})
def label(ref,s,m):
    if isinstance(ref,str):
        d=factions(s).get(ref)
        return f"{d['name']} | {d['edid']} · Project" if d else f'Missing project faction {ref}'
    from ftt.actors.npc_inventory import item_label
    return item_label(ref,catalog(m).get(ref))
def choices(s,m,exclude=None):
    return dict(sorted(((label(n,s,m),n) for n in [*factions(s),*catalog(m)] if n!=exclude),key=lambda p:(isinstance(p[1],int),p[0].casefold())))

def seed_rows(r):
    if r is None:return []
    return [dict(faction=n,rank=rank) for k,b in fields(r.data()) if k=='SNAM' and len(b)==8 for n,rank in [U('<Ib',b)] if n and rank>=0]

def valid_ref(n,s):
    if isinstance(n,str):
        if n not in factions(s):raise ValueError('Missing project faction: '+n+' (remove references before deleting it)')
    elif type(n)!=int or not 0<n<=0xffffffff or not n&0xffffff or n>>24 not in NAMES:raise ValueError('Invalid official faction FormID')

def integer(n,lo,hi,what):
    if type(n)!=int or not lo<=n<=hi:raise ValueError(f'{what} must be {lo}–{hi}')

def validate_members(d,s):
    rows=d.get('factions',[])
    if not isinstance(rows,list) or (rows and not __import__('original_npcs').editable(d)):raise ValueError('Only independent NPCs can have custom faction memberships')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!= {'faction','rank'}:raise ValueError('Invalid membership row')
        n=r['faction'];valid_ref(n,s);integer(r['rank'],0,127,'Membership rank')
        if n in seen:raise ValueError('Duplicate NPC faction membership')
        seen.add(n)
        if isinstance(n,str) and r['rank'] not in {x['rank'] for x in factions(s)[n]['ranks']}:raise ValueError('NPC rank is not defined by its project faction: '+factions(s)[n]['name'])

def validate_faction(k,d,s):
    if any(type(d.get(x))!=bool for x in FLAGS):raise ValueError('Invalid faction flags')
    if not isinstance(d.get('ranks'),list) or not d['ranks']:raise ValueError('Define at least one faction rank')
    seen=set()
    for r in d['ranks']:
        if not isinstance(r,dict) or set(r)!={'rank','male','female'}:raise ValueError('Invalid faction rank row')
        n=r['rank'];integer(n,0,127,'Faction rank')
        if n in seen:raise ValueError('Duplicate faction rank')
        seen.add(n)
        for f in ('male','female'):
            if not isinstance(r[f],str) or not r[f].strip():raise ValueError('Enter both rank titles')
            textbytes(r[f])
    if not isinstance(d.get('relations'),list):raise ValueError('Invalid faction relations')
    seen=set()
    for r in d['relations']:
        if not isinstance(r,dict) or set(r)!={'faction','reaction','modifier'}:raise ValueError('Invalid faction relation row')
        n=r['faction'];valid_ref(n,s);integer(r['reaction'],0,3,'Combat reaction');integer(r['modifier'],-2147483648,2147483647,'Disposition modifier')
        if n==k or n in seen:raise ValueError('Duplicate or self faction relation')
        seen.add(n)

def required_ids(w):
    if hasattr(w,'_export_npc_factions'):return w._export_npc_factions
    from narrative import state
    s=state(w)
    return {r['faction'] for d in [*s['npcs'].values(),*factions(s).values()] for r in (d.get('factions',[]) if 'clone' in d else d['relations']) if type(r['faction'])==int}

def resolve(n,lookup,form,m):
    if isinstance(n,str):return form(n)
    if n not in catalog(m) or n>>24 not in lookup:raise ValueError(f'Missing faction {n:08X}. Load the official master or remove the reference.')
    return (lookup[n>>24]<<24)|(n&0xffffff)

def faction_parts(d,resolve):
    out=[('EDID',textbytes(d['edid'])),('FULL',textbytes(d['name']))]
    out += [('XNAM',P('<IiI',resolve(r['faction']),r['modifier'],r['reaction'])) for r in sorted(d['relations'],key=lambda r:resolve(r['faction']))]
    out += [('DATA',P('<BB2x',sum(int(d[k])<<i for i,k in enumerate(FLAGS[:3])),sum(int(d[k])<<i for i,k in enumerate(FLAGS[3:]))))]
    for r in sorted(d['ranks'],key=lambda r:r['rank']):out.extend([('RNAM',P('<i',r['rank'])),('MNAM',textbytes(r['male'])),('FNAM',textbytes(r['female']))])
    return out

def replace_members(parts,rows):
    out=[(k,b) for k,b in parts if k!='SNAM']
    if rows:
        pos=next((i+1 for i,(k,b) in enumerate(out) if k=='ACBS'),None)
        if pos is None:raise ValueError('NPC is missing ACBS; cannot insert faction membership')
        out[pos:pos]=rows
    return out

def apply(parts,d,resolve):
    return replace_members(parts,[('SNAM',P('<Ib3x',resolve(r['faction']),r['rank'])) for r in sorted(d.get('factions',[]),key=lambda r:resolve(r['faction']))])

def rank_titles(ref,s,m):
    if isinstance(ref,str):return {r['rank']:f"{r['male']} / {r['female']}" for r in factions(s).get(ref,{}).get('ranks',[])}
    r=catalog(m).get(ref);out={};n=None
    if r:
        for k,b in fields(r.data()):
            if k=='RNAM' and len(b)==4:n=U('<i',b)[0];out[n]=''
            elif k in ('MNAM','FNAM') and n is not None:
                title=string(b)
                if title and title!=out[n]:out[n]=(' / '.join(filter(None,[out[n],title])))
    return out

def relations(ref,s,m):
    if isinstance(ref,str):return {r['faction']:r['reaction'] for r in factions(s).get(ref,{}).get('relations',[])}
    r=catalog(m).get(ref);out={};slot=ref>>24;table=[*getattr(m,'dlc_dependencies',{}).get(slot,[]),slot]
    if r:
        for k,b in fields(r.data()):
            if k=='XNAM' and len(b)==12:
                n,_,reaction=U('<IiI',b)
                if n and n>>24<len(table):out[(table[n>>24]<<24)|(n&0xffffff)]=reaction
    return out

def warnings(rows,s,m):
    result=[]
    for r in rows:
        n=r['faction'];titles=rank_titles(n,s,m)
        if (isinstance(n,str) and n not in factions(s)) or (type(n)==int and n not in catalog(m)):result.append('Missing faction: '+label(n,s,m))
        elif titles and r['rank'] not in titles:result.append('Undefined rank: '+label(n,s,m))
    for a,b in combinations([r['faction'] for r in rows],2):
        if relations(a,s,m).get(b)==1 or relations(b,s,m).get(a)==1:result.append('Enemy memberships: '+label(a,s,m)+' ↔ '+label(b,s,m))
    return result
