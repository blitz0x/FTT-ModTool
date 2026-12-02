"""Read-only storage accounting for Home. Never serialize the live project.

Measure the last committed container, not unsaved edits. Categories partition
physical payload bytes; blobs referenced by multiple categories are counted once.
"""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import json
import re
import sqlite3

from project_store import MARK, _check, binary_path, is_container
from session import stamp

COLORS = {
    'Asset variants': '#83b5a6',
    'PBR materials': '#d0b478',
    'Material paint layers': '#c797d8',
    'Character assets': '#69a5d0',
    'Texture editing': '#d6a16b',
    'Global bodies / outfits': '#76b99b',
    'Global textures': '#6fa6ad',
    'Shared assets': '#a898d8',
    'Data / database overhead': '#8191a5',
    'Reusable space': '#59616d',
    'Legacy project': '#8191a5',
}

@dataclass(frozen=True)
class Storage:
    disk: int
    categories: tuple
    deduplicated: int = 0  # avoided repeated *binary* payload bytes
    unique: int = 0
    legacy: bool = False


def category(path):
    if path[0].removeprefix('world:') == 'global_textures':return 'Global textures'
    if path[0].removeprefix('world:') == 'variant_assets':return 'Asset variants'
    if path[0].removeprefix('world:') == 'pbr_materials':return 'Material paint layers' if len(path)>2 and path[2]=='paint_layers' else 'PBR materials'
    if path[0].removeprefix('world:') == 'shared_bodies':
        return 'Global bodies / outfits'
    if path[0].removeprefix('world:') == 'project_characters':
        return 'Texture editing' if path[2] in ('rows', 'face_paint_layers') else 'Character assets'
    return 'Data / database overhead'


def blob_refs(value, path):
    if isinstance(value, dict):
        if set(value) == {MARK} and binary_path(path):
            yield value[MARK], category(path)
        else:
            for key, item in value.items():
                yield from blob_refs(item, path + (key,))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from blob_refs(item, path + (i,))


def measure(path, kind="project"):
    """Return exact file bytes and stored payload bytes without reading BLOBs.

    SQLite length(BLOB) obtains the size without materializing its content.
    The metadata sections read here are only the two asset-owning sections.
    A read transaction pins a consistent committed view; retry if the file
    changed across the measurement. No writes, checkpoint, VACUUM or hashes.
    """
    path = Path(path)
    before = stamp(path)
    if before is None:
        raise FileNotFoundError(path)
    if not is_container(path):
        return Storage(before[1], (('Legacy project', before[1]),), legacy=True)
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.25)) as db:
        db.execute('BEGIN')
        _check(db, kind)
        page_size = db.execute('PRAGMA page_size').fetchone()[0]
        page_count = db.execute('PRAGMA page_count').fetchone()[0]
        free = db.execute('PRAGMA freelist_count').fetchone()[0] * page_size
        lengths = dict(db.execute('SELECT blobs.digest, COALESCE(SUM(length(chunks.data)),0) FROM blobs LEFT JOIN chunks ON chunks.digest=blobs.digest GROUP BY blobs.digest'))
        counts = defaultdict(Counter)
        prefix = 'world:' if kind == 'session' else ''
        for name, text in db.execute("SELECT name,metadata FROM sections WHERE name IN (?,?,?,?,?)", (prefix+'project_characters',prefix+'shared_bodies',prefix+'pbr_materials',prefix+'variant_assets',prefix+'global_textures')):
            for key, group in blob_refs(json.loads(text), (name,)):
                counts[key][group] += 1
    if stamp(path) != before or page_count * page_size != before[1]:
        raise OSError('Project changed during storage measurement')
    groups = Counter(); avoided = 0
    for key, references in counts.items():
        n = lengths.get(key, 0)
        group = next(iter(references)) if len(references) == 1 else 'Shared assets'
        groups[group] += n
        avoided += n * (sum(references.values()) - 1)
    # Include all non-payload bytes (metadata, indexes, occupied page overhead)
    # and any unclassified blob data in the remainder. Never double count.
    groups['Reusable space'] = free
    overhead = before[1] - free - sum(groups[g] for g in groups if g != 'Reusable space')
    if overhead < 0:
        raise ValueError('Inconsistent project storage totals')
    groups['Data / database overhead'] += overhead
    return Storage(before[1], tuple((k, groups[k]) for k in COLORS if k in groups), avoided, len(lengths))


def format_bytes(n):
    if n is None: return '—'
    for unit, scale in [('GiB', 1024**3), ('MiB', 1024**2), ('KiB', 1024)]:
        if n >= scale: return f'{n/scale:,.1f} {unit}'
    return f'{n:,} B'


def published_size(mods, edid, previous=None, *, prefix='NVFMT Dev - '):
    """Measure manifest-owned files in the standard development mod only.

    A changed ownership manifest triggers a new measurement. This is size
    accounting, not verification of hashes or the current export selection.
    """
    if not mods or not re.fullmatch(r'[A-Za-z0-9_]+', edid or ''):
        return None, None
    from mo2_resources import owned_assets
    folder = Path(mods) / (prefix+edid)
    marker = folder/'.nvfmt-owner.json'
    try:
        key = (str(marker), tuple(stamp(marker) or ()))
        if previous and previous[0] == key:
            return previous
        if not key[1] or marker.is_symlink() or folder.is_symlink():return None, None
        owner = json.loads(marker.read_text(encoding='utf-8'))
        if owner.get('world') != edid or owner.get('plugin') not in (edid+'.esp', edid+'.esm'):
            return None, None
        names = [owner['plugin'], *owned_assets(owner)]
        total = 0
        root = folder.resolve()
        for name in names:
            p = folder/name
            if not p.resolve().is_relative_to(root) or not p.is_file():return None, None
            total += p.stat().st_size
        if tuple(stamp(marker) or ()) != key[1]:return None, None
        return key, (total, owner.get('scope', 'full'))
    except (OSError, ValueError, TypeError, AttributeError):
        return None, None


def collect(path, previous, preferences_path, edid, published, kind="project"):
    # Called only by worker. Stat changes gate database work; never reload a
    # huge legacy JSON or remeasure an unchanged database on the idle timer.
    key = (str(path), tuple(stamp(path) or ())) if path else None
    if previous and previous[0] == key:
        saved = previous
    elif key and key[1]:
        saved = (key, measure(path, kind))
    else:
        saved = (key, None)
    from nvforever_playtest import test_home
    mods = test_home(preferences_path,path)/'mods' if path and kind=='project' else None
    mod = published_size(mods, edid, published, prefix='FTT Dev - ')
    return saved, mod
