"""Measure reproducible synthetic startup, indexing, save, preview and publishing.
Does not use or modify the installed game. Run on the target Windows PC as well.
"""
import argparse, datetime, hashlib, json, os, platform, statistics, sys, tempfile, time
from pathlib import Path
from diagnostics import VERSION
from core import World, export_archive
from project_store import read, write
from session import stamp
from ftt.records.record_index_service import RecordIndexService
from release_check import activate_test_suite


def measure(fn, samples):
    start=time.perf_counter();result=fn();samples.append(round((time.perf_counter()-start)*1000,3));return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runs',type=int,default=3);p.add_argument('--output',type=Path);args=p.parse_args()
    if not 1<=args.runs<=10:p.error('Choose 1 to 10 runs')
    activate_test_suite()
    try:
        from test_core import Tests
    except ModuleNotFoundError as exc:
        if exc.name != "test_core":raise
        p.error("Test suite missing. Restore TestSuite.zip from the development package.")
    from app import App
    results={};sizes={};errors=[];renderers=set()
    def sample(key,fn):return measure(fn,results.setdefault(key,[]))
    f=Tests();f.setUp()
    try:
        for i in range(args.runs):
            with tempfile.TemporaryDirectory(prefix='ftt-baseline-') as td:
                root=Path(td)
                app=sample('startup',lambda:App(root/'settings.json'))
                try:
                    app.report_callback_exception=lambda *exc:errors.append(str(exc[1]))
                    app.update();renderers.add(app.render_label.get())
                    sample('fixture_plugin_index',lambda:RecordIndexService().request([f.m.path]).result(timeout=30))
                    for label,size,count in [('small',1,10),('large',8,500)]:
                        w=World(size=size,relief=0,objects=[dict(slot=j,base=0x101,x=100+(j%20)*100,y=100+(j//20)*100,scale=1,angle=0,offset=0) for j in range(count)])
                        path=root/(label+'.ftt');sample(label+'_initial_save',lambda:write(path,w.__dict__,expected=None));sizes[label]=path.stat().st_size
                        previous=sample(label+'_reopen',lambda:read(path));changed={**previous,'name':'Edited '+label}
                        sample(label+'_incremental_save',lambda:write(path,changed,previous=previous,expected=stamp(path)))
                        if read(path)!=changed:raise RuntimeError('Save round-trip mismatch')
                        app.game_master=f.m;app.world=w;app.sync(draw=False);app.select_workflow('World Builder',remember=False);app.update()
                        sample(label+'_viewport_redraw',lambda:(app.redraw(),app.update()))
                        sample(label+'_publish_archive',lambda:export_archive(w,f.m,root/(label+'.zip')))
                finally:app.destroy()
    finally:f.tearDown()
    now=datetime.datetime.now(datetime.timezone.utc);out=args.output or Path(__file__).resolve().parent/'ReleaseChecks'/('baseline-'+now.strftime('%Y%m%dT%H%M%S%fZ')+'.json');out.parent.mkdir(parents=True,exist_ok=True)
    report=dict(benchmark_schema=2,runs=args.runs,comparison_profile=hashlib.sha256((platform.node()+platform.machine()+platform.processor()).encode()).hexdigest()[:16],renderers=sorted(renderers),version=VERSION,utc=now.isoformat(),platform=platform.platform(),python=sys.version,software_mode=os.environ.get('NVF_SOFTWARE')=='1',scope='Synthetic fixture master, viewport and projects; not real game/DLC asset performance or runtime certification',fixture_sizes_bytes=sizes,callback_errors=errors,measurements_ms={key:dict(samples=values,median=round(statistics.median(values),3),max=max(values)) for key,values in results.items()})
    with out.open('x',encoding='utf-8') as stream:json.dump(report,stream,indent=2)
    print(out);return int(bool(errors))

if __name__=='__main__':raise SystemExit(main())
