"""Native FNV NPC AIDT (20 bytes) and ZNAM combat style configuration.
Reference: https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/AIDT.html
Presets are authoring shortcuts, not new runtime AI or faction changes.
"""
from core import U,P,fid

ENUMS={
    'aggression':('Unaggressive','Aggressive','Very aggressive','Frenzied'),
    'confidence':('Cowardly','Cautious','Average','Brave','Foolhardy'),
    'mood':('Neutral','Afraid','Annoyed','Cocky','Drugged','Pleasant','Angry','Sad'),
    'assistance':('Helps nobody','Helps allies','Helps friends and allies'),
}
OFFSETS={'aggression':0,'confidence':1,'energy':2,'responsibility':3,'mood':4,'assistance':14}
KEYS=set(OFFSETS)|{'radius_enabled','radius','style'}
# Do not change radius, style or vendor/training fields when applying a preset.
PRESETS={
    'Civilian':dict(aggression=0,confidence=1,energy=50,responsibility=80,mood=0,assistance=0),
    'Guard':dict(aggression=1,confidence=3,energy=80,responsibility=90,mood=0,assistance=2),
    'Hostile raider':dict(aggression=2,confidence=3,energy=80,responsibility=10,mood=6,assistance=1),
    'Friendly traveler':dict(aggression=0,confidence=2,energy=60,responsibility=70,mood=5,assistance=2),
    'Frenzied attacker':dict(aggression=3,confidence=4,energy=100,responsibility=0,mood=6,assistance=0),
}

def catalog(m):return getattr(m,'npc_combat_styles',{})

def defaults(r):
    if r is None:raise ValueError('Choose a starting NPC first.')
    from ftt.actors.npc_design import independent
    if not independent(r):raise ValueError('Choose an independent starting actor.')
    tags=r.fields();b=tags.get('AIDT',b'')
    if len(b)!=20:raise ValueError('Starting actor lacks supported 20-byte AI data.')
    return {**{k:b[i] for k,i in OFFSETS.items()},'radius_enabled':bool(b[15]&1),'radius':U('<i',b,16)[0],'style':None}

def validate(d):
    s=d.get('behavior')
    if s is None:return
    if not __import__('original_npcs').editable(d) or not isinstance(s,dict) or set(s)!=KEYS:raise ValueError('Invalid custom NPC behavior')
    for k,hi in {**{k:len(v)-1 for k,v in ENUMS.items()},'energy':100,'responsibility':100,'radius':2147483647}.items():
        if type(s[k])!=int or not 0<=s[k]<=hi:raise ValueError(f'{k.replace("_"," ").title()} must be 0–{hi}')
    if type(s['radius_enabled'])!=bool:raise ValueError('Invalid aggression radius flag')
    n=s['style']
    from dlc import NAMES
    if n is not None and (type(n)!=int or not 0<=n<=0xffffffff or (n!=0 and (not n&0xffffff or n>>24 not in NAMES))):raise ValueError('Invalid combat style FormID')

def required_ids(w):
    if hasattr(w,'_export_npc_styles'):return w._export_npc_styles
    from narrative import state
    return {d['behavior']['style'] for d in state(w)['npcs'].values() if __import__('original_npcs').editable(d) and d.get('behavior') and d['behavior']['style']}

def replace(parts,tag,value,anchors):
    out=[];found=False
    for k,b in parts:
        if k==tag:
            if value is not None and not found:out.append((k,value))
            found=True
        else:out.append((k,b))
    if not found and value is not None:
        i=next((i for i,(k,b) in enumerate(out) if k in anchors),len(out));out.insert(i,(tag,value))
    return out

def apply(parts,d,m):
    validate(d);s=d.get('behavior')
    if s is None:return parts
    tags=dict(parts);raw=tags.get('AIDT',b'')
    if len(raw)!=20:raise ValueError('Starting actor lacks supported 20-byte AI data.')
    b=bytearray(raw)
    for k,i in OFFSETS.items():b[i]=s[k]
    b[15]=(b[15]&~1)|int(s['radius_enabled']);b[16:20]=P('<i',s['radius'])
    out=replace(parts,'AIDT',bytes(b),('PKID','CNAM','DATA'))
    n=s['style']
    if n is not None:
        if n and n not in catalog(m):raise ValueError(f'Combat style {n:08X} is missing. Load its official master or choose another style.')
        out=replace(out,'ZNAM',fid(n) if n else None,('NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7'))
    return out

def translate(parts,lookup):
    out=[]
    for k,b in parts:
        if k=='ZNAM' and len(b)==4:
            n=U('<I',b)[0]
            if n>>24 not in lookup:raise ValueError(f'Missing master for combat style {n:08X}')
            b=fid((lookup[n>>24]<<24)|(n&0xffffff))
        out.append((k,b))
    return out

def preserve_from_narrative(parts,original):
    tags=dict(original)
    parts=replace(parts,'AIDT',tags.get('AIDT'),('PKID','CNAM','DATA','DNAM','PNAM','HNAM','FGGS'))
    return replace(parts,'ZNAM',tags.get('ZNAM'),('NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7'))
