"""Versioned, source-independent FNV creation recipes. Keep v1 stable for saved projects.
Layouts: https://tes5edit.github.io/fopdoc/FalloutNV/Records.html
Synthetic rows exist only in the editor; never add them to the game index.
"""
from core import P,z,Rec,sub

PRESETS={
 'FLST':('Empty form list','A reusable collection of forms.'),
 'LVLI':('Leveled loot pool','An empty loot pool; add entries before using it.'),
 'LVLN':('Leveled NPC pool','An empty NPC pool; add entries before placing it.'),
 'LVLC':('Leveled creature pool','An empty creature pool; add entries before placing it.'),
 'RCCT':('Crafting category','A new category or subcategory.'),
 'AMEF':('Ammunition effect','A neutral damage multiplier (1.0).'),
 'ECZN':('Encounter zone','Minimum level 1, no owner, resets permitted.'),
 'LGTM':('Lighting template','Neutral lighting and configurable fog.'),
 'GLOB':('Float global','A floating-point variable initialized to zero.'),
 'NOTE':('Text note','A new readable note or text holotape.'),
 'MESG':('Player message','A message box with optional buttons.'),
 'REPU':('Reputation','A new reputation definition.'),
}

def parts(typ,version=1):
    if type(version)!=int or version!=1 or not isinstance(typ,str) or typ not in PRESETS:raise ValueError('Unsupported creation preset')
    out=[('EDID',z('FTTBlank'+typ))]
    if typ in ('LVLI','LVLN','LVLC'):
        out += [('OBND',bytes(12)),('LVLD',b'\0'),('LVLF',b'\1')]
        if typ=='LVLI':out += [('LVLG',bytes(4))]
    elif typ=='RCCT':out += [('FULL',z('New crafting category')),('DATA',b'\0')]
    elif typ=='AMEF':out += [('FULL',z('New ammunition effect')),('DATA',P('<IIf',0,1,1.0))]
    elif typ=='ECZN':out += [('DATA',P('<IbbBB',0,-1,1,0,0))]
    elif typ=='LGTM':out += [('DATA',bytes((64,64,64,0,160,160,160,0,96,96,96,0))+P('<ffiifff',0.,10000.,0,0,1.,10000.,1.))]
    elif typ=='GLOB':out += [('FNAM',b'f'),('FLTV',P('<f',0.))]
    elif typ=='NOTE':out += [('OBND',bytes(12)),('FULL',z('New note')),('DATA',b'\1'),('TNAM',z('Enter note text.'))]
    elif typ=='MESG':out += [('DESC',z('Enter message text.')),('FULL',z('New message')),('INAM',bytes(4)),('DNAM',P('<I',1))]
    elif typ=='REPU':out += [('FULL',z('New reputation')),('DATA',P('<f',100.))]
    return out

def row_for(typ,version=1):
    from records import Row
    parts(typ,version)
    n=0xFF000000+list(PRESETS).index(typ)+1
    return Row('falloutnv.esm',-version,n,'@defaults',n&0xffffff,typ,'FTTBlank'+typ,'','',0,True)

def is_default(row):return row.offset<0 and row==row_for(row.typ,-row.offset) if row.offset<0 else False

def read(row):
    if not is_default(row):raise ValueError('Invalid creation preset row')
    return Rec(row.typ,row.id,0,15,b''.join(sub(k,b) for k,b in parts(row.typ,-row.offset)),())

def edit_row(index,e):
    if e['kind']=='new':return row_for(e['type'],e['preset_version'])
    return index.by_key.get((e.get('source'),e.get('id')))

def capabilities(typ):
    from ftt.records.record_types import TYPES
    from ftt.records.record_schema import SCHEMAS
    from ftt.records.record_lists import all_specs
    t=TYPES[typ]
    return ('Yes' if typ in PRESETS else '—','Yes' if t.duplicate else '—','Yes' if t.override else '—',len(SCHEMAS.get(typ,[])),len(all_specs(typ)))

# Documented optional fields, exposed only on recognized layouts.
OPTIONAL={
 'RCCT':(('EDID','FULL','DATA'),{'FULL':b'\0','DATA':b'\0'}),
 'AMEF':(('EDID','FULL','DATA'),{'FULL':b'\0','DATA':P('<IIf',0,1,1.)}),
 'MESG':(('EDID','DESC','FULL','INAM','DNAM','TNAM','ITXT','CTDA'),{'FULL':b'\0','TNAM':P('<I',5)}),
 'REPU':(('EDID','FULL','ICON','MICO','DATA'),{'FULL':b'\0','ICON':b'\0','MICO':b'\0'}),
 'NOTE':(('EDID','OBND','FULL','MODL','MODB','MODT','MODS','MODD','ICON','MICO','YNAM','ZNAM','DATA','ONAM','XNAM','TNAM','SNAM'),{'ICON':b'\0','MICO':b'\0','YNAM':bytes(4),'ZNAM':bytes(4)}),
 'ACTI':(('EDID','OBND','FULL','MODL','MODB','MODT','MODS','MODD','SCRI','SNAM','VNAM','INAM','RNAM','WNAM','XATO'),{'SCRI':bytes(4),'SNAM':bytes(4),'VNAM':bytes(4),'XATO':b'\0'}),
 'TERM':(('EDID','OBND','FULL','MODL','MODB','MODT','MODS','MODD','SCRI','DESC','SNAM','PNAM','DNAM'),{'SCRI':bytes(4),'SNAM':bytes(4),'PNAM':bytes(4)}),
 'LVLI':(('EDID','OBND','LVLD','LVLF','LVLG','LVLO','COED','MODL','MODB','MODT','MODS','MODD'),{'LVLG':bytes(4)}),
}

def optional_fields(typ,parts):
    if typ not in OPTIONAL:return {}
    if typ=='MESG' and any(k=='ITXT' or k=='CTDA' for k,b in parts):return {}
    order,defaults=OPTIONAL[typ];tags=[k for k,b in parts]
    if any(k not in order for k in tags) or any(tags.count(k)>1 for k in ('EDID','FULL','DATA','OBND','LVLD','LVLF','LVLG')):return {}
    if tags.count('EDID')!=1 or any(tags.count(k)>1 for k in defaults):return {}
    if typ in ('NOTE','ACTI','TERM') and (tags.count('OBND')!=1 or len(dict(parts)['OBND'])!=12):return {}
    if typ=='NOTE' and (tags.count('DATA')!=1 or len(dict(parts)['DATA'])!=1):return {}
    if typ=='TERM' and (tags.count('DNAM')!=1 or len(dict(parts)['DNAM'])!=4):return {}
    ranks=[order.index(k) for k in tags if k not in ('LVLO','COED')]
    if ranks!=sorted(ranks):return {}
    if typ=='LVLI' and not all(tags.count(k)==1 for k in ('OBND','LVLD','LVLF')):return {}
    return {k:b for k,b in defaults.items() if k not in tags}

def with_optional(typ,parts,requested=None):
    available=optional_fields(typ,parts)
    if not available:return parts
    order=OPTIONAL[typ][0];out=list(parts)
    for k,b in available.items():
        if requested is not None and k not in requested:continue
        at=next((i for i,(tag,_) in enumerate(out) if order.index(tag)>order.index(k)),len(out))
        out.insert(at,(k,b))
    return out
