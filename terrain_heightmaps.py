"""Heightmap exchange and deterministic terrain generation for World Builder.
Heights are game units in the UI and signed eight-unit steps in LAND.
Images use north at the top; world rows use south at row zero.
"""
import math
from copy import copy

PRESETS = ('Rolling hills', 'Mountain ranges', 'Canyon', 'Plateaus', 'Flat')
MAX_IMAGE_PIXELS = 32_000_000


def _libraries():
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise ValueError('Heightmaps require Pillow and NumPy. Install the application image support dependencies.') from exc
    return np, Image


def _range(low, high):
    low, high = float(low), float(high)
    if not math.isfinite(low) or not math.isfinite(high) or not -800000 <= low <= high <= 800000:
        raise ValueError('Height range must be ordered and between -800,000 and 800,000 game units.')
    return low, high


def _quantize(values):
    np, _ = _libraries()
    if not np.isfinite(values).all():
        raise ValueError('Terrain contains non-finite heights.')
    steps = np.rint(values / 8).astype(np.int32)
    if steps.min() < -100000 or steps.max() > 100000:
        raise ValueError('Terrain exceeds the supported height range.')
    for axis in (0, 1):
        d = np.diff(steps, axis=axis)
        if d.size and (d.min() < -128 or d.max() > 127):
            raise ValueError('Terrain is too steep for New Vegas LAND encoding (adjacent vertices may differ by at most about 1,016 units). Reduce the elevation range or use smoother source terrain.')
    return steps.tolist()


def image_info(path):
    _, Image = _libraries()
    with Image.open(path) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError('Heightmap is too large (maximum 32 million pixels).')
        metadata = image.info
        bounds = None
        if 'FTT_MinHeight' in metadata and 'FTT_MaxHeight' in metadata:
            try: bounds = _range(metadata['FTT_MinHeight'], metadata['FTT_MaxHeight'])
            except (ValueError, TypeError): pass
        return image.size, bounds


def import_heightmap(path, width, height, low, high, *, flip_y=False):
    np, Image = _libraries()
    low, high = _range(low, high)
    image_info(path)
    with Image.open(path) as image:
        if image.mode in ('I;16', 'I;16B', 'I;16L', 'I;16N') or (image.mode == 'I' and image.format in ('PNG','TIFF')):
            a = np.asarray(image, dtype=np.float32)
            if a.min() < 0 or a.max() > 65535: raise ValueError('Unsupported integer heightmap range.')
            a /= 65535
        else:
            a = np.asarray(image.convert('L'), dtype=np.float32) / 255
    if a.shape != (height, width):
        a = np.asarray(Image.fromarray(a).resize((width, height), Image.Resampling.BILINEAR))
    a = np.clip(a, 0, 1)
    if not flip_y: a = a[::-1]
    return _quantize(low + a * (high - low))


def export_heightmap(world, path):
    np, Image = _libraries()
    from PIL.PngImagePlugin import PngInfo
    a = np.asarray([list(row) for row in world.heights], dtype=np.float64) * 8
    low, high = int(a.min()), int(a.max())
    if high == low: scaled = np.zeros(a.shape, dtype=np.uint16)
    else: scaled = np.rint((a - low) * 65535 / (high - low)).astype(np.uint16)
    metadata = PngInfo(); metadata.add_text('FTT_MinHeight', str(low)); metadata.add_text('FTT_MaxHeight', str(high)); metadata.add_text('FTT_Orientation', 'north-up')
    Image.fromarray(np.ascontiguousarray(scaled[::-1])).save(path, format='PNG', pnginfo=metadata)
    return low, high


def generate(width, height, preset, seed, low, high, frequency=4, octaves=4, roughness=.5, *, arrival_pad=True):
    np, Image = _libraries()
    low, high = _range(low, high)
    if preset not in PRESETS: raise ValueError('Choose a terrain preset.')
    if not 1 <= frequency <= 24 or not 1 <= octaves <= 6 or not 0 <= roughness <= 1:
        raise ValueError('Frequency 1–24, detail 1–6, roughness 0–1.')
    if not 0 <= seed < 2**32: raise ValueError('Seed must be between 0 and 4,294,967,295.')
    rng = np.random.default_rng(seed)
    if preset == 'Flat' or low == high:
        return _quantize(np.full((height, width), low))
    a = np.zeros((height, width), dtype=np.float32); weight = 0.
    for octave in range(octaves):
        scale = frequency * 2**octave
        nx = min(width, max(2, round(scale * width / max(width, height)) + 1))
        ny = min(height, max(2, round(scale * height / max(width, height)) + 1))
        lattice = rng.random((ny, nx), dtype=np.float32)
        noise = np.asarray(Image.fromarray(lattice).resize((width, height), Image.Resampling.BICUBIC))
        amp = roughness**octave; a += noise * amp; weight += amp
    a /= weight
    span = float(a.max() - a.min())
    if span > 1e-8: a = (a - a.min()) / span
    if preset == 'Mountain ranges': a = np.power(np.clip(1 - np.abs(2*a-1), 0, 1), 2.2)
    elif preset == 'Canyon':
        x = np.linspace(0, 1, width, dtype=np.float32)[None, :]
        y = np.linspace(0, 1, height, dtype=np.float32)[:, None]
        center = .5 + .15*np.sin(2*np.pi*y + rng.uniform(0, 2*np.pi))
        a = np.clip((np.abs(x-center)-.12)*3.6,0,1)*(.65+.35*a)
    elif preset == 'Plateaus': a = np.clip(np.floor(a*4)/3 + (a*4 % 1)*.12, 0, 1)
    values = low + a*(high-low)
    if arrival_pad:
        yy, xx = np.ogrid[:height, :width]
        t = np.clip((np.hypot(xx-16, yy-16)-5)/15,0,1); t = t*t*(3-2*t)
        anchor = values[min(16,height-1),min(16,width-1)]
        values = anchor + (values-anchor)*t
    # Procedural presets may make a particularly steep ridge in a small world.
    # Smooth the surface only when necessary, never an imported image.
    for _ in range(16):
        steps = np.rint(values / 8)
        if all((d := np.diff(steps,axis=axis)).min() >= -128 and d.max() <= 127 for axis in (0,1)):
            return _quantize(values)
        padded = np.pad(values,1,mode='edge')
        values = (4*values + padded[:-2,1:-1] + padded[2:,1:-1] + padded[1:-1,:-2] + padded[1:-1,2:])/8
    return _quantize(values)


def replacement(world, rows):
    """Candidate with unchanged coordinates, IDs, paint, water and objects.
    Old road height patches and navigation drafts cannot safely survive a new surface.
    """
    if world.draft_anchor: raise ValueError('Create an outdoor area first.')
    candidate = copy(world); candidate.heights = rows; candidate.roads = []
    candidate.navigation = {k:v for k,v in world.navigation.items() if k not in ('cells','manual','sources')}
    candidate.validate()
    from paged_terrain import page_data
    page_data(vars(candidate))
    return candidate
