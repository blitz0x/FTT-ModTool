"""Reusable ordered reference collections. FNV LNAM, CNTO, LVLO and paired recipe layouts.
COED-bearing inventories are deliberately read-only until ownership is modeled.
"""
from dataclasses import dataclass
import json,re,struct
from core import fields,P

ITEM_TYPES=('ARMO','AMMO','MISC','WEAP','BOOK','LVLI','KEYM','ALCH','NOTE','IMOD','CMNY','CCRD','LIGH','CHIP','MSTT','STAT')
@dataclass(frozen=True)
class ListSpec:
    key:str; label:str; tag:str; types:tuple; counted:bool=False
    leveled:bool=False
    paired:bool=False
    effect:bool=False
    condition:bool=False
    perk:bool=False
    actor_mode:str=''
    env_mode:str=''
    section:str='Contents'
    kind:str='reference_list'
    help:str='Ordered references. Add, remove, replace or reorder entries. Project changes are saved together.'
    @property
    def size(self):return 0 if self.env_mode else 12 if self.leveled or self.actor_mode=='relation' else 8 if self.actor_mode=='membership' else 4 if self.paired else 8 if self.counted else 4
    @property
    def offset(self):return 4 if self.leveled else 0
    @property
    def max_quantity(self):return 32767 if self.leveled else 4294967295 if self.paired else 2147483647
    @property
    def width(self):return 2 if self.env_mode else 3 if self.perk or self.actor_mode=='relation' else 2 if self.actor_mode=='membership' else 6 if self.effect else 3 if self.leveled else 2 if self.counted else 1

SCHEMAS={'FLST':ListSpec('entries','Form list entries','LNAM',()),'CONT':ListSpec('entries','Inventory contents','CNTO',ITEM_TYPES,True),
         'LVLI':ListSpec('entries','Leveled loot entries','LVLO',tuple(t for t in ITEM_TYPES if t not in ('LIGH','MSTT','STAT')),True,True),
         'LVLN':ListSpec('entries','Leveled NPC entries','LVLO',('NPC_','LVLN'),True,True),
         'LVLC':ListSpec('entries','Leveled creature entries','LVLO',('CREA','LVLC'),True,True),
         'NPC_':ListSpec('entries','Carried inventory','CNTO',ITEM_TYPES,True),
         'AMMO':ListSpec('ammo_effects','Ammunition effects','RCIL',('AMEF',),section='Effects'),
         'ALCH':ListSpec('effects','Consumable effects','EFID',('MGEF',),effect=True,section='Effects'),
         'SPEL':ListSpec('effects','Actor effects','EFID',('MGEF',),effect=True,section='Effects'),
         'ENCH':ListSpec('effects','Object effects','EFID',('MGEF',),effect=True,section='Effects'),
         'CREA':ListSpec('entries','Carried inventory','CNTO',ITEM_TYPES,True)}

ACTOR_COLLECTIONS=(ListSpec('memberships','Faction memberships','SNAM',('FACT',),actor_mode='membership',section='Factions'),ListSpec('actor_effects','Actor effects','SPLO',('SPEL',),section='Effects'),ListSpec('packages','AI package order','PKID',('PACK',),section='AI behavior'))
FACTION_RELATIONS=ListSpec('relations','Faction relations','XNAM',('FACT','RACE'),actor_mode='relation',section='Faction behavior')
RECIPE_TYPES=tuple(t for t in ITEM_TYPES if t not in ('LVLI','MSTT','STAT'))
RECIPE_SPECS=(ListSpec('ingredients','Recipe ingredients','RCIL',RECIPE_TYPES,True,paired=True),ListSpec('outputs','Recipe outputs','RCOD',RECIPE_TYPES,True,paired=True))

CONDITION_SPEC=ListSpec('conditions','Crafting conditions','CTDA',(),condition=True,section='Crafting requirements',help='All groups must pass; OR joins adjacent checks.')

PACKAGE_CONDITIONS=ListSpec('conditions','Package conditions','CTDA',(),condition=True,section='Requirements',help='All groups must pass before this package is eligible. OR joins adjacent checks.')
PERK_REQUIREMENTS=ListSpec('conditions','Perk requirements','CTDA',(),condition=True,section='Progression',help='All groups must pass; OR joins adjacent checks.')
PERK_ABILITIES=ListSpec('abilities','Granted abilities','PRKE',('SPEL',),perk=True,section='Effects',help='Choose an actor effect for each rank. Rank starts at 1; priority is 0–255.')

NARRATIVE_CONDITIONS={t:ListSpec('conditions',label,'CTDA',(),condition=True,section='Requirements') for t,label in [('QUST','Quest eligibility conditions'),('INFO','Dialogue response conditions')]}

ENV_SPECS={'CLMT':ListSpec('weather_entries','Climate weather distribution','WLST',('WTHR',),env_mode='climate',section='Weather distribution'), 'WTHR':ListSpec('weather_sounds','Weather sounds','SNAM',('SOUN',),env_mode='weather_sound',section='Audio'), 'ASPC':ListSpec('ambient_sounds','Ambient sound slots','SNAM',('SOUN',),env_mode='acoustic',section='Acoustics')}

def all_specs(typ):
    if typ in NARRATIVE_CONDITIONS:return (NARRATIVE_CONDITIONS[typ],)
    if typ in ENV_SPECS:return (ENV_SPECS[typ],)
    if typ=='PACK':return (PACKAGE_CONDITIONS,)
    if typ=='RCPE':return RECIPE_SPECS
    if typ in ('NPC_','CREA'):return (SCHEMAS[typ],)+ACTOR_COLLECTIONS
    if typ in ('FACT','RACE'):return (FACTION_RELATIONS,)
    return (SCHEMAS[typ],) if typ in SCHEMAS else ()

def specs_for(r):
    if r.typ in NARRATIVE_CONDITIONS:
        from narrative_schema import condition_rows
        try:condition_rows(r.typ,list(fields(r.data())))
        except ValueError:return ()
        return (NARRATIVE_CONDITIONS[r.typ],)
    if r.typ=='PACK':
        from ftt.records.record_conditions import package_rows
        try:package_rows(list(fields(r.data())))
        except ValueError:return ()
        return (PACKAGE_CONDITIONS,)
    if r.typ=='PERK':
        from ftt.records.record_perks import requirements,abilities
        parts=list(fields(r.data()));out=[]
        for spec,fn in ((PERK_REQUIREMENTS,requirements),(PERK_ABILITIES,abilities)):
            try:fn(parts)
            except ValueError:continue
            out.append(spec)
        return tuple(out)
    if r.typ=='RCPE':
        parts=list(fields(r.data()));i=0;seen_output=False
        while i<len(parts):
            k,b=parts[i]
            if k in ('RCIL','RCOD'):
                if k=='RCIL' and seen_output:return ()
                seen_output=seen_output or k=='RCOD'
                if len(b)!=4 or i+1>=len(parts) or parts[i+1][0]!='RCQY' or len(parts[i+1][1])!=4 or not struct.unpack('<I',parts[i+1][1])[0]:return ()
                i+=2;continue
            if k=='RCQY':return ()
            i+=1
        if any(sum(k==s.tag for k,b in parts)>4096 for s in RECIPE_SPECS):return ()
        from ftt.records.record_conditions import recipe_rows
        try:recipe_rows(parts)
        except ValueError:return RECIPE_SPECS
        return RECIPE_SPECS+(CONDITION_SPEC,)
    return tuple(s for s in all_specs(r.typ) if spec_for(r,s))

def spec_for(r,s=None):
    s=s or SCHEMAS.get(r.typ)
    if not s:return None
    parts=list(fields(r.data()))
    if s.env_mode:
        blobs=[b for k,b in parts if k==s.tag]
        if s.env_mode=='climate':
            if len(blobs)!=1 or len(blobs[0])%12 or len(blobs[0])>4096*12:return None
            if any(not w or not 0<=chance<=100 or glob for w,chance,glob in struct.iter_unpack('<IiI',blobs[0])):return None
        elif s.env_mode=='acoustic':
            if len(blobs)!=5 or any(len(b)!=4 for b in blobs):return None
        elif not blobs or len(blobs)>4096 or any(len(b)!=8 or not struct.unpack_from('<I',b)[0] or struct.unpack_from('<I',b,4)[0]>3 for b in blobs):return None
        positions=[i for i,(k,b) in enumerate(parts) if k==s.tag]
        return s if positions==list(range(positions[0],positions[-1]+1)) else None
    if s.effect:
        from ftt.records.record_conditions import effect_groups
        try:groups=effect_groups(parts)
        except ValueError:return None
        if len(groups)>4096 or any(struct.unpack_from('<I',b,12)[0]>2 for a,b,c in groups):return None
        return s
    if s.counted and any(k=='COED' for k,b in parts):return None
    if any(len(b)!=s.size for k,b in parts if k==s.tag):return None
    if sum(k==s.tag for k,b in parts)>4096:return None
    if s.leveled:
        if any(b[2:4]!=b'\0\0' or b[10:12]!=b'\0\0' or not 1<=struct.unpack_from('<h',b)[0]<=32767 or not 1<=struct.unpack_from('<h',b,8)[0]<=32767 for k,b in parts if k==s.tag):return None
        if any(k=='LLCT' for k,b in parts):return None
    elif s.counted and any(struct.unpack_from('<i',b,4)[0]<1 for k,b in parts if k==s.tag):return None
    if s.actor_mode=='membership' and (not any(k=='ACBS' for k,b in parts) or any(b[5:]!=b'\0\0\0' or struct.unpack_from('<b',b,4)[0]<0 for k,b in parts if k==s.tag)):return None
    if s.actor_mode=='relation' and any(struct.unpack_from('<I',b,8)[0]>3 for k,b in parts if k==s.tag):return None
    if r.typ in ('NPC_','CREA'):
        required={'CNTO':'AIDT','PKID':'AIDT','SPLO':'EITM' if any(k=='EITM' for k,b in parts) else 'EAMT'}.get(s.tag)
        if required and not any(k==required for k,b in parts):return None
    # Don't silently reorder interspersed unrelated fields.
    pos=[i for i,(k,b) in enumerate(parts) if k==s.tag]
    if pos and pos!=list(range(pos[0],pos[-1]+1)):return None
    return s

def dumps(entries):return json.dumps(entries,separators=(',',':'))
def parse(s,value):
    try:rows=json.loads(value)
    except (TypeError,ValueError):raise ValueError(s.label+': invalid list data.') from None
    if s.condition:
        from ftt.records.record_conditions import validate
        return validate(rows)
    if not isinstance(rows,list) or len(rows)>4096:raise ValueError(s.label+': maximum 4096 entries.')
    if s.effect and not rows:raise ValueError('At least one effect is required.')
    for row in rows:
        if not isinstance(row,list) or (len(row)!=s.width and not (s.effect and len(row)==7)) or not isinstance(row[0],str) or not re.fullmatch(r'(?:[0-9a-fA-F]{8}|[^:/\\]+\.(?:esm|esp):[0-9a-fA-F]{6}|project:[0-9a-fA-F]{6})',row[0],re.I):raise ValueError(s.label+': invalid reference entry.')
        if s.env_mode and (type(row[1]) is not int or not 0<=row[1]<={'climate':100,'weather_sound':3,'acoustic':4}[s.env_mode]):raise ValueError('Invalid weather chance or sound slot.')
        if s.effect and (any(type(n) is not int for n in row[1:6]) or any(not 0<=n<=4294967295 for n in row[1:4]) or row[4] not in (0,1,2) or not -2147483648<=row[5]<=2147483647):raise ValueError('Invalid magnitude, area, duration, delivery or actor value.')
        if s.effect and len(row)==7:
            from ftt.records.record_conditions import validate
            validate(row[6])
        if s.actor_mode=='membership' and (type(row[1]) is not int or not 0<=row[1]<=127):raise ValueError('Faction rank must be 0–127.')
        if s.actor_mode=='relation' and (type(row[1]) is not int or not -2147483648<=row[1]<=2147483647 or type(row[2]) is not int or not 0<=row[2]<=3):raise ValueError('Invalid faction disposition or reaction.')
        if s.perk and (type(row[1]) is not int or not 1<=row[1]<=255 or type(row[2]) is not int or not 0<=row[2]<=255):raise ValueError('Rank must be 1–255 and priority 0–255.')
        if s.counted and (type(row[1]) is not int or not 1<=row[1]<=s.max_quantity):raise ValueError(f'Quantity must be between 1 and {s.max_quantity}.')
        if s.leveled and (type(row[2]) is not int or not 1<=row[2]<=32767):raise ValueError('Level must be between 1 and 32767.')
    if s.env_mode=='acoustic' and len({r[1] for r in rows})!=len(rows):raise ValueError('Each ambient sound slot can contain only one sound.')
    return rows

def read(r,s):
    if s.env_mode:
        blobs=[b for k,b in fields(r.data()) if k==s.tag]
        if s.env_mode=='climate':return dumps([[f'{w:08X}',chance] for w,chance,_ in struct.iter_unpack('<IiI',blobs[0])])
        if s.env_mode=='acoustic':return dumps([[f'{n:08X}',i] for i,b in enumerate(blobs) for n in struct.unpack('<I',b) if n])
        return dumps([[f'{w:08X}',kind] for b in blobs for w,kind in [struct.unpack('<II',b)]])
    if r.typ=='PERK':
        from ftt.records.record_perks import requirements,abilities
        return dumps((requirements if s.condition else abilities)(list(fields(r.data()))))
    if s in NARRATIVE_CONDITIONS.values():
        from narrative_schema import condition_rows
        return dumps(condition_rows(r.typ,list(fields(r.data()))))
    if s.condition:
        from ftt.records.record_conditions import recipe_rows,package_rows
        return dumps((package_rows if r.typ=='PACK' else recipe_rows)(list(fields(r.data()))))
    if s.effect:
        from ftt.records.record_conditions import effect_groups
        return dumps([[f'{struct.unpack("<I",a)[0]:08X}',*struct.unpack('<IIIIi',b)]+([c] if c else []) for a,b,c in effect_groups(list(fields(r.data())))])
    if s.paired:
        parts=list(fields(r.data()));return dumps([[f'{struct.unpack("<I",b)[0]:08X}',struct.unpack('<I',parts[i+1][1])[0]] for i,(k,b) in enumerate(parts) if k==s.tag])
    if s.actor_mode:
        fmt='<Ib3x' if s.actor_mode=='membership' else '<IiI'
        return dumps([[f'{v[0]:08X}',*v[1:]] for k,b in fields(r.data()) if k==s.tag for v in [struct.unpack(fmt,b)]])
    return dumps([[f'{struct.unpack_from("<I",b,s.offset)[0]:08X}']+([struct.unpack_from('<h',b,8)[0],struct.unpack_from('<h',b)[0]] if s.leveled else [struct.unpack_from('<i',b,4)[0]] if s.counted else []) for k,b in fields(r.data()) if k==s.tag])

def local_targets(index,edits):
    from world_records import PLACEABLE
    out={}
    for e in edits:
        if e['kind']=='global':out[e['local']]=('GLOB',e['edid'])
        elif e['kind'] in ('duplicate','new'):
            from ftt.records.record_defaults import edit_row
            r=edit_row(index,e)
            if r and r.typ not in PLACEABLE:out[e['local']]=(r.typ,e['changes'].get('EDID',r.edid))
    return out

def resolve(index,source,s,token,locals):
    if token.lower().startswith('project:'):
        n=int(token.split(':')[1],16);target=locals.get(n)
        if not target or (s.types and target[0] not in s.types):raise ValueError('Missing or incompatible project record: '+token)
        return ('@project',n)
    if ':' in token:
        owner,n=token.rsplit(':',1);identity=(owner.lower(),int(n,16))
    else:
        n=int(token,16);ctx=index.sources[source].context
        if not n or n>>24>=len(ctx):raise ValueError('Invalid list reference: '+token)
        identity=(ctx[n>>24],n&0xffffff)
    r=index.winners.get(identity)
    if not r or r.flags&0x20 or (s.types and r.typ not in s.types):raise ValueError('Missing or incompatible list reference: '+token)
    return identity

def targets(index,row,r,changes,locals):
    from ftt.records.record_conditions import resolve_rows
    out=[]
    for s in specs_for(r):
        if s.key not in changes:continue
        rows=parse(s,changes[s.key])
        if s.condition:out.append((s,resolve_rows(index,row.source,rows,locals)));continue
        resolved=[]
        for a in rows:
            vals=a[1:]
            if s.effect and len(vals)==6:vals=vals[:5]+[resolve_rows(index,row.source,vals[5],locals)]
            resolved.append((resolve(index,row.source,s,a[0],locals),vals))
        if s.actor_mode and len({i for i,v in resolved})!=len(resolved):raise ValueError("Duplicate faction reference.")
        out.append((s,resolved))
    return out

def collection_identities(collection):
    from ftt.records.record_conditions import identities
    s,rows=collection
    if s.condition:return identities(rows)
    return [i for i,v in rows]+[i for _,v in rows if s.effect and len(v)==6 for i in identities(v[5])]

def replace(parts,s,entries):
    # Preserve every unrelated subrecord and the original insertion point.
    if s.effect:
        out=[];i=0;inserted=False
        while i<len(parts):
            k,b=parts[i]
            if k==s.tag:
                if not inserted:out.extend(entries);inserted=True
                i+=2
                while i<len(parts) and parts[i][0]=='CTDA':i+=1
                continue
            out.append((k,b));i+=1
        if not inserted:out.extend(entries)
        return out
    if s.paired:
        out=[];i=0;inserted=False
        while i<len(parts):
            k,b=parts[i]
            if k==s.tag:
                if not inserted:out.extend(entries);inserted=True
                i+=2;continue
            if not inserted and s.tag=='RCIL' and k=='RCOD':out.extend(entries);inserted=True
            out.append((k,b));i+=1
        if not inserted:out.extend(entries)
        return out
    out=[];inserted=False;has_entries=any(k==s.tag for k,b in parts)
    if not has_entries and s.tag in ('SNAM','XNAM','SPLO','PKID'):
        if s.tag in ('SNAM','PKID'):
            anchor='ACBS' if s.tag=='SNAM' else 'AIDT'
            pos=next((i+1 for i,(k,b) in enumerate(parts) if k==anchor),None)
        elif s.tag=='SPLO':pos=next((i for i,(k,b) in enumerate(parts) if k in ('EITM','EAMT')),None)
        else:pos=next((i for i,(k,b) in enumerate(parts) if k not in ('EDID','FULL','DESC')),len(parts))
        if pos is None:raise ValueError('Cannot insert collection: missing layout anchor.')
        return parts[:pos]+entries+parts[pos:]
    for k,b in parts:
        if k==s.tag:
            if not inserted:out.extend(entries);inserted=True
            continue
        if not has_entries and not inserted and s.leveled and k in ('MODL','MODB','MODT','MODS','MODD'):
            out.extend(entries);inserted=True
        if not has_entries and not inserted and not s.leveled and s.counted and k in (('AIDT',) if s.label=='Carried inventory' else ('DEST','DATA','SNAM','QNAM','RNAM')):
            out.extend(entries);inserted=True
        out.append((k,b))
    if not inserted:out.extend(entries)
    return out

def encode_entries(parts,collections,context):
    for collection in collections:parts=encode_one(parts,collection,context)
    return parts

def encode_one(parts,collection,context):
    s,rows=collection;slots={n:i for i,n in enumerate(context)};slots['@project']=len(context)
    if s.env_mode:
        def form(ident):return slots[ident[0]]<<24|ident[1]
        if s.env_mode=='climate':entries=[(s.tag,b''.join(P('<IiI',form(i),v[0],0) for i,v in rows))]
        elif s.env_mode=='acoustic':
            sounds={v[0]:form(i) for i,v in rows};entries=[(s.tag,P('<I',sounds.get(n,0))) for n in range(5)]
        else:entries=[(s.tag,P('<II',form(i),v[0])) for i,v in rows]
        return replace(parts,s,entries)
    if s.perk:
        from ftt.records.record_perks import replace_abilities
        return replace_abilities(parts,rows,slots)
    if s in NARRATIVE_CONDITIONS.values():
        from narrative_schema import condition_anchor
        from ftt.records.record_conditions import encode
        typ=next(t for t,v in NARRATIVE_CONDITIONS.items() if v is s)
        start,end=condition_anchor(typ,parts)
        return parts[:start]+encode(rows,slots)+parts[end:]
    if s is PACKAGE_CONDITIONS:
        from ftt.records.record_conditions import package_anchor,encode
        start,end=package_anchor(parts)
        return parts[:start]+encode(rows,slots)+parts[end:]
    if s is PERK_REQUIREMENTS:
        from ftt.records.record_conditions import encode
        from ftt.records.record_perks import split
        prefix,tail=split(parts)
        return [(k,b) for k,b in prefix[:-1] if k!='CTDA']+encode(rows,slots)+prefix[-1:]+tail
    if s.condition:
        from ftt.records.record_conditions import encode
        out=[];inserted=False
        for k,b in parts:
            if k=='CTDA':continue
            if k=='DATA' and not inserted:out.extend(encode(rows,slots));inserted=True
            out.append((k,b))
        return out
    if s.effect:
        from ftt.records.record_conditions import encode
        entries=[]
        for ident,vals in rows:
            entries.extend(((s.tag,P('<I',slots[ident[0]]<<24|ident[1])),('EFIT',P('<IIIIi',*vals[:5]))))
            if len(vals)==6:entries.extend(encode(vals[5],slots))
        return replace(parts,s,entries)
    if s.paired:
        entries=[part for ident,qty in rows for part in ((s.tag,P('<I',slots[ident[0]]<<24|ident[1])),('RCQY',P('<I',qty[0])))];return replace(parts,s,entries)
    if s.actor_mode:
        fmt='<Ib3x' if s.actor_mode=='membership' else '<IiI'
        return replace(parts,s,[(s.tag,P(fmt,slots[ident[0]]<<24|ident[1],*vals)) for ident,vals in rows])
    entries=[(s.tag,P('<h2xIh2x',qty[1],slots[ident[0]]<<24|ident[1],qty[0]) if s.leveled else P('<I',slots[ident[0]]<<24|ident[1])+(P('<i',qty[0]) if s.counted else b'')) for ident,qty in rows]
    return replace(parts,s,entries)


def validate_loot_graph(index, staged, context):
    """Check recursive leveled-record chains reachable from records emitted by this patch."""
    from core import U
    cache={};roots=[]
    def ident(n,ctx):
        slot=n>>24
        return (ctx[slot],n&0xffffff) if n and slot<len(ctx) else None
    output_ctx=tuple(context)+('@project',)
    for form,parts in staged:
        key=ident(form,output_ctx);roots.append(key)
        cache[key]=[ident(U('<I',b,4)[0],output_ctx) for k,b in parts if k=='LVLO' and len(b)==12]
    def children(key):
        if key not in cache:
            row=index.winners.get(key)
            if not row or row.typ not in ('LVLI','LVLN','LVLC') or row.flags&0x20:cache[key]=[]
            else:
                ctx=index.sources[row.source].context
                cache[key]=[ident(U('<I',b,4)[0],ctx) for k,b in fields(index.read(row).data()) if k=='LVLO' and len(b)==12]
        return cache[key]
    visited=set()
    for root in roots:
        if root in visited:continue
        active={root};stack=[(root,iter(children(root)))]
        while stack:
            key,it=stack[-1]
            try:child=next(it)
            except StopIteration:
                stack.pop();active.remove(key);visited.add(key);continue
            if child is None or child in visited:continue
            if child in active:raise ValueError('Recursive leveled loot list: '+str(child[0])+':'+f'{child[1]:06X}')
            active.add(child);stack.append((child,iter(children(child))))
