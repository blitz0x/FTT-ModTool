"""Project NPC carried inventory. IDs use the stable official-master namespace."""
from core import U,P,fields,string,fid

CATEGORIES={'WEAP':'Weapons','AMMO':'Ammunition','ARMO':'Clothing / armor','ALCH':'Consumables','KEYM':'Keys','MISC':'Miscellaneous','BOOK':'Books / magazines','NOTE':'Notes','IMOD':'Weapon mods','LVLI':'Leveled lists','INGR':'Ingredients','CHIP':'Casino chips','CCRD':'Caravan cards','CMNY':'Currency','LIGH':'Lights'}
MAX_COUNT=2147483647
# Canonical project-local IDs occupy the reserved registry range, not load order.
PROJECT_BASE=0x01700000
PROJECT_MIN=PROJECT_BASE+0x800
PROJECT_LIMIT=0x01800000

def is_project(n):return type(n) is int and PROJECT_MIN<=n<PROJECT_LIMIT

def project_options(w):
    from ftt.records.record_usage import labels
    display={e.get('local'):e.get('changes',{}).get('FULL') for e in w.record_registry.get('patch',{}).get('edits',[])}
    return {PROJECT_BASE+key[1]:((display.get(key[1]) or name),typ) for key,name,typ,kind in labels(w.record_registry) if key[0]=='project' and typ in CATEGORIES and typ!='LIGH'}

def validate_project(w,types=None):
    if types is None:
        types={int(k):v for k,v in w.record_registry.get('types',{}).items()}
    for d in w.narrative.get('npcs',{}).values():
        for row in (d.get('inventory') or [])+(d.get('merchant') or {}).get('stock',[]):
            n=row.get('item')
            if is_project(n) and (types.get(n-PROJECT_BASE) not in CATEGORIES or types.get(n-PROJECT_BASE)=='LIGH'):
                raise ValueError(f"{d['name']}: missing or incompatible project inventory item {n:08X}. Remove it from the inventory before deleting its record.")


def catalog(m):
    return getattr(m,'npc_items',{})

def browse_labels(m):
    # Game masters are replaced when reloading the source index.
    items=catalog(m);cached=getattr(m,'_npc_browse_labels',None)
    if cached is not None and cached[0] is items and cached[1]==len(items):return cached[2]
    labels={n:item_label(n,r) for n,r in items.items()}
    try:m._npc_browse_labels=(items,len(items),labels)
    except (AttributeError,TypeError):pass
    return labels

def validate(d,allow_project=True):
    rows=d.get('inventory')
    if rows is None:return
    if not __import__('original_npcs').editable(d) or not isinstance(rows,list):raise ValueError('Invalid custom NPC inventory')
    seen=set()
    from dlc import NAMES
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'item','count'}:raise ValueError('Invalid inventory row')
        n,q=row['item'],row['count']
        if type(n)!=int or not 0<n<=0xffffffff or not n&0xffffff or (n>>24 not in NAMES and not (allow_project and is_project(n))) or n in seen or type(q)!=int or not 1<=q<=MAX_COUNT:raise ValueError('Invalid or duplicate inventory item / quantity')
        seen.add(n)

def item_label(n,r):
    from dlc import NAMES
    d=r.fields() if r else {};ed=string(d.get('EDID',b''));name=string(d.get('FULL',b'')) or ed or 'Unknown item'
    return f'{name} | {ed} [{n:08X}] · {NAMES.get(n>>24,"Unknown source")}'

def rows_from_parts(parts):
    counts={}
    for tag,b in parts:
        if tag=='CNTO' and len(b)==8:
            n,q=U('<Ii',b)
            if q>0:counts[n]=counts.get(n,0)+q
    return [{'item':n,'count':q} for n,q in counts.items()]

def apply(parts,d,m):
    validate(d);rows=d.get('inventory')
    if rows is None:return parts
    if m is None:raise ValueError('Game data required for NPC inventory')
    items=catalog(m)
    for row in rows:
        n=row['item']
        if n not in items and not is_project(n):raise ValueError(f'Inventory item {n:08X} is missing. Load its official master or remove the item.')
    result=[];inserted=False
    for tag,b in parts:
        if tag in ('CNTO','COED'):continue
        if tag=='AIDT' and not inserted:
            result.extend(('CNTO',P('<Ii',r['item'],r['count'])) for r in rows);inserted=True
        result.append((tag,b))
    if rows and not inserted:raise ValueError('NPC is missing AI data; cannot insert inventory safely')
    return result

def required_ids(w):
    if hasattr(w,'_export_npc_items'):return w._export_npc_items
    from narrative import state
    return {r['item'] for d in state(w)['npcs'].values() if __import__('original_npcs').editable(d) for r in (d.get('inventory') or [])+(d.get('merchant') or {}).get('stock',[]) if not is_project(r['item'])}

def translate(parts,lookup,project_slot=None):
    out=[]
    for tag,b in parts:
        if tag=='CNTO' and len(b)==8:
            n=U('<I',b)[0]
            if is_project(n):
                if project_slot is None:raise ValueError('Project inventory requires a full project publish')
                b=fid((project_slot<<24)|(n&0xffffff))+b[4:]
            else:
                if n>>24 not in lookup:raise ValueError(f'Missing master for inventory item {n:08X}')
                b=fid((lookup[n>>24]<<24)|(n&0xffffff))+b[4:]
        out.append((tag,b))
    return out

def preview_parts(parts):
    # Workshop resolves the clone against the base template's source-local IDs.
    # DLC inventory is owned by narrative and restored in final project export.
    out=[];skip=False
    for tag,b in parts:
        if tag=='CNTO':skip=len(b)==8 and bool(U('<I',b)[0]>>24)
        elif tag!='COED':skip=False
        if not skip:out.append((tag,b))
    return out

def conflicts(rows,m):
    from ftt.actors.npc_design import armor_flags,slot_description
    items=catalog(m);armor=[];warnings=[]
    for row in rows:
        n=row['item'];r=items.get(n)
        if r is None or r.typ!='ARMO':continue
        mask=armor_flags(r)
        for other,om in armor:
            if mask&om:warnings.append(f'{item_label(other,items[other]).split(" | ")[0]} / {item_label(n,r).split(" | ")[0]} ({slot_description(r)})')
        armor.append((n,mask))
    return warnings
