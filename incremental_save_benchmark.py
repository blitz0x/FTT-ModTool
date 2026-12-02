"""Synthetic storage-only benchmark for incremental named project saves.
Run with the source directory on PYTHONPATH. No installed game data required.
The fallback exercises the preview.9 shared-fields-only save path.
"""
import argparse, base64, inspect, json, statistics, tempfile, time
from pathlib import Path
from core import World
from edit_history import clone_world
from multiworld import project_content
from project_store import write,read
from session import stamp
from diagnostics import VERSION

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runs',type=int,default=7);p.add_argument('--output',type=Path);a=p.parse_args()
    if not 1<=a.runs<=50:p.error('Choose 1–50 runs')
    size=16;count=6;n=size*32+1
    # Flat, independent, maximum-sized terrain arrays; asset data is synthetic.
    def local(slot):return vars(World(name=f'Exterior {slot}',edid=f'Exterior{slot}',size=size,heights=[[64]*n for _ in range(n)],relief=0))
    from multiworld import META
    d=local(0);d['other_worlds']={str(i):{k:v for k,v in local(i).items() if k not in META} for i in range(1,count)};d['next_world_slot']=count
    d['global_textures']={'textures/ftt/fixture.dds':base64.b64encode(b'\x01'*(24*1024*1024)).decode('ascii')}
    full='previous_content' in inspect.signature(write).parameters
    samples=[];stats=[]
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'fixture.ftt';write(path,d,expected=None);size_bytes=path.stat().st_size;baseline=clone_world(d)
        for i in range(a.runs):
            changed=clone_world(baseline);changed['name']=f'Edited {i}';content=project_content(baseline);expected=stamp(path)
            kw={'previous_content':content} if full else {'previous':content['shared']}
            start=time.perf_counter();stats.append(write(path,changed,expected=expected,**kw));samples.append(round((time.perf_counter()-start)*1000,3))
            if read(path)!=changed:raise RuntimeError('Project round-trip mismatch')
            baseline=changed
    report={'version':VERSION,'scope':'Storage transaction only, synthetic data; not end-to-end UI, validation, NVForever, or real asset benchmark','worlds':count,'cells_per_world':size*size,'height_vertices_per_world':n*n,'embedded_asset_bytes':24*1024*1024,'container_bytes':size_bytes,'runs':a.runs,'samples_ms':samples,'median_ms':round(statistics.median(samples),3),'max_ms':max(samples),'stats':stats}
    text=json.dumps(report,indent=2)
    if a.output:a.output.write_text(text+'\n',encoding='utf-8')
    else:print(text)
if __name__=='__main__':main()
