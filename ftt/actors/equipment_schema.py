"""FNV equipment presentation schema. Exact-size layouts only.
References: fopdoc FalloutNV/Records/{WEAP,ARMO,AMMO,AMEF,IMOD,ALCH}.html;
xEdit Core/wbDefinitionsFNV.pas (FNV, especially WMI1-3 and ARMO DATA).
"""
def register_equipment(schemas,scripts,Property,num,ref):
    def n(tag,size,off,fmt,key,label,section,lo=0,hi=1000000):
        return num(tag,size,off,fmt,key,label,section,lo,hi,'Stored game property; template bytes outside this field are preserved.')
    def f(tag,size,off,fmt,key,label,section,mask):
        return Property(tag+'.'+key,label,section,'Toggle this flag without changing adjacent flags.',tag,size,off,fmt,mask=mask)
    def e(tag,size,off,fmt,key,label,section,choices):
        return Property(tag+'.'+key,label,section,'Select a documented game option.',tag,size,off,fmt,min(i for i,_ in choices),max(i for i,_ in choices),choices=tuple(choices))
    def r(tag,size,off,key,label,section,types):
        return Property(tag+'.'+key,label,section,'Choose a compatible game or project record.',tag,size,off,'I',types=types)
    def enum(*names):return tuple(enumerate(names))
    def sound(tag,label):return ref(tag,label,('SOUN',),'Audio')
    # Standard FNV DNAM has 204 bytes. Smaller variants remain untouched.
    d='DNAM';sz=204
    schemas['WEAP'] += [n(d,sz,o,'f',k,l,sec,lo,hi) for o,k,l,sec,lo,hi in [
        (4,'anim_mult','Animation multiplier','Animation',0,100),(8,'reach','Reach','Combat',0,1000),
        (16,'min_spread','Minimum spread','Accuracy',0,1000),(20,'spread','Spread','Accuracy',0,1000),
        (28,'fov','Sight field of view','Accuracy',0,180),(44,'min_range','Minimum range','Combat',0,1000000),(48,'max_range','Maximum range','Combat',0,1000000),
        (60,'attack_mult','Attack animation multiplier','Animation',0,100),(64,'fire_rate','Fire rate','Combat',0,10000),
        (68,'ap','Action point override','Combat',0,100000),(84,'condition_mult','Condition damage multiplier','Combat',0,10000),
        (88,'shots_sec','Attack shots / second','Combat',0,10000),(92,'reload','Reload time','Animation',0,10000),(96,'jam','Jam time','Animation',0,10000),
        (116,'limb_mult','Limb damage multiplier','Combat',0,10000),(128,'delay_min','Minimum semi-auto delay','Combat',0,10000),(132,'delay_max','Maximum semi-auto delay','Combat',0,10000)]]
    schemas['WEAP'] += [n(d,sz,14,'B','ammo_use','Ammo per attack','Combat',0,255),n(d,sz,40,'B','vats_chance','Base VATS hit chance','Combat',0,100),n(d,sz,42,'B','projectiles','Projectile count','Combat',0,255),n(d,sz,168,'I','strength_req','Strength requirement','Requirements',0,10),n(d,sz,200,'I','skill_req','Skill requirement','Requirements',0,100),r(d,sz,36,'projectile','Projectile','References',('PROJ',))]
    schemas['WEAP'] += [f(d,sz,12,'B',k,l,'Weapon flags',m) for k,l,m in [('automatic','Automatic',2),('scope','Has scope',4),('cant_drop','Cannot drop',8),('nonplayable','Non-playable',128)]]
    schemas['WEAP'] += [f(d,sz,56,'I',k,l,'Weapon flags',m) for k,l,m in [('player_only','Player only',1),('npc_ammo','NPCs use ammunition',2),('no_jam','No jam after reload',4),('override_ap','Override action points',8),('override_condition','Override condition damage multiplier',128)]]
    mods=enum('None','Damage','Clip capacity','Spread','Weight','Ammo regeneration (shots)','Ammo regeneration (seconds)','Equip time','Fire rate','Projectile speed','Maximum condition','Silence','Split beam','VATS bonus','Zoom','Equip time (alternate)','Suppressor')
    for i in range(3):
        sec=f'Weapon modification {i+1}'
        schemas['WEAP'] += [ref(f'WMI{i+1}','Modification item',('IMOD',),sec),e(d,sz,140+4*i,'I',f'mod{i+1}_effect','Effect',sec,mods),n(d,sz,152+4*i,'f',f'mod{i+1}_a','Value A',sec,-1000000,1000000),n(d,sz,184+4*i,'f',f'mod{i+1}_b','Value B',sec,-1000000,1000000)]
    schemas['WEAP'] += [n('CRDT',16,0,'H','damage','Critical damage','Critical hits',0,65535),n('CRDT',16,4,'f','mult','Critical chance multiplier','Critical hits',0,10000),f('CRDT',16,8,'B','on_death','Apply effect on death','Critical hits',1),r('CRDT',16,12,'effect','Critical effect','Critical hits',('SPEL',)),r('VATS',20,0,'effect','VATS effect','Combat',('SPEL',)),ref('EITM','Object effect',('ENCH','SPEL'),'References'),sound('XNAM','Attack sound (2D)'),sound('NAM9','Equip sound'),sound('NAM8','Unequip sound')]
    schemas['ARMO'] += [n('DATA',12,0,'i','value','Value (caps)','Armor stats',0,2147483647),n('DATA',12,4,'i','health','Condition / health','Armor stats',0,2147483647),n('DATA',12,8,'f','weight','Weight','Armor stats'),Property('DNAM.dr','Damage resistance (%)','Armor stats','Stored in hundredths of a percent.','DNAM',12,0,'h',0,100,scale=100),ref('EITM','Object effect',('ENCH','SPEL'),'References'),ref('BIPL','Biped model list',('FLST',),'References')]
    schemas['ARMO'] += [f('BMDT',8,0,'I',f'slot_{i}',label,'Body slots',1<<i) for i,label in enumerate(('Head','Hair','Upper body','Left hand','Right hand','Weapon','Pip-Boy','Backpack','Necklace','Headband','Hat','Glasses','Nose ring','Earrings','Mask','Choker','Mouth object','Body addon 1','Body addon 2','Body addon 3'))]
    schemas['ARMO'] += [f('BMDT',8,4,'B',k,l,'Armor flags',m) for k,l,m in [('backpack','Has backpack',4),('medium','Medium',8),('power','Power armor',32),('nonplayable','Non-playable',64),('heavy','Heavy',128)]]
    schemas['AMMO'] += [r('DAT2',20,4,'projectile','Projectile','References',('PROJ',)),r('DAT2',20,12,'consumed','Consumed ammunition','References',('AMMO','MISC')),f('DATA',13,4,'B','nonplayable','Non-playable','Ammunition stats',2)]
    schemas['AMEF']=[e('DATA',12,0,'I','type','Affected statistic','Ammo effect',enum('Damage','Damage resistance','Damage threshold','Spread','Weapon condition','Fatigue')),e('DATA',12,4,'I','operation','Operation','Ammo effect',enum('Add','Multiply','Subtract')),n('DATA',12,8,'f','value','Value','Ammo effect',-1000000,1000000)]
    schemas['IMOD']=[n('DATA',8,0,'I','value','Value (caps)','Item stats',0,4294967295),n('DATA',8,4,'f','weight','Weight','Item stats'),sound('YNAM','Pickup sound'),sound('ZNAM','Drop sound')]
    schemas['ALCH']=[n('DATA',4,0,'f','weight','Weight','Consumable stats'),n('ENIT',20,0,'i','value','Value (caps)','Consumable stats',0,2147483647),n('ENIT',20,12,'f','addiction','Addiction chance (stored value)','Consumable stats',0,100),f('ENIT',20,4,'B','food','Food item','Consumable stats',2),f('ENIT',20,4,'B','medicine','Medicine','Consumable stats',4),r('ENIT',20,8,'withdrawal','Withdrawal effect','References',('SPEL',)),r('ENIT',20,16,'consume','Consume sound','Audio',('SOUN',)),sound('YNAM','Pickup sound'),sound('ZNAM','Drop sound')]
    scripts.update(('ALCH','IMOD'))
