"""Preview-only hair opacity policy. Never rewrites game texture or mesh bytes."""
from collections import OrderedDict
import io, struct

_profiles=OrderedDict()

def alpha_capable(raw):
    if not raw or len(raw)<128 or raw[:4]!=b'DDS ':return False
    fourcc=raw[84:88];mask=struct.unpack_from('<I',raw,104)[0]
    return fourcc in (b'DXT1',b'DXT3',b'DXT5',b'DX10') or (not any(fourcc) and bool(mask))


def alpha_range(raw,key):
    if not raw or len(raw)<128 or raw[:4]!=b'DDS ':return None
    if key in _profiles:
        _profiles.move_to_end(key);return _profiles[key]
    h,w=struct.unpack_from('<II',raw,12)
    possible=alpha_capable(raw)
    result=(255,255) if not possible else None
    if possible and 0<w<=8192 and 0<h<=8192 and w*h<=16777216:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(raw)) as im:
                result=im.convert('RGBA').getchannel('A').getextrema()
        except (ImportError,OSError,ValueError,MemoryError,NotImplementedError, SyntaxError):pass
    _profiles[key]=result
    if len(_profiles)>128:_profiles.popitem(last=False)
    return result


def policy(mesh,start,raw,key):
    """Respect meaningful authored alpha tests; fallback to texture coverage on hair only."""
    mode=mesh.alpha_modes.get(start);blend=mesh.blend_ranges.get(start)
    profile=alpha_range(raw,key) if raw else None
    flag=mesh.shader_flags.get(start,0)
    vertex=bool(flag&8 and mesh.vertex_alpha and min(mesh.vertex_alpha)<.999)
    coverage=(profile[0]<255 if profile is not None else alpha_capable(raw)) or vertex
    inferred=False
    if coverage and blend is None and (mode is None or mode[0]==0x0207):
        mode=(0x0204,1/255);blend=True;inferred=True
    return mode,blend,profile,vertex,inferred


def mask_texture(raw):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        im.thumbnail((2048,2048))
        alpha=im.convert('RGBA').getchannel('A').convert('RGB')
        out=io.BytesIO();alpha.save(out,format='DDS');return out.getvalue()
