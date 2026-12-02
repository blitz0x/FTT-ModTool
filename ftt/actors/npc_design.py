"""Race/sex matched NPC starting points and explicit clothing inventory overrides.
Record layouts: fopdoc FalloutNV NPC_, ACBS, Item, ARMO and BMDT.
"""
from core import U,P,string,fid

def label(r):
    d=r.fields();return f"{string(d.get('FULL',b'')) or string(d.get('EDID',b''))} | {string(d.get('EDID',b''))} [{r.id:06X}]"

def traits(r):
    d=r.fields();a=d.get('ACBS',b'');race=d.get('RNAM',b'')
    if len(a)<4 or len(race)!=4:return None
    return U('<I',race)[0],bool(U('<I',a)[0]&1)

def independent(r):
    d=r.fields();return bool(d.get('FULL') and d.get('EDID') and not any(d.get('TPLT',b'')) and len(d.get('ACBS',b''))>=4 and not U('<I',d['ACBS'])[0]&0x100)

def generic_seeds(m):
    seeds={}
    for r in m.npc_records.values():
        t=traits(r)
        if not t or t[0] not in getattr(m,'npc_races',{}) or not independent(r):continue
        d=r.fields();flags=U('<I',d['ACBS'])[0];ed=string(d['EDID']).casefold()
        if ed=='player' or not all(d.get(k) for k in ('FGGS','FGGA','FGTS','VTCK','AIDT')):continue
        # Prefer actual generic actors over named quest actors, then face presets.
        score=(0 if any(x in ed for x in ('generic','wastelander','settler','civilian')) else 1, bool(flags&2), bool(flags&4),r.id)
        if t not in seeds or score<seeds[t][0]:seeds[t]=(score,r.id)
    return {t:v[1] for t,v in seeds.items()}

def armor_flags(r):
    b=r.fields().get('BMDT',b'');return U('<I',b)[0] if len(b)>=4 else 0

def armor_eligible(r,female=None):
    d=r.fields();b=d.get('BMDT',b'')
    return bool(d.get('FULL') and len(b)>=4 and U('<I',b)[0] and not (len(b)>=5 and b[4]&0x40) and (female is None or d.get('MOD3' if female else 'MODL') or d.get('BIPL')))

def armor_catalog(m,female=None):
    return {n:r for n,r in getattr(m,'npc_armor',{}).items() if armor_eligible(r,female)}

def armor_browse_metadata(m,female=None):
    """Read-only UI cache scoped to the loaded game index, not export validation."""
    records=getattr(m,'npc_armor',{});cache=getattr(m,'_npc_armor_browse',None)
    if cache is None or cache[0] is not records or cache[1]!=len(records):
        cache=(records,len(records),{})
        if m is not None:m._npc_armor_browse=cache
    if female not in cache[2]:
        items=armor_catalog(m,female)
        labels=tuple(sorted((label(r),n) for n,r in items.items()))
        cache[2][female]=(items,labels)
    return cache[2][female]

def validate_design(d):
    from ftt.actors.npc_inventory import validate as validate_inventory
    validate_inventory(d)
    from ftt.actors.npc_stats import validate as validate_stats
    validate_stats(d)
    from ftt.actors.npc_behavior import validate as validate_behavior
    validate_behavior(d)
    mode=d.get('origin','template' if d['clone'] else 'existing');outfit=d.get('outfit')
    if mode not in ('template','generic','existing','override'):raise ValueError('Invalid NPC starting point')
    if 'origin' in d and (mode in ('existing','override'))==d['clone']:raise ValueError('NPC starting point and record type disagree')
    if mode=='generic':
        if type(d.get('race'))!=int or not 0<d['race']<0x1000000 or type(d.get('female'))!=bool:raise ValueError('Choose a race and gender')
    if outfit is not None:
        if not __import__('original_npcs').editable(d) or not isinstance(outfit,list) or any(type(n)!=int or not 0<n<0x1000000 for n in outfit) or len(set(outfit))!=len(outfit):raise ValueError('Invalid NPC outfit')

def apply_design(parts,d,m):
    validate_design(d)
    tags=dict(parts);generic=d.get('origin')=='generic';outfit=d.get('outfit') if d.get('inventory') is None else None
    if generic:
        race=tags.get('RNAM',b'');acbs=tags.get('ACBS',b'')
        if len(race)!=4 or len(acbs)<4 or (U('<I',race)[0],bool(U('<I',acbs)[0]&1))!=(d['race'],d['female']):raise ValueError('Generic NPC seed no longer matches race and gender')
    if outfit is not None:
        if m is None:raise ValueError('Game data required for outfit validation')
        female=bool(U('<I',tags['ACBS'])[0]&1);catalog=m.npc_armor;occupied=0
        for n in outfit:
            r=catalog.get(n)
            if r is None or not armor_eligible(r,female):raise ValueError(f'Clothing {n:06X} is missing or incompatible')
            mask=armor_flags(r)
            if mask&occupied:raise ValueError('Selected clothing overlaps another item’s equipment slots')
            occupied|=mask
    removed_items=m.npc_armor if outfit is not None else {}
    leveled=m.npc_leveled_items if outfit is not None else set()
    out=[];skip_extra=False;inserted=False
    for tag,b in parts:
        if generic and tag=='ACBS':b=P('<I',U('<I',b)[0]&~(2|4|8|0x100))+b[4:]
        if tag=='CNTO':
            n=U('<I',b)[0] if len(b)>=8 else 0
            skip_extra=generic or (outfit is not None and (n in removed_items or n in leveled))
            if skip_extra:continue
        elif tag=='COED':
            if skip_extra:continue
        else:skip_extra=False
        if tag=='AIDT' and outfit is not None:
            out.extend(('CNTO',P('<Ii',n,1)) for n in outfit);inserted=True
        out.append((tag,b))
    if outfit is not None and outfit and not inserted:raise ValueError('NPC is missing AI data; cannot insert clothing safely')
    from ftt.actors.npc_inventory import apply
    from ftt.actors.npc_stats import apply as apply_stats
    from ftt.actors.npc_behavior import apply as apply_behavior
    return apply_behavior(apply_stats(apply(out,d,m),d,m),d,m)

SLOT_NAMES=('Head','Hair','Body','Left hand','Right hand','Weapon','Pip-Boy','Backpack','Necklace','Headband','Hat','Glasses','Nose ring','Earrings','Mask','Choker','Mouth','Body add-on 1','Body add-on 2','Body add-on 3')
def slot_description(r):
    mask=armor_flags(r);return ', '.join(n for i,n in enumerate(SLOT_NAMES) if mask&(1<<i)) or 'Other'


def chooser_metadata(m):
    records=getattr(m,'npc_records',{});races=getattr(m,'npc_races',{})
    cached=getattr(m,'_npc_chooser_metadata',None)
    if cached is not None and cached[0] is records and cached[1] is races and cached[2]==(len(records),len(races)):return cached[3]
    labels={};standalone=set()
    for n,r in records.items():
        d=r.fields()
        if d.get('FULL') and d.get('EDID'):
            labels[label(r)]=n
            if independent(r):standalone.add(n)
    result=(dict(sorted(labels.items(),key=lambda x:x[0].casefold())),generic_seeds(m),{n:label(r) for n,r in races.items()},standalone)
    try:m._npc_chooser_metadata=(records,races,(len(records),len(races)),result)
    except (AttributeError,TypeError):pass
    return result
