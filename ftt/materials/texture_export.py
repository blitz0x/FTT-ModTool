"""Export source or working textures at full resolution for external editing."""
import io
import os
import tempfile
from pathlib import Path
from ftt.materials.texture_import import MAX_DIM,MAX_TEXTURE_BYTES


def export_resource(raw,destination,game_root,fmt):
    """Atomic extraction outside game Data. PNG decodes only the top mip."""
    dest=Path(destination).resolve()
    if dest.is_relative_to(Path(game_root).resolve()):
        raise ValueError('Export to a folder outside the original game Data folder.')
    fmt=fmt.lower()
    if fmt not in ('png','dds','nif') or dest.suffix.lower()!= '.'+fmt:
        raise ValueError('Choose a filename ending in .'+fmt)
    if not raw:raise ValueError('No resource data available')
    if fmt in ('dds','png') and (not raw.startswith(b'DDS ') or len(raw)>MAX_TEXTURE_BYTES):
        raise ValueError('Expected a supported DDS texture')
    if fmt=='png':
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            if not 0<im.width<=MAX_DIM or not 0<im.height<=MAX_DIM:raise ValueError('Texture exceeds export dimensions')
            buf=io.BytesIO();im.convert('RGBA').save(buf,format='PNG');raw=buf.getvalue()
    fd,tmp=tempfile.mkstemp(prefix='.nvfmt-',suffix='.tmp',dir=dest.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw)
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return dest
