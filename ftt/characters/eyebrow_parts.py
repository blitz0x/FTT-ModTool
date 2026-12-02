"""NPC-local removal of explicitly identified eyebrow head add-ons (PNAM/HDPT)."""
from ftt.characters.character_workshop import resolve

def candidates(c):
    out={}
    for tag,raw in c.parts:
        if tag!='PNAM':continue
        r=resolve(c.index,c.row,raw,'HDPT')
        if r is None:continue
        d=c.index.read(r).fields()
        # Examine names and paths, not the contents of shared face textures.
        terms=' '.join([r.edid or '',r.name or '',d.get('MODL',b'').decode('latin1'),d.get('ICON',b'').decode('latin1')]).casefold()
        if 'brow' in terms:out[raw]=r
    return out

def enabled(c):return getattr(c,'remove_eyebrows',False)

def validate(c):
    if enabled(c) and (c.templated or not candidates(c)):
        raise ValueError('No resolved explicit eyebrow head add-on; cannot safely remove it from this NPC.')

def apply(c,npc):
    if not enabled(c):return
    validate(c);targets=candidates(c)
    npc[:]=[(k,b) for k,b in npc if k!='PNAM' or b not in targets]
