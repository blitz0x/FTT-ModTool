"""NPC-only hair selection and color. FormIDs are always resolved via source contexts."""
import struct
from ftt.characters.character_workshop import resolve,path_for


def current(c):
    return resolve(c.index,c.row,dict(c.parts).get('HNAM',b''),'HAIR')


def flags(c,row):
    b=c.index.read(row).fields().get('DATA',b'')
    return b[0] if len(b)==1 else None


def choices(c):
    result={}
    if c.race:
        for tag,b in c.index.read(c.race).fields().items():
            if tag!='HNAM' or len(b)%4:continue
            for i in range(0,len(b),4):
                r=resolve(c.index,c.race,b[i:i+4],'HAIR')
                if r is None:continue
                f=flags(c,r)
                if f is not None and not f&(4 if c.female else 2):result[r.identity]=r
    original=current(c)
    if original:result[original.identity]=original
    return sorted(result.values(),key=lambda r:((r.name or r.edid).casefold(),r.identity))


def selected(c):return c.hair_choice or current(c)


def assign(c,row):
    if c.templated:raise ValueError('Inherited NPC appearance is not editable')
    original=current(c)
    if row is not None and row not in choices(c):raise ValueError('Hair is not in the resolved race/sex list')
    new=None if row is None or row==original else row
    if new==c.hair_choice:return
    # Resource-specific edits belong to the previous style, never silently transfer.
    if any(r.row.typ=='HAIR' for r in c.replacements):raise ValueError('Reset the current hair texture edit before switching hairstyles')
    c.hair_choice=new
    c.resources=[r for r in c.original_resources if r.row.typ!='HAIR']
    r=selected(c)
    if r:c.component(r,'Hair',True)
    if r and (flags(c,r) is None or flags(c,r)&8):c.hair_color=None


def color(c,working=True):
    b=dict(c.parts).get('HCLR',b'')
    return c.hair_color if working and c.hair_color is not None else tuple(b[:3]) if len(b)==4 else None


def set_color(c,rgb):
    if rgb is None:c.hair_color=None;return
    r=selected(c)
    if c.templated or not r or flags(c,r) is None or flags(c,r)&8:raise ValueError('Hair color is unavailable or fixed for this style')
    if not isinstance(rgb,(tuple,list)) or len(rgb)!=3 or any(type(v)!=int or not 0<=v<=255 for v in rgb):raise ValueError('Invalid RGB color')
    c.hair_color=None if tuple(rgb)==color(c,False) else tuple(rgb)


def changed(c):return c.hair_choice is not None or c.hair_color is not None


def saved(c):
    return {'style':list(c.hair_choice.identity) if c.hair_choice else None,'color':list(c.hair_color) if c.hair_color is not None else None} if changed(c) else None


def restore(c,d):
    if not d:return
    if d.get('style') is not None:
        r=c.index.winners.get(tuple(d['style']))
        if r is None:raise ValueError('Saved hairstyle is no longer available')
        assign(c,r)
    set_color(c,d.get('color'))


def apply_fields(c,npc,refs,context):
    if c.hair_choice is not None:
        r=c.hair_choice
        if r not in choices(c):raise ValueError('Hair source changed or is incompatible')
        refs.setdefault('HNAM',(context.index(r.owner)<<24)|r.object_id)
    if 'HNAM' in refs and not any(k=='HNAM' for k,b in npc):
        pos=next((i for i,(k,b) in enumerate(npc) if k in ('LNAM','ENAM','HCLR','ZNAM','NAM4','FGGS')),len(npc))
        npc.insert(pos,('HNAM',bytes(4)))
    if c.hair_color is not None:
        old=[b for k,b in npc if k=='HCLR']
        if len(old)>1 or old and len(old[0])!=4:raise ValueError('Unsupported NPC hair color layout')
        raw=bytes(c.hair_color)+(old[0][3:] if old else b'\0')
        if old:npc[:]=[(k,raw if k=='HCLR' else b) for k,b in npc]
        else:
            pos=next((i for i,(k,b) in enumerate(npc) if k in ('ZNAM','NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7')),len(npc))
            npc.insert(pos,('HCLR',raw))
