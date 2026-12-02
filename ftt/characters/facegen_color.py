"""Experimental FaceGen texture statistics preview (FREGT003).

Reference: https://facegen.com/dl/sdk/doc/manual/fileformats.html
The game's mean/detail modulation and race/gender pipeline are not known here.
Apply the decoded NPC-only color delta to the resolved head diffuse as an
explicit approximation. Never write this preview into project assets.
"""
import io, math, struct
from PIL import Image, ImageMath
from dds_preview import thumbnail_source

SIGNED=bytes((x+128)%256 for x in range(256))
CAP=2048

def decode_modes(raw,values):
    if len(raw)<64 or raw[:8]!=b'FREGT003':raise ValueError('Unsupported EGT header')
    h,w,s,a,basis=struct.unpack_from('<5I',raw,8)
    if not 0<w<=1024 or not 0<h<=1024 or (s,a)!=(50,0) or len(values)!=s:raise ValueError('Unsupported EGT dimensions or mode counts')
    pixels=w*h;stride=4+3*pixels
    if len(raw)!=64+s*stride:raise ValueError('Invalid EGT size')
    channels=[Image.new('F',(w,h)) for _ in range(3)]
    for i,coef in enumerate(values):
        off=64+i*stride;scale=struct.unpack_from('<f',raw,off)[0]
        if not math.isfinite(scale) or abs(scale)>256 or not math.isfinite(coef) or abs(coef)>100:raise ValueError('Invalid EGT scale or coefficient')
        if not coef or not scale:continue
        k=coef*scale
        for j in range(3):
            start=off+4+j*pixels
            plane=Image.frombytes('L',(w,h),raw[start:start+pixels].translate(SIGNED)).convert('F')
            channels[j]=ImageMath.lambda_eval(lambda d:d['acc']+(d['plane']-128)*k,acc=channels[j],plane=plane)
    return tuple(channels),basis

def apply_delta(raw,delta):
    with Image.open(io.BytesIO(thumbnail_source(raw,CAP))) as im:
        im.thumbnail((CAP,CAP),Image.Resampling.LANCZOS)
        rgba=im.convert('RGBA')
    channels=[]
    for base,mode in zip(rgba.split()[:3],delta):
        shift=mode.resize(rgba.size,Image.Resampling.BILINEAR)
        channel=ImageMath.lambda_eval(lambda d:d['base']+d['shift'],base=base.convert('F'),shift=shift).convert('L')
        channels.append(channel)
    channels.append(rgba.getchannel('A'))
    out=io.BytesIO();Image.merge('RGBA',channels).save(out,format='DDS')
    return out.getvalue()


def neutral_egt(raw):
    """Preserve the original basis header; zero the statistical color modes only."""
    if len(raw)<64 or raw[:8]!=b'FREGT003':raise ValueError('Unsupported EGT header; cannot safely neutralize head tint')
    h,w,s,a,basis=struct.unpack_from('<5I',raw,8)
    if not 0<w<=1024 or not 0<h<=1024 or (s,a)!=(50,0) or len(raw)!=64+s*(4+3*w*h):raise ValueError('Unsupported EGT layout; cannot safely neutralize head tint')
    return raw[:64]+bytes(len(raw)-64)
