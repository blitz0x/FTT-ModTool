"""Persistent developer evidence; independent of the open project and game."""
import datetime, hashlib, json, platform, sys, zipfile
from pathlib import Path
from uuid import uuid4
from release_check import ROOT, FOUNDATION, REFERENCE, available_modules, run_suite, run_process, save_report
from diagnostics import VERSION

def new_path(root):
    return Path(root)/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8])

def history(root):
    rows=[]
    for path in Path(root).glob('*/report.json'):
        try:
            report=json.loads(path.read_text(encoding='utf-8'))
            if isinstance(report,dict) and report.get('kind') in ('regression','performance'):rows.append((path.parent,report))
        except (OSError,ValueError):continue
    return sorted(rows,key=lambda pair:pair[1].get('utc',''),reverse=True)

def run(kind,output,cancel,notify=lambda *args:None):
    output=Path(output)
    if kind in ('foundation','reference','all'):
        return run_suite(FOUNDATION if kind=='foundation' else REFERENCE if kind=='reference' else available_modules(),output,cancel=cancel,notify=notify)
    if kind!='performance':raise ValueError('Unknown diagnostic run')
    output.mkdir(parents=True,exist_ok=False)
    path=output/'report.json';report=dict(kind='performance',version=VERSION,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),state='running',platform=platform.platform(),scope='Synthetic benchmark, not real game performance')
    save_report(path,report)
    try:
        notify('start','Measuring startup, storage, indexing, viewport and publishing (3 repetitions)')
        from rc_runtime import baseline_command
        state,code=run_process(baseline_command(ROOT,'--runs','3','--output',str(output/'baseline.json')),output/'performance.log',600,cancel)
        report.update(state=state,returncode=code)
        if (output/'baseline.json').is_file():report.update(baseline=json.loads((output/'baseline.json').read_text(encoding='utf-8')))
    except Exception as exc:report.update(state='error',error=str(exc));raise
    finally:save_report(path,report)
    return report

def comparison_key(report):
    b=report.get('baseline',{})
    if report.get('state')!='passed' or not b.get('comparison_profile') or b.get('callback_errors'):return None
    return (b['comparison_profile'],b.get('benchmark_schema'),b.get('python'),b.get('platform'),b.get('software_mode'),tuple(b.get('renderers',[])),b.get('runs'))

def compare(report,older):
    key=comparison_key(report)
    if key is None or key!=comparison_key(older):return {}
    current=report['baseline']['measurements_ms'];previous=older['baseline']['measurements_ms']
    return {name:round((row['median']/previous[name]['median']-1)*100,1) for name,row in current.items() if name in previous and previous[name]['median']>0}

def export_run(source,destination):
    source=Path(source);destination=Path(destination)
    files=[p for p in source.iterdir() if p.is_file() and not p.is_symlink() and (p.name in ('report.json','baseline.json') or p.suffix=='.log')]
    if not any(p.name=='report.json' for p in files):raise ValueError('No report is available.')
    with zipfile.ZipFile(destination,'x',zipfile.ZIP_DEFLATED) as bundle:
        for p in sorted(files):bundle.write(p,p.name)
