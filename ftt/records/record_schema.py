"""Conservative typed FNV field definitions. Never resize or infer opaque structures.
Sources: tes5edit.github.io/fopdoc/FalloutNV/Records/{MISC,KEYM,WEAP,ARMO,NPC_}.html
and Records/Subrecords/ACBS.html. All offsets are little-endian.
"""
from dataclasses import dataclass
import math, struct, re
from core import fields

@dataclass(frozen=True)
class Property:
    key: str
    label: str
    section: str
    help: str
    tag: str = ''
    size: int = 0
    offset: int = 0
    fmt: str = ''
    low: float = 0
    high: float = 0
    mask: int = 0
    types: tuple = ()
    nullable: bool = True
    choices: tuple = ()
    scale: int = 1
    @property
    def kind(self):
        return 'color' if self.fmt=='3s' else 'reference' if self.types else 'flag' if self.mask else 'enum' if self.choices else 'number' if self.fmt else 'text'
    def read(self,b):
        n=struct.unpack_from('<'+self.fmt,b,self.offset)[0]
        if self.fmt=='3s':return '#'+n.hex().upper()
        if self.types:return f'{n:08X}'
        if self.mask:return '1' if n&self.mask else '0'
        return str(n/self.scale) if self.scale!=1 else str(n)
    def write(self,b,value):
        if self.fmt=='3s':
            if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):raise ValueError(self.label+': choose an RGB color (#RRGGBB).')
            out=bytearray(b);out[self.offset:self.offset+3]=bytes.fromhex(value[1:]);return bytes(out)
        if self.types:
            if isinstance(value,str) and re.fullmatch(r'(?:[^:/\\]+\.(?:esm|esp)|project):[0-9a-fA-F]{6}',value,re.I):
                n=1  # Placeholder; exporter encodes stable owner identity after dependency planning.
            elif isinstance(value,str) and re.fullmatch(r'[0-9a-fA-F]{8}',value):n=int(value,16)
            else:raise ValueError(self.label+': select a valid reference.')
            if not n and not self.nullable:raise ValueError(self.label+' cannot be empty.')
        elif self.mask:
            if value not in ('0','1'):raise ValueError(self.label+': invalid flag.')
            old=struct.unpack_from('<'+self.fmt,b,self.offset)[0];n=(old|self.mask) if value=='1' else (old&~self.mask)
        else:
            try:n=float(value) if self.fmt=='f' or self.scale!=1 else int(value)
            except (ValueError,TypeError):raise ValueError(self.label+': enter a '+('number' if self.fmt=='f' else 'whole number')+'.') from None
            if not math.isfinite(n) or not self.low<=n<=self.high:raise ValueError(f'{self.label}: must be between {self.low:g} and {self.high:g}.')
            if self.choices and n not in dict(self.choices):raise ValueError(self.label+': select a supported option.')
            if self.scale!=1:n=round(n*self.scale)
        out=bytearray(b);struct.pack_into('<'+self.fmt,out,self.offset,n);return bytes(out)

def num(tag,size,offset,fmt,key,label,section,low,high,help):
    return Property(tag+'.'+key,label,section,help,tag,size,offset,fmt,low,high)
def ref(tag,label,types,section='References',nullable=True):
    return Property(tag,label,section,'Choose an existing '+ ' / '.join(types)+' record. Required masters are added automatically at export.',tag,4,0,'I',types=types,nullable=nullable)
def flag(tag,size,key,label,mask,help):
    return Property(tag+'.'+key,label,'Actor flags',help,tag,size,0,'I',mask=mask)

ITEM=[num('DATA',8,0,'i','value','Value (caps)','Item stats',0,2147483647,'Base price before barter modifiers.'),num('DATA',8,4,'f','weight','Weight','Item stats',0,1000000,'Inventory weight per item.')]
WEAPON=[num('DATA',15,0,'i','value','Value (caps)','Weapon stats',0,2147483647,'Base inventory price.'),num('DATA',15,4,'i','health','Condition / health','Weapon stats',0,2147483647,'Maximum weapon condition.'),num('DATA',15,8,'f','weight','Weight','Weapon stats',0,1000000,'Inventory weight.'),num('DATA',15,12,'h','damage','Base damage','Weapon stats',0,32767,'Base damage before game modifiers.'),num('DATA',15,14,'B','clip','Clip size','Weapon stats',0,255,'Rounds per reload.')]
ACTOR=[flag('ACBS',24,'essential','Essential',2,'Actor is protected from ordinary death.'),flag('ACBS',24,'respawn','Respawn',8,'Actor can respawn when its cell resets.'),num('ACBS',24,4,'H','fatigue','Fatigue','Actor stats',0,65535,'Base fatigue.'),num('ACBS',24,6,'H','barter','Barter gold','Actor stats',0,65535,'Base merchant gold; other merchant configuration is separate.'),num('ACBS',24,14,'H','speed','Speed multiplier (%)','Actor stats',0,65535,'Movement speed multiplier; 100 is normal.')]
NPC=ACTOR+[flag('ACBS',24,'female','Female',1,'Actor sex flag. Changing it alone does not regenerate FaceGen.'),num('DATA',11,0,'i','health','Base health','Actor stats',0,2147483647,'Base health, before calculated and template stats.')]+[num('DATA',11,4+i,'B',s.lower(),s,'SPECIAL',1,10,'Base SPECIAL attribute; templates and auto-calc can override it.') for i,s in enumerate(['Strength','Perception','Endurance','Charisma','Intelligence','Agility','Luck'])]+[num('NAM6',4,0,'f','height','Height multiplier','Appearance',0.1,10,'Scale relative to race height.'),num('NAM7',4,0,'f','weight','Body weight','Appearance',0,1000000,'Stored actor weight value.'),ref('RNAM','Race',('RACE',),'Appearance',False),ref('CNAM','Class',('CLAS',),'Actor stats',False),ref('VTCK','Voice type',('VTYP',),'Appearance'),ref('HNAM','Hair',('HAIR',),'Appearance'),ref('ENAM','Eyes',('EYES',),'Appearance'),ref('ZNAM','Combat style',('CSTY',)),ref('INAM','Death item list',('LVLI',))]
# AMMO DATA = 13 bytes; DAT2 = 20 bytes (FNV only). Do not guess shorter layouts.
# https://tes5edit.github.io/fopdoc/FalloutNV/Records/AMMO.html
AMMO=[num('DATA',13,0,'f','speed','Speed','Ammunition stats',0,1000000,'Base ammunition speed.'),num('DATA',13,8,'i','value','Value (caps)','Ammunition stats',0,2147483647,'Base inventory price.'),num('DATA',13,12,'B','clip','Clip rounds','Ammunition stats',0,255,'Rounds per clip.'),num('DAT2',20,0,'I','projectiles','Projectiles per shot','Ammunition stats',0,65535,'Projectile count per shot.'),num('DAT2',20,8,'f','weight','Weight','Ammunition stats',0,1000000,'Weight per round.'),num('DAT2',20,16,'f','consumed','Consumed percentage','Ammunition stats',0,100,'Stored consumed-ammo percentage.'),ref('YNAM','Pickup sound',('SOUN',)),ref('ZNAM','Drop sound',('SOUN',))]
SCRIPTS={'MISC','KEYM','WEAP','ARMO','NPC_','CREA','AMMO'}
LOOT=[num('LVLD',1,0,'B','chance','Chance none (%)','Loot settings',0,100,'Probability that the list returns no item (unless overridden by a global).'),Property('LVLF.all_levels','Calculate from all eligible levels','Loot settings','Include lower-level entries, not only the highest eligible level.','LVLF',1,0,'B',mask=1),Property('LVLF.each','Calculate for each item','Loot settings','Roll individually for each requested item.','LVLF',1,0,'B',mask=2),Property('LVLF.use_all','Use all eligible entries','Loot settings','Return all eligible entries instead of randomly selecting one.','LVLF',1,0,'B',mask=4),ref('LVLG','Chance-none global',('GLOB',),'Loot settings')]
RECIPE_SKILLS=((-1,'None'),(32,'Barter'),(34,'Energy Weapons'),(35,'Explosives'),(36,'Lockpick'),(37,'Medicine'),(38,'Melee Weapons'),(39,'Repair'),(40,'Science'),(41,'Guns'),(42,'Sneak'),(43,'Speech'),(44,'Survival'),(45,'Unarmed'))
SCHEMAS={'RCPE':[Property('DATA.skill','Required skill','Crafting requirements','Select the skill used for the recipe minimum. Additional conditions are evaluated separately.','DATA',16,0,'i',-1,45,choices=RECIPE_SKILLS),num('DATA',16,4,'I','level','Required skill level','Crafting requirements',0,100,'Minimum value of the selected recipe skill. Additional conditions are evaluated separately.'),Property('DATA.category','Crafting category','Crafting requirements','Select a crafting category.','DATA',16,8,'I',types=('RCCT',)),Property('DATA.subcategory','Crafting subcategory','Crafting requirements','Select a crafting subcategory.','DATA',16,12,'I',types=('RCCT',))],'RCCT':[Property('DATA.subcategory','Subcategory','Crafting requirements','Marks this category as a subcategory.','DATA',1,0,'B',mask=1)],'LVLI':LOOT,'AMMO':AMMO,'MISC':ITEM+[ref('YNAM','Pickup sound',('SOUN',)),ref('ZNAM','Drop sound',('SOUN',))],'KEYM':ITEM,'WEAP':WEAPON+[ref('NAM0','Ammunition',('AMMO','FLST')),ref('REPL','Repair list',('FLST',)),ref('YNAM','Pickup sound',('SOUN',)),ref('ZNAM','Drop sound',('SOUN',))],'ARMO':[num('DNAM',12,4,'f','dt','Damage threshold','Armor stats',0,1000000,'Flat damage reduction before other modifiers.'),ref('REPL','Repair list',('FLST',)),ref('YNAM','Pickup sound',('SOUN',)),ref('ZNAM','Drop sound',('SOUN',))],'NPC_':NPC,'CREA':ACTOR}
from ftt.actors.equipment_schema import register_equipment
register_equipment(SCHEMAS,SCRIPTS,Property,num,ref)
from progression_schema import register_progression
register_progression(SCHEMAS,Property,num)
from ftt.actors.actor_schema import register_actors
register_actors(SCHEMAS,Property,num,ref)
from ftt.actors.behavior_schema import register_behavior,dynamic_package_properties
register_behavior(SCHEMAS,Property,num,ref)
from environment_schema import register_environment,TEXT_FIELDS as ENV_TEXT_FIELDS
register_environment(SCHEMAS,Property,num,ref)
from object_schema import register_objects,TEXT_FIELDS as OBJECT_TEXT_FIELDS,dynamic_properties,dynamic_text,text_slots
register_objects(SCHEMAS,SCRIPTS,Property,num,ref)
from narrative_schema import register as register_narrative
register_narrative(SCHEMAS,Property,num)
for _typ in ('LVLN','LVLC'):
    SCHEMAS[_typ]=[p for p in LOOT if p.key in ('LVLD.chance','LVLF.all_levels','LVLF.each')]
COMMON={k:Property(k,l,'Identity & assets',h) for k,l,h in [('EDID','Editor ID','Unique internal name. New records only.'),('FULL','Display name','Name visible in game.'),('MODL','Model path','Relative path to an existing NIF model.'),('FLTV','Float value','Value of the global variable.')]}
# Existing equipment asset fields only; optional absent fields are not synthesized.
MODEL_FIELDS={'ARMO':{'MODL':'Male equipped model','MOD2':'Male world model','MOD3':'Female equipped model','MOD4':'Female world model'},'WEAP':{'MODL':'Main model','MOD2':'Shell casing model','MOD3':'Scope model','MOD4':'World model',**{f'MWD{i}':f'Model with modification combination {label}' for i,label in enumerate(('1','2','1 + 2','3','1 + 3','2 + 3','1 + 2 + 3'),1)}}}
TEXT_FIELDS={'CLAS':{'DESC':'Description'},'RACE':{'DESC':'Description'},'AMMO':{'ONAM':'Short name','QNAM':'Abbreviation'},'IMOD':{'DESC':'Description'},'PERK':{'DESC':'Description','ICON':'Perk icon path','MICO':'Small icon path'},'MGEF':{'DESC':'Description','ICON':'Icon path','MICO':'Small icon path'}}

TEXT_FIELDS.update(ENV_TEXT_FIELDS)
TEXT_FIELDS.update(OBJECT_TEXT_FIELDS)

def text_properties(r):
    result={k:COMMON[k] for k in (('EDID','FULL') if r.typ=='RACE' else ('EDID','FULL','MODL'))}
    for k,label in MODEL_FIELDS.get(r.typ,{}).items():result[k]=Property(k,label,'Models','Relative NIF path. Existing texture swaps and bounds are retained; verify fit in game.')
    for k,label in TEXT_FIELDS.get(r.typ,{}).items():result[k]=Property(k,label,'Identity & assets','Text stored in the original record.')
    result.update(dynamic_text(r,Property))
    for k,(label,_,_) in text_slots(r).items():result[k]=Property(k,label,'Narrative text' if r.typ in ('QUST','INFO') else 'Menu entries','Edit text; existing conditions and scripts stay attached to their slots.')
    return result

def is_model_property(typ,key):return key=='MODL' or (typ,key)==('PROJ','NAM1') or key in MODEL_FIELDS.get(typ,{})
# FLTV uses the original writer's float checks.
def property_parts(r):
    parts=list(fields(r.data()))
    if r.typ=='PERK':
        end=next((i for i,(k,b) in enumerate(parts) if k=='PRKE'),len(parts));return parts[:end]
    from ftt.records.record_defaults import with_optional
    return with_optional(r.typ,parts)

def typed_properties(r):
    parts=property_parts(r);out={}
    for p in SCHEMAS.get(r.typ,[])+dynamic_properties(r,parts,Property,num,ref)+(dynamic_package_properties(parts,Property,num) if r.typ=='PACK' else [])+([ref('SCRI','Attached script',('SCPT',))] if r.typ in SCRIPTS else []):
        matches=[b for k,b in parts if k==p.tag]
        if len(matches)==1 and len(matches[0])==p.size:
            if r.typ in ('NPC_','CREA') and p.key in ('ACBS.level','ACBS.level_mult'):
                scaled=bool(struct.unpack_from('<I',matches[0])[0]&128)
                if scaled!=(p.key=='ACBS.level_mult'):continue
            if r.typ=='MGEF' and p.key=='DATA.actor_value' and struct.unpack_from('<I',matches[0],64)[0]!=0:continue
            out[p.key]=p
    return out

def values(r):
    parts=dict(property_parts(r));return {k:p.read(parts[p.tag]) for k,p in typed_properties(r).items()}

def reference_identity(index,source,p,value,locals=None):
    if isinstance(value,str) and value.lower().startswith('project:'):
        from ftt.records.record_lists import resolve
        return resolve(index,source,p,value,locals or {})
    row=reference_row(index,source,p,value)
    return row.identity if row else None

def reference_row(index,source,p,value):
    if isinstance(value,str) and ':' in value:
        owner,local=value.rsplit(':',1)
        if not re.fullmatch(r'[0-9a-fA-F]{6}',local):raise ValueError(p.label+': invalid reference identity.')
        row=index.winners.get((owner.lower(),int(local,16)))
        if not row or row.typ not in p.types or row.flags&0x20:raise ValueError(p.label+': reference is missing, deleted, or has the wrong record type.')
        return row
    n=int(value,16)
    if not n:
        if not p.nullable:raise ValueError(p.label+' cannot be empty.')
        return None
    ctx=index.sources[source].context;slot=n>>24
    row=index.winners.get((ctx[slot],n&0xffffff)) if slot<len(ctx) else None
    if not row or row.typ not in p.types or row.flags&0x20:raise ValueError(p.label+': reference is missing, deleted, or has the wrong record type.')
    return row

def reference_options(index,source,p,query='',limit=100,cross=False):
    ctx=index.sources[source].context;slots={n:i for i,n in enumerate(ctx)};words=query.casefold().split();out=[]
    # source identity, not global runtime load order or override source
    for row in index.winners.values():
        if row.typ not in p.types or (not cross and row.owner not in slots) or row.flags&0x20:continue
        local=f'{(slots[row.owner]<<24)|row.object_id:08X}' if row.owner in slots else f'{row.owner}:{row.object_id:06X}'
        text=f'{row.edid or row.name or "(unnamed)"} — {row.name} [{local} · {row.owner}]'+(' + master' if row.owner not in slots else '')
        if all(w in text.casefold() for w in words):out.append((text,local))
    out.sort(key=lambda a:a[0].casefold());return out[:limit],len(out)

def validate_references(index,row,rec,changes,locals=None):
    for k,p in typed_properties(rec).items():
        if p.types and k in changes:reference_identity(index,row.source,p,changes[k],locals)
