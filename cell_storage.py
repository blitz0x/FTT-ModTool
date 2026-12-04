"""Cell-addressed exterior storage, independent of the active editor world.

Shared terrain vertices belong to the cell on their north/east side, except
at the outer edge. A vertex is stored exactly once. All keys use persistent
world slots, never a world's current position in the editor's layout.
"""
from collections import defaultdict

PREFIX='cell:'
MARK='$ftt_cell_fields'
STEP=32
CELL=4096
MAX_AXIS=64


def key(slot,field,x=None,y=None):
    return f'{PREFIX}{slot}:{field}' if x is None else f'{PREFIX}{slot}:{field}:{x}:{y}'


def owner(x,y,w,h):
    return min(x//STEP,w-1),min(y//STEP,h-1)


def tile_shape(w,h,x,y):
    return STEP+int(x==w-1),STEP+int(y==h-1)


class TerrainTile:
    """A lightweight view: unchanged tiles never need JSON serialization."""
    __slots__=('rows','x','y','width','height')
    def __init__(self,rows,w,h,x,y):
        self.rows=rows;self.x=x*STEP;self.y=y*STEP
        self.width,self.height=tile_shape(w,h,x,y)
    def materialize(self):
        from paged_terrain import PagedTerrain
        if isinstance(self.rows,PagedTerrain):return self.rows.page((self.x//STEP,self.y//STEP)).rows()
        return [r[self.x:self.x+self.width] for r in self.rows[self.y:self.y+self.height]]
    def __eq__(self,other):
        if not isinstance(other,TerrainTile):return NotImplemented
        if (self.width,self.height)!=(other.width,other.height):return False
        if self.rows is other.rows and (self.x,self.y)==(other.x,other.y):return True
        from paged_terrain import PagedTerrain
        if isinstance(self.rows,PagedTerrain) and isinstance(other.rows,PagedTerrain):
            return self.rows.page((self.x//STEP,self.y//STEP)).same(other.rows.page((other.x//STEP,other.y//STEP)))
        if isinstance(self.rows,PagedTerrain) or isinstance(other.rows,PagedTerrain):return self.materialize()==other.materialize()
        return all(a is b and self.x==other.x or a[self.x:self.x+self.width]==b[other.x:other.x+other.width]
                   for a,b in zip(self.rows[self.y:self.y+self.height],other.rows[other.y:other.y+other.height]))


def _slot(s):
    return isinstance(s,str) and s.isascii() and s.isdecimal() and len(s)<=10 and str(int(s))==s


def _dimensions(d):
    w=d.get('size');h=d.get('size_y')
    if h is None:h=w
    if type(w) is int and type(h) is int and 1<=w<=MAX_AXIS and 1<=h<=MAX_AXIS:return w,h
    return None


def _partition(slot,d,parts):
    if MARK in d:raise ValueError('Reserved FTT cell metadata field')
    dims=_dimensions(d)
    if dims is None:return d
    w,h=dims;n=w*STEP+1;ny=h*STEP+1
    meta=dict(d);layout={'size':[w,h],'fields':[]}
    heights=d.get('heights')
    if isinstance(heights,list) and len(heights)==ny and all(isinstance(row,list) and len(row)==n for row in heights):
        layout['fields'].append('h');meta.pop('heights')
        for y in range(h):
            for x in range(w):parts[key(slot,'h',x,y)]=TerrainTile(heights,w,h,x,y)
    objects=d.get('objects');by_cell=defaultdict(list);order=[];seen=set()
    if isinstance(objects,list):
        for obj in objects:
            if not isinstance(obj,dict):break
            ident=obj.get('slot');x=obj.get('x');y=obj.get('y')
            if type(ident) is not int or ident in seen or type(x) not in (int,float) or type(y) not in (int,float) or not (0<=x<w*CELL and 0<=y<h*CELL):break
            seen.add(ident);order.append(ident);by_cell[int(x//CELL),int(y//CELL)].append(obj)
        else:
            layout['fields'].append('o');parts[key(slot,'order')]=order;meta.pop('objects')
            for (x,y),items in by_cell.items():parts[key(slot,'o',x,y)]=items
    paint=d.get('paint');by_cell=defaultdict(dict)
    if isinstance(paint,dict):
        for index,weights in paint.items():
            if not _slot(index) or int(index)>=n*ny:break
            j,i=divmod(int(index),n);x,y=owner(i,j,w,h)
            # Local vertex indices are stable during independent-axis expansion.
            by_cell[x,y][str((j-y*STEP)*(STEP+1)+i-x*STEP)]=weights
        else:
            layout['fields'].append('p');layout['paint_count']=len(paint);meta.pop('paint')
            for (x,y),items in by_cell.items():parts[key(slot,'p',x,y)]=items
    if layout['fields']:
        parts[key(slot,'layout')]=layout;meta[MARK]=layout['fields']
    return meta


def partition(data):
    """Return shallow metadata and cell views; preserve malformed/unknown fields.

    The public storage API also accepts arbitrary dictionaries for tooling.
    Only recognized, dimensioned exterior data is partitioned.
    """
    slot=data.get('world_slot');others=data.get('other_worlds',{})
    if MARK in data or (isinstance(others,dict) and any(isinstance(v,dict) and MARK in v for v in others.values())):raise ValueError('Reserved FTT cell metadata field')
    if type(slot) is not int or not _slot(str(slot)) or not isinstance(others,dict) or any(not _slot(k) or k==str(slot) or not isinstance(v,dict) for k,v in others.items()):return data,{}
    parts={};meta=_partition(str(slot),data,parts)
    if 'other_worlds' in data:
        meta=dict(meta);meta['other_worlds']={k:_partition(k,v,parts) for k,v in others.items()}
    return meta,parts


def align_terrain_baseline(incoming,prior):
    """Compare each full row once, then reuse equal row identities in tile views.

    This avoids slicing four million unchanged vertices repeatedly on a name
    edit. The data and detached baseline are never changed; only temporary
    views are redirected to equal immutable-for-this-transaction rows.
    """
    aligned={}
    for name,tile in incoming.items():
        if not isinstance(tile,TerrainTile):continue
        old=prior.get(name)
        if not isinstance(old,TerrainTile):continue
        from paged_terrain import PagedTerrain
        if isinstance(tile.rows,PagedTerrain) or isinstance(old.rows,PagedTerrain):continue
        pair=(id(tile.rows),id(old.rows))
        if pair not in aligned:
            if tile.rows==old.rows:aligned[pair]=old.rows
            else:
                aligned[pair]=[old.rows[i] if i<len(old.rows) and row==old.rows[i] else row for i,row in enumerate(tile.rows)]
        tile.rows=aligned[pair]


def _layout(layout):
    if not isinstance(layout,dict):raise ValueError('Invalid FTT cell layout')
    dims=layout.get('size');fields=layout.get('fields')
    if not isinstance(dims,list) or len(dims)!=2 or any(type(v) is not int or not 1<=v<=MAX_AXIS for v in dims) or not isinstance(fields,list) or not fields or any(f not in ('h','o','p') for f in fields) or len(set(fields))!=len(fields):raise ValueError('Invalid FTT cell layout')
    return dims[0],dims[1],fields


def _restore(slot,d,layout,parts):
    w,h,fields=_layout(layout);n=w*STEP+1;ny=h*STEP+1
    if _dimensions(d)!=(w,h):raise ValueError('FTT cell dimensions disagree with world metadata')
    result=dict(d)
    if result.pop(MARK,None)!=fields:raise ValueError('FTT cell manifest disagrees with world metadata')
    for f,field in [('h','heights'),('o','objects'),('p','paint')]:
        if f in fields and field in result:raise ValueError('Duplicate FTT world field')
    if 'h' in fields:
        from paged_terrain import PackedCell,PagedTerrain
        first=parts.get(key(slot,'h',0,0))
        if isinstance(first,PackedCell):
            cells={(x,y):parts.pop(key(slot,'h',x,y),None) for y in range(h) for x in range(w)}
            result['heights']=PagedTerrain(w,h,cells)
        else:
            heights=[[] for _ in range(ny)]
            for y in range(h):
                for x in range(w):
                    rows=parts.pop(key(slot,'h',x,y),None);tw,th=tile_shape(w,h,x,y)
                    if not isinstance(rows,list) or len(rows)!=th or any(not isinstance(row,list) or len(row)!=tw for row in rows):raise ValueError(f'Missing or invalid FTT terrain cell {slot}:{x},{y}')
                    for j,row in enumerate(rows):heights[y*STEP+j].extend(row)
            result['heights']=heights
    if 'o' in fields:
        objects={};order=parts.pop(key(slot,'order'),None)
        if not isinstance(order,list) or any(type(i) is not int for i in order) or len(set(order))!=len(order):raise ValueError('Invalid FTT reference order')
        for y in range(h):
            for x in range(w):
                items=parts.pop(key(slot,'o',x,y),[])
                if not isinstance(items,list):raise ValueError('Invalid FTT reference cell')
                for o in items:
                    if not isinstance(o,dict) or type(o.get('slot')) is not int or o['slot'] in objects or type(o.get('x')) not in (int,float) or type(o.get('y')) not in (int,float) or not (x*CELL<=o['x']<(x+1)*CELL and y*CELL<=o['y']<(y+1)*CELL):raise ValueError('Invalid FTT cell reference')
                    objects[o['slot']]=o
        if set(order)!=objects.keys():raise ValueError('Missing FTT cell reference')
        result['objects']=[objects[i] for i in order]
    if 'p' in fields:
        paint={}
        for y in range(h):
            for x in range(w):
                items=parts.pop(key(slot,'p',x,y),{});tw,th=tile_shape(w,h,x,y)
                if not isinstance(items,dict):raise ValueError('Invalid FTT paint cell')
                for i,weights in items.items():
                    if not _slot(i):raise ValueError('Invalid FTT paint vertex')
                    j,i=divmod(int(i),STEP+1)
                    if j>=th or i>=tw:raise ValueError('Invalid FTT paint vertex')
                    paint[str((y*STEP+j)*n+x*STEP+i)]=weights
        if type(layout.get('paint_count')) is not int or len(paint)!=layout['paint_count']:raise ValueError('Missing FTT paint data')
        result['paint']=paint
    return result


def restore(data,parts):
    if not parts and MARK not in data and not any(isinstance(v,dict) and MARK in v for v in (data.get('other_worlds',{}).values() if isinstance(data.get('other_worlds'),dict) else ())):return data
    parts=dict(parts);slot=data.get('world_slot');others=data.get('other_worlds',{})
    if type(slot) is not int or not isinstance(others,dict):raise ValueError('Missing FTT world metadata')
    def one(s,d):
        layout=parts.pop(key(s,'layout'),None)
        if layout is None:
            if MARK in d:raise ValueError('Missing FTT cell manifest')
            return d
        return _restore(s,d,layout,parts)
    result=one(str(slot),data)
    if 'other_worlds' in data:
        result=dict(result);result['other_worlds']={s:one(s,d) for s,d in others.items()}
    if parts:raise ValueError('Unexpected FTT cell records')
    return result
