"""Reproducible storage/snapshot microbenchmark (not an FPS benchmark)."""
import argparse,gc,json,statistics,tempfile,time,tracemalloc
from pathlib import Path
from core import World
from edit_history import clone_field
from project_store import read,write
from paged_terrain import PagedTerrain

def elapsed(fn):
    t=time.perf_counter();result=fn();return result,(time.perf_counter()-t)*1000

def measured(fn,runs):
    timings=[]
    for _ in range(runs):
        result,ms=elapsed(fn);timings.append(ms);del result
    gc.collect();tracemalloc.start();result=fn();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();del result
    return dict(median_ms=round(statistics.median(timings),3),peak_traced_bytes=peak,runs=runs)

def benchmark(size=64,runs=5):
    n=size*32+1
    w=World(size=size,heights=[[64]*n for _ in range(n)],auto_navigation=False)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'world.ftt';write(p,vars(w))
        dense,dt=elapsed(lambda:read(p));paged,pt=elapsed(lambda:read(p,paged_terrain=True));h=paged['heights']
        if not isinstance(h,PagedTerrain):raise ValueError('Benchmark requires at least 64 cells')
        # A one-cell edit with a one-cell halo.
        c=size//2;h.prefetch((c,c,c,c));h[c*32][c*32]+=1;dense['heights'][c*32][c*32]+=1
        snap_dense=measured(lambda:clone_field('heights',dense['heights']),runs)
        snap_paged=measured(lambda:clone_field('heights',h),runs)
        first=h.stats();h.prefetch((1,1,1,1));assert h[c*32][c*32]==65
        second=h.stats();h.release_cache();assert h[c*32][c*32]==65
        return {'dimensions':[size,size],'vertices':n*n,'initial_read_ms':{'dense':round(dt,3),'paged':round(pt,3)},'snapshot':{'dense':snap_dense,'paged':snap_paged},'selected_cell_cache':first,'after_region_change_and_old_cell_read':second,'staged_terrain_bytes':sum(c.width*c.height*4 for c in h.cells.values()),'notes':'Synthetic flat terrain, local temporary-file staging; timings exclude UI, assets, validation and NVForever. Peak traced bytes measures allocations during one isolated snapshot, not total app RSS.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--size',type=int,default=64);parser.add_argument('--runs',type=int,default=5);a=parser.parse_args();print(json.dumps(benchmark(a.size,a.runs),indent=2))
