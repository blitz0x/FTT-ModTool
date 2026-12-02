"""FNV NPC actor configuration, separate from visual appearance.
Layout: xEdit wbDefinitionsFNV NPC_ (ACBS/DATA/DNAM/CNAM), fopdoc.
Only writer-owned fields are changed; unknown bytes and skill offsets survive.
"""
from core import U,P,fid

SPECIAL=('Strength','Perception','Endurance','Charisma','Intelligence','Agility','Luck')
SKILLS=('Barter','Energy Weapons','Explosives','Lockpick','Medicine','Melee Weapons','Repair','Science','Guns','Sneak','Speech','Survival','Unarmed')
SKILL_INDEX=(0,*range(2,14)) # Big Guns is unused in New Vegas.
FLAGS={'essential':2,'respawn':8,'auto_calc':16,'scaled':128}
KEYS=set(FLAGS)|{'level','minimum','maximum','health','special','skills','class'}

def catalog(m):return getattr(m,'npc_classes',{})

def defaults(r,generic=False):
    if r is None:raise ValueError('Choose a starting NPC first.')
    tags=r.fields();a=tags.get('ACBS',b'');b=tags.get('DATA',b'');s=tags.get('DNAM',b'')
    if len(a)!=24 or len(b)<11 or (s and len(s)!=28):raise ValueError('Starting actor lacks supported ACBS, DATA or DNAM records.')
    flags=U('<I',a)[0]
    if flags&256 or any(tags.get('TPLT',b'')):raise ValueError('Choose an independent starting actor.')
    if generic:flags&=~(2|8)
    # An autocalculated actor may omit DNAM; a manual override can create it.
    return {**{k:bool(flags&v) for k,v in FLAGS.items()},'level':U('<H',a,8)[0] or (1000 if flags&128 else 1),'minimum':U('<H',a,10)[0],'maximum':U('<H',a,12)[0],'health':U('<i',b)[0],'special':list(b[4:11]),'skills':[s[i] if s else 0 for i in SKILL_INDEX],'class':None}

def validate(d):
    s=d.get('stats')
    if s is None:return
    if not __import__('original_npcs').editable(d) or not isinstance(s,dict) or set(s)!=KEYS:raise ValueError('Invalid custom NPC stats')
    def integer(v,lo,hi,label):
        if type(v)!=int or not lo<=v<=hi:raise ValueError(f'{label} must be {lo}–{hi}')
    for k in FLAGS:
        if type(s[k])!=bool:raise ValueError('Invalid actor flag: '+k)
    integer(s['level'],1,32767,'Level or multiplier (thousandths)')
    for k in ('minimum','maximum'):integer(s[k],0,32767,k.title()+' level')
    if s['scaled'] and s['maximum'] and s['minimum']>s['maximum']:raise ValueError('Minimum level exceeds maximum level')
    integer(s['health'],0,2147483647,'Base health')
    for k,n in [('special',7),('skills',13)]:
        if not isinstance(s[k],list) or len(s[k])!=n:raise ValueError('Invalid '+k+' array')
        for v in s[k]:integer(v,0,255,k.title()+' value')
    c=s['class']
    if c is not None:
        from dlc import NAMES
        if type(c)!=int or not 0<c<=0xffffffff or not c&0xffffff or c>>24 not in NAMES:raise ValueError('Invalid NPC class ID')

def required_ids(w):
    if hasattr(w,'_export_npc_classes'):return w._export_npc_classes
    from narrative import state
    return {d['stats']['class'] for d in state(w)['npcs'].values() if __import__('original_npcs').editable(d) and d.get('stats') and d['stats']['class'] is not None}

def apply(parts,d,m):
    validate(d);s=d.get('stats')
    if s is None:return parts
    tags=dict(parts);a=tags.get('ACBS',b'');b=tags.get('DATA',b'');skill=tags.get('DNAM',b'')
    if len(a)!=24 or len(b)<11 or (skill and len(skill)!=28):raise ValueError('Starting actor lacks supported stat records')
    flags=U('<I',a)[0];flags=(flags&~sum(FLAGS.values()))|sum(v for k,v in FLAGS.items() if s[k])
    new={'ACBS':P('<I',flags)+a[4:8]+P('<HHH',s['level'],s['minimum'],s['maximum'])+a[14:], 'DATA':P('<i',s['health'])+(b[4:11] if s['auto_calc'] else bytes(s['special']))+b[11:]}
    if not s['auto_calc']:
        v=bytearray(skill or bytes(28))
        for i,n in zip(SKILL_INDEX,s['skills']):v[i]=n
        new['DNAM']=bytes(v)
    if s['class'] is not None:
        if s['class'] not in catalog(m):raise ValueError(f"NPC class {s['class']:08X} is missing. Load its official master or choose another class.")
        new['CNAM']=fid(s['class'])
    result=[]
    for k,b in parts:
        if k=='DATA' and 'CNAM' in new and 'CNAM' not in tags:result.append(('CNAM',new['CNAM']))
        result.append((k,new.get(k,b)))
        if k=='DATA' and 'DNAM' in new and 'DNAM' not in tags:result.append(('DNAM',new['DNAM']))
    return result

def translate(parts,lookup):
    out=[]
    for k,b in parts:
        if k=='CNAM' and len(b)==4:
            n=U('<I',b)[0]
            if n>>24 not in lookup:raise ValueError(f'Missing master for NPC class {n:08X}')
            b=fid((lookup[n>>24]<<24)|(n&0xffffff))
        out.append((k,b))
    return out

def preserve_from_narrative(parts,original):
    # Appearance bundles may predate actor changes, or use a base-only master table.
    # These records are never authored by Character Workshop.
    wanted={k:b for k,b in original if k in ('ACBS','CNAM','DATA','DNAM')}
    out=[];present={k for k,b in parts}
    for k,b in parts:
        if k=='DATA' and 'CNAM' in wanted and 'CNAM' not in present:out.append(('CNAM',wanted['CNAM']))
        if k in ('ACBS','CNAM','DATA','DNAM'):
            if k in wanted:out.append((k,wanted[k]))
        else:out.append((k,b))
        if k=='DATA' and 'DNAM' in wanted and 'DNAM' not in present:out.append(('DNAM',wanted['DNAM']))
    return out
