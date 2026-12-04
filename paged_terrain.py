"""Live, bounded terrain-cell cache for large exteriors.

The backing file is a private, immutable snapshot, never a handle to the
user's mutable project database. Dirty cells are frozen into compact values
before eviction or snapshotting. History, export and autosave snapshots share
immutable pages, not mutable cache entries. The established row/index API is
preserved; project serialization still uses ordinary preview.93 cell records.
"""
from array import array
from collections import OrderedDict
from dataclasses import dataclass
from operator import index
from tempfile import TemporaryFile
from threading import Lock

from cell_storage import STEP, tile_shape, owner

MIN_CELLS = 64
CACHE_CELLS = 128


class TerrainBackingError(OSError):
    """Private temporary storage unavailable; the project itself is untouched."""


class TileBacking:
    def __init__(self):
        try:
            self.file = TemporaryFile(mode='w+b')
        except OSError as exc:
            raise TerrainBackingError('Cannot create temporary terrain backing') from exc
        self.lock = Lock()
        self.length = 0

    def append(self, data):
        with self.lock:
            offset = self.length
            try:
                self.file.seek(offset)
                if self.file.write(data) != len(data):
                    raise OSError('Incomplete temporary write')
            except OSError as exc:
                raise TerrainBackingError('Could not stage terrain cell') from exc
            self.length += len(data)
        return offset

    def read(self, offset, size):
        with self.lock:
            self.file.seek(offset)
            data = self.file.read(size)
        if len(data) != size:
            raise OSError('Incomplete temporary terrain cell')
        return data

    def __del__(self):
        f = getattr(self, 'file', None)
        if f is not None:
            f.close()


@dataclass(frozen=True)
class PackedCell:
    width: int
    height: int
    low: int
    high: int
    payload: bytes | None = None
    backing: TileBacking | None = None
    offset: int = 0

    @classmethod
    def from_rows(cls, rows, backing=None):
        if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError('Invalid terrain cell shape')
        values = array('i')
        for row in rows:
            if any(type(v) is not int or abs(v) > 100000 for v in row):
                raise ValueError('Invalid terrain height')
            values.extend(row)
        return cls.from_values(len(rows[0]), len(rows), values, backing)

    @classmethod
    def from_values(cls, width, height, values, backing=None):
        data = values.tobytes()
        low, high = min(values), max(values)
        if backing is not None:
            return cls(width, height, low, high, backing=backing, offset=backing.append(data))
        return cls(width, height, low, high, payload=data)

    def bytes(self):
        if self.payload is not None:
            return self.payload
        return self.backing.read(self.offset, self.width * self.height * array('i').itemsize)

    def decode(self):
        values = array('i')
        values.frombytes(self.bytes())
        return values

    def rows(self):
        values = self.decode()
        return [list(values[i:i+self.width]) for i in range(0, len(values), self.width)]

    def same(self, other):
        if self is other or self == other:
            return True
        return (self.width, self.height, self.low, self.high) == (other.width, other.height, other.low, other.high) and self.bytes() == other.bytes()


def _idx(i, length):
    i = index(i)
    if i < 0:
        i += length
    if not 0 <= i < length:
        raise IndexError('terrain index out of range')
    return i


class _FixedList(list):
    """List-compatible fixed-size view (including the JSON encoder).

    Never let inherited C list mutators silently change the unused list body.
    Terrain resizing is a separate world operation, not a row mutation.
    """
    def _fixed(self, *args, **kwargs):
        raise TypeError('Terrain dimensions are fixed; use Expand terrain')
    append = extend = insert = pop = remove = clear = reverse = sort = _fixed
    __delitem__ = __iadd__ = __imul__ = _fixed

    def __contains__(self, item):
        return any(v == item for v in self)

    def count(self, item):
        return sum(v == item for v in self)

    def index(self, item, start=0, stop=None):
        for i in range(*slice(start, stop).indices(len(self))):
            if self[i] == item:
                return i
        raise ValueError('Value not in terrain')

    def __reversed__(self):
        return (self[i] for i in range(len(self)-1, -1, -1))

    def __add__(self, other):
        return list(self) + other

    def __radd__(self, other):
        return other + list(self)

    def __mul__(self, n):
        return list(self) * n
    __rmul__ = __mul__

    def __ne__(self, other):
        return not self == other


class TerrainRow(_FixedList):
    def __init__(self, grid, y):
        self.grid, self.y = grid, y

    def __len__(self):
        return self.grid.n

    def __iter__(self):
        return iter(self.grid.row_slice(self.y, 0, len(self)))

    def __getitem__(self, i):
        if isinstance(i, slice):
            start, stop, step = i.indices(len(self))
            if step == 1:
                return self.grid.row_slice(self.y, start, stop)
            return [self[j] for j in range(start, stop, step)]
        return self.grid.get(_idx(i, len(self)), self.y)

    def __setitem__(self, i, value):
        if isinstance(i, slice):
            ids = range(*i.indices(len(self)))
            values = list(value)
            if len(ids) != len(values):
                self._fixed()
            # Validate the entire slice before making changes.
            for v in values:
                self.grid.check_height(v)
            for j, v in zip(ids, values):
                self.grid.set(j, self.y, v)
        else:
            self.grid.set(_idx(i, len(self)), self.y, value)

    def copy(self):
        return self.grid.row_slice(self.y, 0, len(self))

    def __copy__(self):
        return self.copy()

    def __deepcopy__(self, memo):
        return self.copy()

    def __eq__(self, other):
        if self is other:
            return True
        return isinstance(other, list) and len(self) == len(other) and self.copy() == (other.copy() if isinstance(other, TerrainRow) else other)

    def __repr__(self):
        return repr(self.copy())


class PagedTerrain(_FixedList):
    def __init__(self, width, height, cells, capacity=CACHE_CELLS):
        if not (1 <= width <= 64 and 1 <= height <= 64 and type(capacity) is int and capacity >= 1):
            raise ValueError('Invalid paged terrain dimensions/cache')
        self.width, self.height = width, height
        self.n, self.ny = width*STEP+1, height*STEP+1
        self.capacity = capacity
        self.cells = dict(cells)
        if len(self.cells) != width * height:
            raise ValueError('Incomplete terrain pages')
        for y in range(height):
            for x in range(width):
                cell = self.cells.get((x,y))
                if not isinstance(cell, PackedCell) or (cell.width, cell.height) != tile_shape(width,height,x,y):
                    raise ValueError('Invalid terrain page')
        self.cache = OrderedDict()
        self.dirty = set()
        self.loads = 0
        self.evictions = 0

    @classmethod
    def from_dense(cls, rows, width, height, capacity=CACHE_CELLS):
        if len(rows) != height*STEP+1 or any(len(r) != width*STEP+1 for r in rows):
            raise ValueError('Invalid terrain dimensions')
        backing = TileBacking()
        cells = {}
        for y in range(height):
            for x in range(width):
                tw, th = tile_shape(width,height,x,y)
                cells[x,y] = PackedCell.from_rows([r[x*STEP:x*STEP+tw] for r in rows[y*STEP:y*STEP+th]], backing)
        return cls(width,height,cells,capacity)

    @staticmethod
    def check_height(value):
        if type(value) is not int or abs(value) > 100000:
            raise ValueError('Invalid terrain height')

    def __len__(self):
        return self.ny

    def __iter__(self):
        return (TerrainRow(self,y) for y in range(self.ny))

    def __getitem__(self, y):
        if isinstance(y, slice):
            return [TerrainRow(self,j) for j in range(*y.indices(self.ny))]
        return TerrainRow(self,_idx(y,self.ny))

    def __setitem__(self, y, row):
        if isinstance(y, slice):
            ids = range(*y.indices(self.ny)); rows = [list(r) for r in row]
            if len(ids) != len(rows) or any(len(r) != self.n for r in rows):
                self._fixed()
            for r in rows:
                for v in r:
                    self.check_height(v)
            for j, r in zip(ids,rows):
                self[j][:] = r
        else:
            self[_idx(y,self.ny)][:] = row

    def _freeze(self, xy):
        if xy in self.dirty:
            old = self.cells[xy]
            self.cells[xy] = PackedCell.from_values(old.width,old.height,self.cache[xy])
            self.dirty.remove(xy)
        return self.cells[xy]

    def page(self, xy):
        """An immutable cell snapshot, safe to share between threads/grids."""
        return self._freeze(xy)

    def _load(self, xy):
        if xy in self.cache:
            self.cache.move_to_end(xy)
            return self.cache[xy]
        if len(self.cache) >= self.capacity:
            first = next(iter(self.cache))
            self._freeze(first)
            self.cache.pop(first)
            self.evictions += 1
        values = self.cells[xy].decode()
        self.cache[xy] = values
        self.loads += 1
        return values

    def get(self,x,y):
        xy = owner(x,y,self.width,self.height)
        cx,cy = xy; tw = self.cells[xy].width
        return self._load(xy)[(y-cy*STEP)*tw+x-cx*STEP]

    def set(self,x,y,value):
        self.check_height(value)
        xy = owner(x,y,self.width,self.height)
        cx,cy = xy; tw = self.cells[xy].width
        data = self._load(xy); i = (y-cy*STEP)*tw+x-cx*STEP
        if data[i] != value:
            data[i] = value
            self.dirty.add(xy)

    def row_slice(self,y,start,stop):
        result = []
        cy = min(y//STEP,self.height-1)
        while start < stop:
            cx = min(start//STEP,self.width-1); xy = (cx,cy)
            tw = self.cells[xy].width
            local = start-cx*STEP; count = min(stop-start,tw-local)
            i = (y-cy*STEP)*tw+local
            result.extend(self._load(xy)[i:i+count]);start += count
        return result

    def bounds(self):
        for xy in tuple(self.dirty):
            self._freeze(xy)
        return min(c.low for c in self.cells.values()),max(c.high for c in self.cells.values())

    def release_cache(self):
        for xy in tuple(self.dirty):
            self._freeze(xy)
        self.cache.clear()

    def prefetch(self,area,padding=1):
        """Keep a small selected region and its shared north/east vertices warm."""
        x0,y0,x1,y1 = area
        if not (0 <= x0 <= x1 < self.width and 0 <= y0 <= y1 < self.height):
            raise ValueError('Invalid terrain region')
        bounds=(max(0,x0-padding),max(0,y0-padding),min(self.width-1,x1+padding),min(self.height-1,y1+padding))
        a,b,c,d=bounds
        if (c-a+1)*(d-b+1)>self.capacity:
            return 0 # demand paging is better for large selections
        cells=[(x,y) for y in range(b,d+1) for x in range(a,c+1)]
        wanted=set(cells)
        for xy in tuple(self.cache):
            if xy not in wanted:
                self._freeze(xy); self.cache.pop(xy); self.evictions+=1
        for xy in cells:
            self._load(xy)
        return len(cells)

    def stats(self):
        return dict(total=len(self.cells),resident=len(self.cache),capacity=self.capacity,loads=self.loads,evictions=self.evictions,dirty=len(self.dirty),packed_edits=sum(len(c.payload) for c in self.cells.values() if c.payload is not None))

    def snapshot(self):
        for xy in tuple(self.dirty):
            self._freeze(xy)
        return PagedTerrain(self.width,self.height,self.cells,self.capacity)

    def copy(self):
        # A caller expecting a row list can explicitly materialize through slices.
        return self.snapshot()

    def __copy__(self):
        return self.snapshot()

    def __deepcopy__(self,memo):
        result=self.snapshot();memo[id(self)]=result;return result

    def __eq__(self,other):
        if self is other:
            return True
        if isinstance(other,PagedTerrain):
            return (self.width,self.height)==(other.width,other.height) and all(self.page(xy).same(other.page(xy)) for xy in self.cells)
        return isinstance(other,list) and len(self)==len(other) and all(r==s for r,s in zip(self,other))

    def __repr__(self):
        return f'PagedTerrain({self.width}x{self.height}, {len(self.cache)}/{self.capacity} cached)'


def page_data(data, *, minimum=MIN_CELLS):
    """Convert dense generated/legacy terrain without changing saved fields."""
    w = data.get('size'); h = data.get('size_y') or w; rows = data.get('heights')
    if type(w) is int and type(h) is int and w*h >= minimum and not isinstance(rows,PagedTerrain) and isinstance(rows,list):
        try:
            data['heights'] = PagedTerrain.from_dense(rows,w,h)
        except TerrainBackingError:
            import logging
            logging.getLogger('FTTModTool').warning('Temporary terrain backing unavailable; using dense terrain',exc_info=True)
    return data


def page_world(world, *, minimum=MIN_CELLS):
    page_data(vars(world),minimum=minimum)
    for data in world.other_worlds.values():
        page_data(data,minimum=minimum)
    return world


def release_world_caches(world):
    for data in (vars(world),*world.other_worlds.values()):
        rows=data.get('heights')
        if isinstance(rows,PagedTerrain):rows.release_cache()


def elevation_bounds(heights):
    return heights.bounds() if isinstance(heights,PagedTerrain) else (min(map(min,heights)),max(map(max,heights)))
