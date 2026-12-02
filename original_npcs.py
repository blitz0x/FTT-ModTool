"""Conservative original FalloutNV NPC base-record overrides.
Only base-game independent NPCs with no later loaded winner are writable.
Placed ACHR references are deliberately not touched.
"""
from core import fields, string, U
from records import textbytes


def override(d):
    return d.get('origin') == 'override'


def editable(d):
    return bool(d.get('clone') or override(d))


def source_key(d):
    return f"falloutnv.esm:{d['base']:06X}"


def guard(m, base):
    from ftt.actors.npc_design import independent
    from location_sources import check_sources
    check_sources(m)
    r = m.npc_records.get(base)
    if not r or not independent(r) or r.flags & 0x20 or base == 7 or string(r.fields().get('EDID', b'')).casefold() == 'player':
        raise ValueError('Original NPC override requires an independent, named, non-player FalloutNV.esm actor.')
    if base in getattr(m, 'npc_override_sources', {}):
        raise ValueError('Original NPC has a later loaded override in '+m.npc_override_sources[base]+'. Editing this winner is not supported yet.')
    return r


def warnings(r):
    tags=r.fields(); flags=U('<I',tags['ACBS'])[0] if len(tags.get('ACBS',b''))>=4 else 0
    out=['Base actor edit: affects all existing references to this NPC. No new actor is spawned.']
    if flags & 2:out.append('Essential actor.')
    if tags.get('SCRI'):out.append('Scripted actor; changes can affect quests.')
    if tags.get('PKID'):out.append('Existing AI packages are retained.')
    return ' '.join(out)


def parts(r,d,m):
    from ftt.actors.npc_design import apply_design
    guard(m,d['base'])
    if string(r.fields()['EDID']) != d['edid']:
        raise ValueError('Original actor Editor ID cannot be changed.')
    # No clone sanitation: preserve scripts, death items, flags, all opaque fields.
    result=[(k,textbytes(d['name']) if k=='FULL' else b) for k,b in fields(r.data())]
    return apply_design(result,d,m)


def overridden_ids(path,ctx):
    """Scan NPC top-level group headers only; no decompression or other groups."""
    import mmap
    from core import HEADER
    with path.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as buf:
        def scan(start,end,inside=False):
            i=start
            while i<end:
                if i+24>end:raise ValueError('Truncated NPC source')
                tag,n=U('<4sI',buf,i)
                if tag==b'GRUP':
                    if n<24 or i+n>end:raise ValueError('Invalid NPC source group')
                    label,kind=U('<4si',buf,i+8)
                    if inside or (kind==0 and label==b'NPC_'):yield from scan(i+24,i+n,True)
                    i+=n
                else:
                    if i+24+n>end:raise ValueError('Invalid NPC source record')
                    if inside and tag==b'NPC_':
                        form=U('<I',buf,i+12)[0];slot=form>>24
                        if slot<len(ctx) and ctx[slot]=='falloutnv.esm':yield form&0xffffff
                    i+=24+n
        yield from scan(0,len(buf))
