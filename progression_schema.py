"""FNV progression properties; verified against wbDefinitionsFNV and fopdoc MGEF.
Archetypes and associated item are deliberately inherited (coupled union).
"""
def register_progression(schemas,Property,num):
    def n(tag,size,offset,fmt,key,label,section,low,high):
        return num(tag,size,offset,fmt,key,label,section,low,high,'Documented New Vegas property; adjacent bytes are retained.')
    def e(tag,size,offset,fmt,key,label,section,choices):
        return Property(tag+'.'+key,label,section,'Select a documented game option.',tag,size,offset,fmt,min(x for x,_ in choices),max(x for x,_ in choices),choices=choices)
    def f(tag,size,offset,fmt,key,label,section,mask):
        return Property(tag+'.'+key,label,section,'Toggle without changing adjacent flags.',tag,size,offset,fmt,mask=mask)
    def r(offset,key,label,types):
        return Property('DATA.'+key,label,'Visuals & audio','Select a compatible record.','DATA',72,offset,'I',types=types)
    yesno=((0,'No'),(1,'Yes'))
    schemas['PERK']=[e('DATA',5,0,'B','trait','Trait','Progression',yesno),n('DATA',5,1,'B','min_level','Minimum level','Progression',0,255),n('DATA',5,2,'B','ranks','Number of ranks','Progression',1,255),e('DATA',5,3,'B','playable','Playable','Progression',yesno),e('DATA',5,4,'B','hidden','Hidden','Progression',yesno)]
    schemas['SPEL']=[e('SPIT',16,0,'I','type','Actor effect type','Effect settings',((0,'Actor effect'),(1,'Disease'),(2,'Power'),(3,'Lesser power'),(4,'Ability'),(5,'Poison'),(10,'Addiction'))),f('SPIT',16,12,'B','start','Player start effect','Effect settings',4),f('SPIT',16,12,'B','ignore_los','Area ignores line of sight','Effect settings',16),f('SPIT',16,12,'B','always','Script effect always applies','Effect settings',32)]
    schemas['ENCH']=[e('ENIT',16,0,'I','type','Object effect type','Effect settings',((2,'Weapon'),(3,'Apparel'))),f('ENIT',16,12,'B','hide','Hide effect','Effect settings',4)]
    schemas['MGEF']=[f('DATA',72,0,'I',k,l,'Effect flags',m) for k,l,m in [('hostile','Hostile',1),('recover','Recover',2),('detrimental','Detrimental',4),('self','Self delivery',16),('touch','Touch delivery',32),('target','Target delivery',64),('no_duration','No duration',128),('no_magnitude','No magnitude',256),('no_area','No area',512),('persist','Persistent visuals',1024),('painless','Painless',0x1000000),('no_hit','No hit effect',0x8000000),('no_death_dispel','No death dispel',0x10000000)]]
    schemas['MGEF'] += [n('DATA',72,28,'f','projectile_speed','Projectile speed','Visuals & audio',0,1000000),r(24,'light','Light',('LIGH',)),r(32,'shader','Effect shader',('EFSH',)),r(36,'object_shader','Object display shader',('EFSH',)),r(40,'effect_sound','Effect sound',('SOUN',)),r(44,'bolt_sound','Bolt sound',('SOUN',)),r(48,'hit_sound','Hit sound',('SOUN',)),r(52,'area_sound','Area sound',('SOUN',))]
    # Actor value choices only for value-modifier archetype; applied by typed_properties.
    choices=((-1,"None"),)+tuple(enumerate(("Aggression","Confidence","Energy","Responsibility","Mood","Strength","Perception","Endurance","Charisma","Intelligence","Agility","Luck","Action Points","Carry Weight","Critical Chance","Heal Rate","Health","Melee Damage","Damage Resistance","Poison Resistance","Radiation Resistance","Speed Multiplier","Fatigue","Karma","XP")))+tuple(enumerate(("Barter","Big Guns","Energy Weapons","Explosives","Lockpick","Medicine","Melee Weapons","Repair","Science","Guns","Sneak","Speech","Survival","Unarmed"),32))
    if choices:schemas['MGEF'].append(e('DATA',72,68,'i','actor_value','Affected actor value','Effect behavior',choices))
