"""FNV PACK/CSTY schemas. Type discriminants are inherited from templates.
See https://tes5edit.github.io/fopdoc/FalloutNV/Records/PACK.html and CSTY.html.
Only known exact-length structures are edited; embedded event scripts stay opaque.
"""
import struct
PACKAGE_TYPES={0:'Find',1:'Follow',2:'Escort',3:'Eat',4:'Sleep',5:'Wander',6:'Travel',7:'Accompany',8:'Use item at',9:'Ambush',10:'Flee (not combat)',12:'Sandbox',13:'Patrol',14:'Guard',15:'Dialogue',16:'Use weapon'}
REFS=('REFR','ACHR','ACRE','PGRE','PMIS','PLYR')
OBJECTS=('ACTI','DOOR','STAT','FURN','CREA','SPEL','NPC_','CONT','ARMO','AMMO','MISC','WEAP','BOOK','KEYM','ALCH','LIGH','CHIP','CMNY','CCRD','IMOD')
TARGET_OBJECTS=OBJECTS+('LVLN','LVLC','FACT','FLST','IDLM')
OBJECT_KINDS=tuple((i,n) for i,n in enumerate(('None','Activators','Armor','Books','Clothing','Containers','Doors','Ingredients','Lights','Miscellaneous','Flora','Furniture','Any weapon','Ammo','NPCs','Creatures','Keys','Alchemy','Food','Combat wearable','Wearable','Ranged weapons','Melee weapons','No weapons','Any actor effect','Target effect','Touch effect','Self effect','Unknown','Any actor')) if i!=28)

def package_type(parts):
    b=[b for k,b in parts if k=='PKDT']
    return b[0][4] if len(b)==1 and len(b[0])==12 else None

def reference_layout(tag,b):
    if tag in ('PLDT','PLD2') and len(b)==12:
        kind=struct.unpack_from('<I',b)[0]
        if kind in (0,1,4):return [(4,{0:REFS,1:('CELL',),4:OBJECTS}[kind])]
        if kind==5:return []
        if kind in (2,3,6,7) and b[4:8]==b'\0'*4:return []
    if tag in ('PTDT','PTD2') and len(b)==16:
        kind=struct.unpack_from('<i',b)[0]
        if kind in (0,1):return [(4,REFS if kind==0 else TARGET_OBJECTS)]
        if kind==2:return []
        if kind==3 and b[4:8]==b'\0'*4:return []
    return None

def register_behavior(schemas,Property,num,ref):
    def n(tag,size,off,fmt,key,label,sec,lo,hi):return num(tag,size,off,fmt,key,label,sec,lo,hi,'Stored engine setting. Test the resulting behavior in game.')
    def e(tag,size,off,fmt,key,label,sec,opts):return Property(tag+'.'+key,label,sec,'Choose a documented value.',tag,size,off,fmt,min(v for v,_ in opts),max(v for v,_ in opts),choices=opts)
    def f(tag,size,off,fmt,key,label,sec,mask):return Property(tag+'.'+key,label,sec,'Toggle this flag; other bits are preserved.',tag,size,off,fmt,mask=mask)
    days=tuple(enumerate(('Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Weekdays','Weekends','Mon / Wed / Fri','Tue / Thu')))
    schemas['PACK']=[e('PSDT',8,1,'b','day','Day of week','Schedule',((-1,'Any day'),)+days),n('PSDT',8,2,'B','date','Day of month (0 = any)','Schedule',0,31),e('PSDT',8,3,'b','hour','Start hour','Schedule',((-1,'Any time'),)+tuple((h,f'{h:02}:00') for h in range(24))),n('PSDT',8,4,'i','duration','Duration (hours)','Schedule',0,2147483647),ref('CNAM','Combat style override',('CSTY',),'Behavior'),n('IDLT',4,0,'f','timer','Idle timer','Idle behavior',0,1000000),f('IDLF',1,0,'B','sequence','Run idles in sequence','Idle behavior',1),f('IDLF',1,0,'B','once','Run idles once','Idle behavior',4)]
    for key,label,bit in [('services','Offers services',0),('reach','Must reach location',1),('complete','Must complete',2),('near','Continue if player nearby',9),('daily','Once per day',10),('run','Always run',13),('sneak','Always sneak',17),('swim','Allow swimming',18),('falls','Allow falls',19),('head','Disable head tracking',20),('unequip','Weapons unequipped',21),('defend','Defensive combat',22),('drawn','Weapon drawn',23),('no_idle','No idle animations',24),('combat','Continue during combat',26)]:
        schemas['PACK'].append(f('PKDT',12,0,'I',key,label,'Behavior',1<<bit))
    for key,label,bit in [('hello','Greet player',0),('talk','Random conversations',1),('observe','Observe combat',2),('react','React to player actions',4),('friendly','Friendly fire comments',5),('aggro','Aggro radius behavior',6),('chatter','Idle chatter',7),('radiation','Avoid radiation',8)]:schemas['PACK'].append(f('PKDT',12,6,'H',key,label,'Fallout behavior',1<<bit))
    schemas['CSTY']=[n('CSSD',64,4*i,'f',key,label,'Simple combat',0,hi) for i,key,label,hi in [(0,'cover_radius','Cover search radius',1000000),(1,'cover_chance','Take cover chance (stored value)',100),(2,'wait_min','Wait timer minimum',1000000),(3,'wait_max','Wait timer maximum',1000000),(4,'wait_fire_min','Wait to fire minimum',1000000),(5,'wait_fire_max','Wait to fire maximum',1000000),(6,'fire_min','Fire timer minimum',1000000),(7,'fire_max','Fire timer maximum',1000000),(8,'range_min','Ranged range multiplier minimum',1000000),(11,'range_max','Ranged range multiplier maximum',1000000),(12,'fov','Maximum targeting FOV',360),(13,'radius','Combat radius',1000000),(14,'semi_min','Semi-auto delay multiplier minimum',1000000),(15,'semi_max','Semi-auto delay multiplier maximum',1000000)]]
    schemas['CSTY'] += [e('CSSD',64,40,'I','weapons','Weapon restrictions','Simple combat',((0,'None'),(1,'Melee only'),(2,'Ranged only')))]
    schemas['CSTY'] += [n('CSTD',92,off,'B',key,label,'Advanced combat',0,100) for off,key,label in [(0,'dodge','Dodge chance (%)'),(1,'lr','Left/right dodge chance (%)'),(36,'block','Block chance (%)'),(37,'attack','Attack chance (%)'),(52,'power','Power attack chance (%)'),(64,'power_normal','Normal power attack chance (%)'),(65,'power_forward','Forward power attack chance (%)'),(66,'power_back','Back power attack chance (%)'),(67,'power_left','Left power attack chance (%)'),(68,'power_right','Right power attack chance (%)'),(85,'rush','Rushing attack chance (%)')]]
    for off,key,label in [(4,'lr','Side dodge'),(12,'forward','Forward dodge'),(20,'back','Back dodge'),(28,'idle','Idle dodge'),(72,'hold','Melee hold')]:
        for delta,suffix in [(0,'min'),(4,'max')]:schemas['CSTY'].append(n('CSTD',92,off+delta,'f',key+'_'+suffix,label+' timer '+suffix,'Advanced combat',0,1000000))
    for key,label,bit in [('attack_percent','Choose attacks by chance',0),('melee_alert','Melee alert allowed',1),('flee','Flee based on survival',2),('threats','Ignore threats',4),('self_damage','Ignore self damage',5),('group_damage','Ignore group damage',6),('spectators','Ignore spectator damage',7),('stealthboy','Cannot use Stealth Boy',8)]:schemas['CSTY'].append(f('CSTD',92,80,'H',key,label,'Combat flags',1<<bit))
    for i,label in enumerate(('Dodge fatigue multiplier','Dodge fatigue base','Encumbrance speed base','Encumbrance speed multiplier','Dodge under attack multiplier','Dodge not under attack multiplier','Back dodge under attack multiplier','Back dodge not under attack multiplier','Forward dodge while attacking multiplier','Forward dodge not attacking multiplier','Block skill multiplier','Block skill base','Block under attack multiplier','Block not under attack multiplier','Attack skill multiplier','Attack skill base','Attack under attack multiplier','Attack not under attack multiplier','Attack during block multiplier','Power attack fatigue base','Power attack fatigue multiplier')):schemas['CSTY'].append(n('CSAD',84,4*i,'f',str(i),label,'Advanced modifiers',-1000000,1000000))

def dynamic_package_properties(parts,Property,num):
    typ=package_type(parts);out=[]
    if typ is None:return out
    for tag,size,section in [('PLDT',12,'Location'),('PLD2',12,'Secondary location'),('PTDT',16,'Target'),('PTD2',16,'Secondary target')]:
        blobs=[b for k,b in parts if k==tag]
        if len(blobs)!=1 or len(blobs[0])!=size:continue
        b=blobs[0];kind=struct.unpack_from('<I',b)[0];layout=reference_layout(tag,b)
        if layout is None:continue
        if layout:
            out.append(Property(tag+'.reference',section+' reference',section,'Reference mode inherited from template.',tag,size,4,'I',types=layout[0][1],nullable=False))
        elif kind==(5 if size==12 else 2):out.append(Property(tag+'.object_type','Object category',section,'Object category in the template target mode.',tag,size,4,'I',0,29,choices=OBJECT_KINDS))
        out.append(num(tag,size,8,'i','distance','Radius' if size==12 else 'Count / distance',section,0,2147483647,'Location/target mode inherited from the template.'))
    def flag(tag,size,off,key,label,mask):return Property(tag+'.'+key,label,'Type-specific behavior','Available for this package type only.',tag,size,off,'H',mask=mask)
    if typ in (5,12):out += [flag('PKDT',12,8,k,l,1<<i) for i,(k,l) in enumerate([('no_eat','No eating'),('no_sleep','No sleeping'),('no_talk','No conversation'),('no_idle_markers','No idle markers'),('no_furniture','No furniture'),('no_wander','No wandering')])]
    if typ==14:out.append(flag('PKDT',12,8,'remain','Remain near guarded reference',4))
    if typ==13:out.append(Property('PKPT.repeat','Repeat patrol','Type-specific behavior','Repeat the existing patrol route.', 'PKPT',2,0,'B',choices=((0,'Once'),(1,'Repeat')),low=0,high=1))
    if typ==2:out.append(num('PKE2',4,0,'I','distance','Escort distance','Type-specific behavior',0,4294967295,'Distance for the existing escort target.'))
    if typ==1:out.append(num('PKFD',4,0,'f','radius','Follow start trigger radius','Type-specific behavior',0,1000000,'Radius around the template start location.'))
    return out

def validate_combat(parts,changes):
    data=dict(parts)
    for tag,size,pairs in [('CSSD',64,[(8,12,'wait'),(16,20,'wait_fire'),(24,28,'fire'),(32,44,'range'),(56,60,'semi')]),('CSTD',92,[(4,8,'lr'),(12,16,'forward'),(20,24,'back'),(28,32,'idle'),(72,76,'hold')])]:
        b=data.get(tag,b'')
        if len(b)!=size:continue
        for a,z,key in pairs:
            if not any(k in changes for k in (tag+'.'+key+'_min',tag+'.'+key+'_max')):continue
            if struct.unpack_from('<f',b,a)[0]>struct.unpack_from('<f',b,z)[0]:raise ValueError(key.replace('_',' ').capitalize()+': minimum must not exceed maximum.')
