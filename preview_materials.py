"""Bounded, preview-only material calibration. Percent units, no asset writes."""
from dataclasses import dataclass, asdict
import math

@dataclass(frozen=True)
class MaterialSettings:
    saturation:int=85
    normal:int=100
    specular:int=100
    fill:int=0
    skin_tone:int=100
    warmth:int=0
    skin_saturation:int=100

FIELDS=(('saturation','Overall saturation',0,150),('normal','Normal detail',0,200),
        ('specular','Specular highlights',0,200),('fill','Additional ambient fill',0,100),
        ('skin_tone','Skin brightness',50,150),('warmth','Skin warmth',-50,50),
        ('skin_saturation','Skin saturation',0,150))
DEFAULT=MaterialSettings()

def validated(value):
    if isinstance(value,MaterialSettings):value=asdict(value)
    if not isinstance(value,dict):return DEFAULT
    settings={}
    for key,_,lo,hi in FIELDS:
        v=value.get(key,getattr(DEFAULT,key))
        settings[key]=max(lo,min(hi,round(v))) if type(v) in (int,float) and math.isfinite(v) else getattr(DEFAULT,key)
    return MaterialSettings(**settings)
