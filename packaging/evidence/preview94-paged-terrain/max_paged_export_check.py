from pathlib import Path
import tempfile,time,json
from core import World,export,walk,decode_height
from project_store import write
from paged_terrain import PagedTerrain
from world_capacity import terrain_cell_id,exterior_reference_id
from test_world_capacity import obj
import test_core
f=test_core.Tests();f.setUp()
try:
    n=64*32+1;w=World(size=64,heights=[[64]*n for _ in range(n)],auto_navigation=False)
    w.objects=[obj(0,x=100,y=100),obj(32768,x=63*4096+100,y=63*4096+100)]
    p=f.root/'large.ftt';write(p,vars(w));v=World.load(p,paged_terrain=True);assert isinstance(v.heights,PagedTerrain)
    v.heights[32][32]=65;v.heights[-1][-1]=66;v.heights.prefetch((1,1,1,1));v.heights.prefetch((63,63,63,63));v.heights.release_cache()
    target=f.root/'Max.esm';start=time.perf_counter();report=export(v,f.m,target);elapsed=time.perf_counter()-start
    rs={r.id:r for r in walk(target.read_bytes())};lands=[r for r in rs.values() if r.typ=='LAND'];assert len(lands)==4096
    near=rs[terrain_cell_id(1,1)+1];far=rs[terrain_cell_id(63,63)+1]
    assert decode_height(near.fields()['VHGT'])[0][0]==65;assert decode_height(far.fields()['VHGT'])[-1][-1]==66
    assert exterior_reference_id(0) in rs
    assert sum(r.typ=='REFR' for r in rs.values())>=3
    print(json.dumps({'world_size':[64,64],'terrain_cells':len(lands),'report_records':report['records'],'export_seconds':round(elapsed,3),'near_edited_height':65,'far_edited_height':66,'cache':v.heights.stats(),'result':'pass'},indent=2))
finally:f.tearDown()
