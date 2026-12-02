"""Scene-only LRU accounting. Mesh geometry and textures are read-only after load."""
from collections import OrderedDict

class SceneMeshCache(OrderedDict):
    """Maintain insertion-time costs rather than scanning every cached mesh.
    Counts diffuse bytes as before, not total process/GPU memory.
    """
    def __init__(self):
        super().__init__();self.costs={};self.geometry=0;self.texture_bytes=0
    def _subtract(self,key):
        geometry,textures=self.costs.pop(key)
        self.geometry-=geometry;self.texture_bytes-=textures
    def __setitem__(self,key,value):
        mesh,_=value
        cost=(len(mesh.vertices)+len(mesh.faces),sum(len(b) for b in mesh.textures.values())) if mesh else (0,0)
        if key in self:self._subtract(key)
        super().__setitem__(key,value)
        self.costs[key]=cost;self.geometry+=cost[0];self.texture_bytes+=cost[1]
    def __delitem__(self,key):
        super().__delitem__(key);self._subtract(key)
    def popitem(self,last=True):
        key,value=super().popitem(last=last);self._subtract(key);return key,value
    def pop(self,key,*default):
        if key not in self:return super().pop(key,*default)
        value=super().pop(key);self._subtract(key);return value
    def clear(self):
        super().clear();self.costs.clear();self.geometry=0;self.texture_bytes=0
