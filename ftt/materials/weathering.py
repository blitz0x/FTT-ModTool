"""Deterministic UV-space weathering coverage. No model curvature claims."""
import math
import numpy as np
from PIL import Image, ImageChops
from ftt.characters.face_paint import TILE

PRESETS=('Patchy rust','Grime','Chipped paint','Fine speckles')

def weather_mask(size,kind,coverage=35,scale=8,seed=1):
    w,h=size
    if not (1<=w<=8192 and 1<=h<=8192 and kind in PRESETS and math.isfinite(coverage) and 0<=coverage<=100 and math.isfinite(scale) and 1<=scale<=64 and type(seed)==int and 0<=seed<=2**32-1):raise ValueError('Coverage 0–100, scale 1–64, seed 0–4294967295 required.')
    if coverage in (0,100):return Image.new('L',size,round(coverage*2.55))
    # Work at a bounded proxy, then resize. Periodic noise at each octave.
    factor=min(1,1024/max(w,h));pw,ph=max(1,round(w*factor)),max(1,round(h*factor));rng=np.random.default_rng(seed)
    def noise(freq):
        nx=max(2,round(freq*w/max(w,h)));ny=max(2,round(freq*h/max(w,h)))
        grid=rng.integers(0,256,(ny,nx),dtype=np.uint8)
        # Wrap padding gives smooth continuity at the texture boundary.
        pad=np.pad(grid,1,mode='wrap');im=Image.fromarray(pad).resize((round(pw*(nx+2)/nx),round(ph*(ny+2)/ny)),Image.Resampling.BILINEAR)
        x=(im.width-pw)//2;y=(im.height-ph)//2
        return np.asarray(im.crop((x,y,x+pw,y+ph)),dtype=np.float32)/255
    a,b,c=noise(scale),noise(scale*3),noise(scale*9)
    if kind=='Patchy rust':field=.65*a+.25*b+.1*c;soft=.08
    elif kind=='Grime':field=.75*a+.2*b+.05*c;soft=.20
    elif kind=='Chipped paint':field=.45*a+.35*b+.20*c;soft=.025
    else:field=.12*a+.23*b+.65*c;soft=.045
    threshold=float(np.quantile(field,1-coverage/100));out=np.clip((field-threshold)/soft+.5,0,1)
    return Image.fromarray(np.rint(out*255).astype(np.uint8)).resize(size,Image.Resampling.BILINEAR)

def paint_mask(doc,mask,selection=None,opacity=1):
    """Add generated coverage to the active mask as one undoable stroke."""
    if mask.size!=doc.image.size:raise ValueError('Weather mask size mismatch.')
    if selection is not None:mask=ImageChops.multiply(mask,selection.mask(mask.size))
    box=mask.getbbox()
    if not box:return False
    doc.begin();changed=False
    try:
        for y in range(box[1]//TILE,(box[3]-1)//TILE+1):
            for x in range(box[0]//TILE,(box[2]-1)//TILE+1):
                key=(x,y);a=np.asarray(mask.crop(doc.box(key)),dtype=np.float32)/255
                if a.any():changed=doc.dab({key:a},(255,255,255),opacity) or changed
        doc.finish();return changed
    except Exception:doc.abort();raise
