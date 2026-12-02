"""Image import, seamless edge conversion and portable embedded RGBA tiles.
Pillow is optional for importing; preview/export of saved tiles uses the stdlib.
"""
import base64, zlib, math, struct, binascii
from pathlib import Path
from functools import lru_cache

SIZES={'Cloud':((256,256),(512,512),(1024,1024),(2048,2048)), 'Stars':((512,256),(1024,512),(2048,1024))}
WRAPS=('Both axes','Horizontal only','Already seamless')
ALPHAS=('Automatic','Source alpha','Luminance','Opaque')
MAX_PIXELS=2048*2048

def pillow():
    try:
        from PIL import Image, ImageOps, ImageChops
        return Image,ImageOps,ImageChops
    except ImportError as e:
        raise ValueError('Image import requires Pillow. Close ModTool and run Setup_Linux.sh on Linux or Install_Image_Support.bat on Windows, then reopen it.') from e

def open_source(path):
    Image,ImageOps,_=pillow()
    with Image.open(path) as im:
        if im.width*im.height>40_000_000:raise ValueError('Source exceeds 40 megapixels; resize it first.')
        alpha='A' in im.getbands() or 'transparency' in im.info
        im=ImageOps.exif_transpose(im).convert('RGBA')
        return im,alpha

def seamless(im,wrap='Both axes',percent=15):
    """Crossfade opposing border strips; center pixels remain intact.
    Blend in mirrored pairs so opposing boundary pixels are exactly equal.
    """
    Image,_,_=pillow(); im=im.convert('RGBA').copy()
    if wrap not in WRAPS or not 1<=percent<=40:raise ValueError('Invalid seam settings')
    def horizontal(a):
        w,h=a.size;n=max(1,min(w//2,round(w*percent/100)))
        left=a.crop((0,0,n,h));right=a.crop((w-n,0,w,h)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        ramp=bytes(round(127.5*(1+math.cos(math.pi*i/max(1,n-1)))/2) for i in range(n))
        # First pixel gets equal weights (128 vs 127); use one shared edge to avoid 1-LSB differences.
        mask=Image.frombytes('L',(n,1),ramp).resize((n,h),Image.Resampling.NEAREST)
        l=Image.composite(right,left,mask);r=Image.composite(left,right,mask)
        r.paste(l.crop((0,0,1,h)),(0,0))
        a.paste(l,(0,0));a.paste(r.transpose(Image.Transpose.FLIP_LEFT_RIGHT),(w-n,0));return a
    if wrap!='Already seamless':im=horizontal(im)
    if wrap=='Both axes':im=horizontal(im.transpose(Image.Transpose.TRANSPOSE)).transpose(Image.Transpose.TRANSPOSE)
    return im

def process(source,source_alpha,target,size,wrap,percent,alpha):
    Image,ImageOps,ImageChops=pillow()
    if target not in SIZES or tuple(size) not in SIZES[target] or alpha not in ALPHAS:raise ValueError('Invalid image settings')
    # Fit without stretching: preserve aspect ratio, crop excess from the center.
    im=ImageOps.fit(source,tuple(size),method=Image.Resampling.LANCZOS)
    if alpha=='Luminance' or (alpha=='Automatic' and not source_alpha):
        if target=='Cloud':a=im.convert('RGB').convert('L')
        else:
            r,g,b=im.convert('RGB').split();a=ImageChops.lighter(ImageChops.lighter(r,g),b)
        im.putalpha(a)
    elif alpha=='Opaque':im.putalpha(255)
    elif alpha=='Source alpha' and not source_alpha:raise ValueError('Source image has no alpha channel. Choose Automatic, Luminance or Opaque.')
    return seamless(im,wrap,percent)

def pack_tile(im,name,wrap,percent,alpha):
    w,h=im.size
    return {'name':str(name)[:200],'width':w,'height':h,'wrap':wrap,'blend':percent,'alpha':alpha,'data':base64.b64encode(zlib.compress(im.convert('RGBA').tobytes(),6)).decode('ascii')}

def validate_tile(tile,target):
    if tile is None:return
    if not isinstance(tile,dict) or (tile.get('width'),tile.get('height')) not in SIZES[target] or tile.get('wrap') not in WRAPS or tile.get('alpha') not in ALPHAS or type(tile.get('blend')) is not int or not 1<=tile['blend']<=40:raise ValueError('Invalid imported '+target.lower()+' texture')
    if not isinstance(tile.get('name'),str) or len(tile['name'])>200 or not isinstance(tile.get('data'),str) or len(tile['data'])>24_000_000:raise ValueError('Invalid embedded texture data')

def decode_tile(tile):
    w,h=tile['width'],tile['height'];expected=w*h*4
    if expected<=0 or expected>MAX_PIXELS*4:raise ValueError('Invalid texture size')
    try:
        d=zlib.decompressobj();raw=d.decompress(base64.b64decode(tile['data'],validate=True),expected+1)
    except (zlib.error,binascii.Error) as e:raise ValueError('Corrupt imported texture') from e
    if len(raw)!=expected or not d.eof or d.unused_data or d.unconsumed_tail:raise ValueError('Corrupt imported texture length')
    return raw,w,h

def preview_tile(tile,w,h):
    raw,sw,sh=decode_tile(tile)
    # Fast optional high-quality reduction; stdlib fallback permits saved imports without Pillow.
    try:
        Image,_,_=pillow();return Image.frombytes('RGBA',(sw,sh),raw).resize((w,h),Image.Resampling.LANCZOS).tobytes()
    except ValueError:
        return b''.join(raw[(int(y*sh/h)*sw+int(x*sw/w))*4: (int(y*sh/h)*sw+int(x*sw/w))*4+4] for y in range(h) for x in range(w))

def dds_rgba(tile):
    """Uncompressed BGRA DDS, preserving RGB and alpha, full mip chain."""
    raw,w,h=decode_tile(tile);ww,hh=w,h;levels=[]
    try:
        Image,_,_=pillow();im=Image.frombytes('RGBA',(w,h),raw)
        while True:
            levels.append(im.tobytes('raw','BGRA'))
            if im.size==(1,1):break
            im=im.resize((max(1,im.width//2),max(1,im.height//2)),Image.Resampling.BOX)
    except ValueError:
        while True:
            pix=bytearray(raw);pix[0::4],pix[2::4]=raw[2::4],raw[0::4];levels.append(bytes(pix))
            if ww==hh==1:break
            nw,nh=max(1,ww//2),max(1,hh//2)
            raw=bytes(round(sum(raw[(min(hh-1,y*2+dy)*ww+min(ww-1,x*2+dx))*4+c] for dy in (0,1) for dx in (0,1))/4) for y in range(nh) for x in range(nw) for c in range(4));ww,hh=nw,nh
    P=struct.pack
    header=P('<7I',124,0x2100f,h,w,w*4,0,len(levels))+b'\0'*44+P('<8I',32,0x41,0,32,0xff0000,0xff00,0xff,0xff000000)+P('<5I',0x401008,0,0,0,0)
    return b'DDS '+header+b''.join(levels)
