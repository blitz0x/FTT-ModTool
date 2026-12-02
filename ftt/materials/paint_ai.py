"""Local AI texture editing. Selection coverage is authoritative at full resolution."""
from dataclasses import dataclass
from PIL import Image, ImageChops
from ftt.characters.face_paint import TILE
from ai_upscale import check_cancel
from creative_ai import generate, composite

@dataclass(frozen=True)
class Result:
    uid:int
    revision:int
    paint:dict
    name:str


def selection_tiles(doc):
    layer=doc.selection_layer()
    if layer is None:raise ValueError('Paint an AI selection first.')
    masks={}
    for key,p in layer.paint.items():
        m=p.getchannel('A')
        if key in layer.mask:m=ImageChops.multiply(m,layer.mask[key])
        if layer.opacity!=100:m=m.point(lambda x:round(x*layer.opacity/100))
        if m.getbbox():masks[key]=m
    if not masks:raise ValueError('The AI selection is empty. Paint the area you want to regenerate.')
    return layer,masks


def prepare(doc,cancel=None):
    layer,masks=selection_tiles(doc);w,h=doc.image.size
    boxes=[]
    for (tx,ty),m in masks.items():
        x,y,r,b=m.getbbox();boxes.append((tx*TILE+x,ty*TILE+y,tx*TILE+r,ty*TILE+b))
    x=min(b[0] for b in boxes);y=min(b[1] for b in boxes);r=max(b[2] for b in boxes);b=max(b[3] for b in boxes)
    # Keep surrounding texture context and avoid tiny model inputs. Do not distort UV aspect ratio.
    pad=max(16,round(max(r-x,b-y)*.35),round(max(w,h)*.035));box=(max(0,x-pad),max(0,y-pad),min(w,r+pad),min(h,b+pad));x,y,r,b=box
    source=Image.new('RGB',(r-x,b-y));mask=Image.new('L',source.size)
    for ty in range(y//TILE,(b-1)//TILE+1):
        for tx in range(x//TILE,(r-1)//TILE+1):
            check_cancel(cancel);key=(tx,ty);pos=(tx*TILE-x,ty*TILE-y)
            source.paste(doc.render_tile(key,exclude_selection=True).convert('RGB'),pos)
            if key in masks:mask.paste(masks[key],pos)
    return layer.uid,doc.revision,box,source,mask,masks


def generate_layer(doc,settings,cancel=None,progress=None):
    if not settings.prompt.strip():raise ValueError('Enter a description of the desired change.')
    if not 0<=settings.creativity<=100 or not 0<=settings.preserve<=100 or not 0<=settings.seed<2147483647:raise ValueError('Invalid generation settings.')
    uid,rev,box,source,mask,masks=prepare(doc,cancel)
    generated=generate(source,settings,cancel,progress,mask_image=mask)
    check_cancel(cancel)
    if settings.preserve:
        changed=composite(source,generated,settings.preserve,cancel)
    else:changed=generated.resize(source.size,Image.Resampling.LANCZOS)
    # Full resolution alpha comes exclusively from original selection, never the model.
    x,y,_,_=box;paint={}
    for key,m in masks.items():
        check_cancel(cancel);a,c,r,b=doc.box(key);tile=changed.crop((a-x,c-y,r-x,b-y)).convert('RGBA');tile.putalpha(m);paint[key]=tile
    check_cancel(cancel)
    return Result(uid,rev,paint,'AI: '+settings.prompt.strip()[:76])
