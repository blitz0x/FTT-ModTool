"""Read authored legacy DDS mip levels without decoding the source image."""
import struct

def compressed_levels(raw):
    """Return complete authored BC mip levels as (w,h,offset,bytes)."""
    if len(raw)<128 or raw[:4]!=b'DDS ':return []
    h,w=struct.unpack_from('<II',raw,12);four=raw[84:88]
    if four not in (b'DXT1',b'DXT3',b'DXT5') or not 0<w<=8192 or not 0<h<=8192:return []
    block=8 if four==b'DXT1' else 16;count=min(max(w,h).bit_length(),struct.unpack_from('<I',raw,28)[0] or 1);out=[];offset=128
    for i in range(count):
        a,b=max(1,w>>i),max(1,h>>i);size=((a+3)//4)*((b+3)//4)*block
        if offset+size>len(raw):break
        out.append((a,b,offset,size));offset+=size
    return out


def thumbnail_source(raw, size):
    """Return one authored mip large enough for a thumbnail, or the original."""
    levels=compressed_levels(raw)
    if not levels or len(levels)==1:return raw
    eligible=[level for level in levels if max(level[:2])>=size]
    if not eligible:return raw
    w,h,offset,count=eligible[-1]
    if offset==128:return raw
    header=bytearray(raw[:128]);struct.pack_into('<II',header,12,h,w)
    struct.pack_into('<I',header,20,count)
    struct.pack_into('<I',header,8,struct.unpack_from('<I',header,8)[0]&~0x20000)
    struct.pack_into('<I',header,28,1)
    struct.pack_into('<I',header,108,struct.unpack_from('<I',header,108)[0]&~0x400008)
    return bytes(header)+raw[offset:offset+count]
