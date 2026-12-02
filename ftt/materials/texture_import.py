"""Legacy game DDS validation and resolution-preserving image import (no automatic resizing)."""
import io, struct
from pathlib import Path
MAX_TEXTURE_BYTES=128*1024*1024
MAX_DIM=8192

def dimensions(raw):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:return im.size

def validate_dds(raw):
    from PIL import Image
    if len(raw)>MAX_TEXTURE_BYTES:raise ValueError('Texture exceeds 128 MiB limit')
    if len(raw)<128 or raw[:4]!=b'DDS ' or struct.unpack_from('<I',raw,4)[0]!=124 or struct.unpack_from('<I',raw,76)[0]!=32:raise ValueError('Invalid DDS header')
    h,w=struct.unpack_from('<II',raw,12);flags=struct.unpack_from('<I',raw,80)[0];four=raw[84:88];bits=struct.unpack_from('<I',raw,88)[0]
    if not 0<w<=MAX_DIM or not 0<h<=MAX_DIM:raise ValueError('Texture must be at most 8192 × 8192')
    if struct.unpack_from('<I',raw,112)[0] & (0x200|0x200000):raise ValueError('Cubemaps and volume textures are unsupported')
    if flags&4:
        if four not in (b'DXT1',b'DXT3',b'DXT5'):raise ValueError('Use legacy DXT1/3/5, not DX10 or BC7')
        block=8 if four==b'DXT1' else 16
        n=struct.unpack_from('<I',raw,28)[0] or 1
        if n>max(w,h).bit_length():raise ValueError('Invalid mip count')
        expected=sum(((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*block for i in range(n))
        if len(raw)<128+expected:raise ValueError('Incomplete DDS mip chain')
    elif not flags&0x40 or bits not in (24,32) or w*h>4096**2:raise ValueError('Use legacy RGB(A) up to 4K or compressed DDS up to 8K')
    with Image.open(io.BytesIO(raw)) as im:
        if im.size!=(w,h):raise ValueError('Invalid DDS dimensions')
        im.load()
    return raw

def import_texture(path):
    """Preserve existing DDS bytes; convert PNG/JPEG to DXT5 with full mip chain."""
    from PIL import Image
    p=Path(path)
    if p.stat().st_size>MAX_TEXTURE_BYTES:raise ValueError('Texture file exceeds 128 MiB')
    raw=p.read_bytes()
    if raw.startswith(b'DDS '):return validate_dds(raw)
    with Image.open(io.BytesIO(raw)) as src:
        if src.format not in ('PNG','JPEG'):raise ValueError('Choose DDS, PNG or JPEG')
        w,h=src.size
        if not 0<w<=MAX_DIM or not 0<h<=MAX_DIM:raise ValueError('Texture must be at most 8192 × 8192')
        # Normal maps should be imported as authored DDS, not regenerated as color data.
        im=src.convert('RGBA')
    return encode_dds(im)

def encode_dds(im):
    """Encode RGBA pixels at their full size with legacy DXT5 mipmaps."""
    from PIL import Image
    if not 0<im.width<=MAX_DIM or not 0<im.height<=MAX_DIM:raise ValueError("Invalid texture dimensions")
    im=im.convert("RGBA") if im.mode!="RGBA" else im
    head=None;payload=[]
    while True:
        buf=io.BytesIO();im.save(buf,format='DDS',pixel_format='DXT5');b=buf.getvalue()
        if b[84:88]!=b'DXT5':raise ValueError('Update Pillow to a version with DXT5 encoding')
        if head is None:head=bytearray(b[:128])
        payload.append(b[128:])
        if im.size==(1,1):break
        im=im.resize((max(1,im.width//2),max(1,im.height//2)),Image.Resampling.LANCZOS)
    struct.pack_into('<I',head,8,struct.unpack_from('<I',head,8)[0]|0x20000)
    struct.pack_into('<I',head,28,len(payload));struct.pack_into('<I',head,108,struct.unpack_from('<I',head,108)[0]|0x400008)
    return validate_dds(bytes(head)+b''.join(payload))
