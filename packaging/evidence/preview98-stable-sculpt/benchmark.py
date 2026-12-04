import time,statistics,sys,math
from core import World
from viewport import TerrainView
from gpu_view import terrain_mesh
from terrain_visual import material_meshes
from native_gl import Renderer
from terrain_sculpt import dab
from paged_terrain import page_world
mode=sys.argv[1]
for size in (4,16):
 w=World(size=size,relief=0)
 if size>=8:page_world(w)
 v=TerrainView();v.reset(w);c=v.camera;c.width=1200;c.height=800;c.pitch=90;c.yaw=0
 center=w.n//2
 w.paint={str(j*w.n+i):{'257':128} for j in range(center-12,center+12) for i in range(center-12,center+12)}
 def color(z):
  lo,span=color.terrain_range;t=(z-lo)/span
  return '#%02x%02x%02x'%tuple(max(0,min(255,int(a+b*t))) for a,b in ((58,135),(72,103),(66,65)))
 raw=b'placeholder';mats={256:('base',raw),257:('paint',raw)}
 def render():
  lo,hi=v.elevation_bounds(w);color.terrain_range=(lo/8,max(1,(hi-lo)/8))
  kw=dict(interactive=mode=='97-coarse',weights_cache=v.terrain_weights_cache)
  if mode=='98':kw.update(layout_cache=v.terrain_layout_cache,sampling_state=v.terrain_sampling)
  m=terrain_mesh(w,c,color,v.bounds,v.terrain_cache,{},**kw)
  layers=material_meshes(m,w,256,mats,{})
  for layer in layers:Renderer.lighting(layer)
  return len(m.faces)
 render();times=[]
 for k in range(10):
  start=time.perf_counter();b=[];dab(w,(center*128,center*128),'Raise',8,4,changed_bounds=b)
  if mode=='98':v.sculpt_changed(w,b,(center-8,center-8,center+8,center+8))
  else:v.sculpt_changed(w,b)
  faces=render();times.append((time.perf_counter()-start)*1000)
 print(f'{mode} {size}x{size}: median {statistics.median(times[2:]):.3f} ms, {faces:,} triangles')
