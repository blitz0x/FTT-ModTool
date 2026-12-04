"""Transient exterior reference isolation. Original indices are never renumbered."""
from cell_planner import cell_at
from construction_layers import visible

class RegionalView:
    def __init__(self):
        self.world = None
        self.area = None

    def clear(self):
        self.world = None
        self.area = None

    def set(self, world, area):
        x0,y0,x1,y1 = area
        if not (0 <= x0 <= x1 < world.size and 0 <= y0 <= y1 < world.height_cells):
            raise ValueError('Region is outside this worldspace.')
        self.world = world
        self.area = tuple(area)

    def active(self, world):
        if self.world is not world or (self.area and (self.area[2]>=world.size or self.area[3]>=world.height_cells)):
            self.clear()
        return self.area is not None

    def contains(self, world, obj):
        if not self.active(world): return True
        cell = cell_at(obj['x'],obj['y'],world.size,world.height_cells)
        if cell is None: return False
        x0,y0,x1,y1 = self.area
        return x0 <= cell[0] <= x1 and y0 <= cell[1] <= y1

    def rows(self, world, selected=()):
        if not self.active(world): return [(i,o) for i,o in enumerate(world.objects) if visible(world,o)]
        selected = set(selected)
        x0,y0,x1,y1 = self.area
        # Use exact cell boundaries; selection remains visible during a drag
        # across the region edge, or when explicitly selected in the full list.
        left,bottom,right,top = x0*4096,y0*4096,(x1+1)*4096,(y1+1)*4096
        return [(i,o) for i,o in enumerate(world.objects)
                if visible(world,o) and (i in selected or (left <= o['x'] < right and bottom <= o['y'] < top))]
