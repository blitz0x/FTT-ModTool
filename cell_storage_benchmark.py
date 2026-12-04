"""Synthetic localized terrain-save benchmark; no game or GPU required.

Optionally compare with an unmodified previous project_store.py passed as
--baseline. The benchmark measures SQLite save transactions only, not cloning,
validation, undo, graphical editing, initial loading or game performance.
"""
import argparse, importlib.util, json, statistics, tempfile, time
from pathlib import Path
from core import World
from edit_history import clone_world
from multiworld import project_content
from session import stamp
import project_store
from diagnostics import VERSION


def run(store, size, runs, path):
    n=size*32+1
    world=World(size=size,relief=0,heights=[[64]*n for _ in range(n)])
    data=vars(world);store.write(path,data,expected=None);initial_bytes=path.stat().st_size
    samples=[];stats=[]
    for i in range(runs):
        prior=clone_world(data)
        world.heights[1][1]+=1
        start=time.perf_counter()
        result=store.write(path,data,previous_content=project_content(prior),expected=stamp(path))
        samples.append(round((time.perf_counter()-start)*1000,3));stats.append(result)
        if store.read(path)!=data:raise RuntimeError('Roundtrip mismatch')
    # Metadata-only save, measured separately.
    prior=clone_world(data);world.name='Changed name';start=time.perf_counter()
    meta=store.write(path,data,previous_content=project_content(prior),expected=stamp(path));meta_ms=round((time.perf_counter()-start)*1000,3)
    if store.read(path)!=data:raise RuntimeError('Roundtrip mismatch')
    return dict(initial_bytes=initial_bytes,samples_ms=samples,median_ms=round(statistics.median(samples),3),stats=stats,metadata_only_ms=meta_ms,metadata_only_stats=meta)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--size',type=int,default=64);p.add_argument('--runs',type=int,default=5);p.add_argument('--baseline',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    if not 1<=a.size<=64 or not 1<=a.runs<=20:p.error('Size must be 1–64; runs 1–20')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);report=dict(version=VERSION,size=a.size,cells=a.size**2,vertices=(a.size*32+1)**2,runs=a.runs,scope='Synthetic flat exterior; storage transactions only; no validation, cloning, UI, runtime or asset timing')
        if a.baseline:
            spec=importlib.util.spec_from_file_location('old_project_store',a.baseline);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
            report['baseline']=run(old,a.size,a.runs,root/'old.ftt')
        report['cell_storage']=run(project_store,a.size,a.runs,root/'cell.ftt')
    text=json.dumps(report,indent=2)+'\n'
    if a.output:a.output.write_text(text,encoding='utf-8')
    else:print(text)

if __name__=='__main__':main()
