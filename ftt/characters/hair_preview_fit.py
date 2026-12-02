"""Per-NPC, per-hairstyle display calibration. Never used by NIF exporters."""
import math

DEFAULT=('Auto',100,100,100,0,0,0)
FIELDS=('Base','Width','Depth','Height','Left / right','Front / back','Up / down')

def validated(value):
    if not isinstance(value,(tuple,list)) or len(value)!=7 or value[0] not in ('Auto','Raw'):return DEFAULT
    try:
        nums=tuple(float(x) for x in value[1:])
        if not all(math.isfinite(x) for x in nums):return DEFAULT
        return (value[0],*(max(50,min(150,x)) for x in nums[:3]),*(max(-30,min(30,x)) for x in nums[3:]))
    except (ValueError,TypeError,OverflowError):return DEFAULT

def default_for(piece=None):
    return validated(("Raw",100,100,100,*getattr(piece,"auto_hair_offset",(0,0,0)))) if getattr(piece,"head_local_fallback",False) else DEFAULT

def settings_for(character,path,piece=None):
    fits=getattr(character,'hair_preview_fits',{})
    return validated(fits[path]) if path in fits else default_for(piece)

def transform(vertices,head,settings):
    settings=validated(settings)
    if settings[1:]==DEFAULT[1:] or head is None or not head.vertices:return vertices
    b=head.bounds;h=b[2][1]-b[2][0]
    if h<=1e-6:return vertices
    # Scale about the skull, not the hair bounds or the world origin. Positive Y faces forward.
    ring=[v for v in head.vertices if .65<=(v[2]-b[2][0])/h<=.83]
    cy=(min(v[1] for v in ring)+max(v[1] for v in ring))/2 if ring else sum(b[1])/2
    pivot=(sum(b[0])/2,cy,b[2][0]+.70*h)
    scale=[x/100 for x in settings[1:4]];offset=[x*h/100 for x in settings[4:]]
    return [tuple(pivot[i]+(v[i]-pivot[i])*scale[i]+offset[i] for i in range(3)) for v in vertices]
