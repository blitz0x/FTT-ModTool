"""Read-only spatial index for authored exterior cells; no plugin identities change."""
from collections import defaultdict
CELL_SIZE=4096


def cell_at(x,y,size,size_y=None):
    if 0<=x<size*CELL_SIZE and 0<=y<(size if size_y is None else size_y)*CELL_SIZE:
        return int(x//CELL_SIZE),int(y//CELL_SIZE)
    return None


def bounds(a,b):
    return min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])


class CellIndex:
    def __init__(self,world):
        self.size=world.size
        self.by_cell=defaultdict(list)
        for i,o in enumerate(world.objects):
            p=cell_at(o['x'],o['y'],world.size,world.height_cells)
            if p is not None:self.by_cell[p].append(i)
        self.water=set(world.water)
        self.nav=set(world.navigation.get('cells',{}))
        self.total=len(world.objects)

    def indices(self,area):
        x0,y0,x1,y1=area
        return sorted(i for y in range(y0,y1+1) for x in range(x0,x1+1) for i in self.by_cell.get((x,y),()))

    def counts(self,area):
        x0,y0,x1,y1=area
        keys=[f'{x},{y}' for y in range(y0,y1+1) for x in range(x0,x1+1)]
        return len(keys),len(self.indices(area)),sum(k in self.water for k in keys),sum(k in self.nav for k in keys)


def focus_region(camera,world,area):
    x0,y0,x1,y1=area
    camera.x=(x0+x1+1)*CELL_SIZE/2
    camera.y=(y0+y1+1)*CELL_SIZE/2
    camera.z=world.height(camera.x,camera.y)
    camera.extent=max(world.extent)
    camera.zoom=max(.45,min(2048,camera.extent/(max(x1-x0+1,y1-y0+1)*CELL_SIZE)*.9))
