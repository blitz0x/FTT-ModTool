"""Read-only native pack check and explicit load-order listing. CLI is optional.
See NVForever docs/cli-contract.md, fnv.pbr.check/1 and fnv.pbr.listing/1.
"""
import json
import os
from pathlib import Path
import tempfile
from nvforever_backend import Backend, parse_result
from mo2_resources import checked_path
from background_publish import PublishCancelled


def cli_path(prefs, launcher='', engine=''):
    configured=prefs.get('nvforever_cli')
    if configured:return configured if Path(configured).is_file() else None
    name='fnvtool.exe' if os.name=='nt' else 'fnvtool'
    for p in (launcher,engine):
        if p:
            sibling=Path(p).parent/name
            if sibling.is_file():return str(sibling)
    return None

class CancelAdapter:
    def __init__(self,control):self.control=control
    def is_set(self):return bool(self.control and self.control.cancelled)


def inspect(backend,w,master,cli,control=None,listing=False):
    # Never inspect an arbitrary user-supplied folder as the published project.
    data,mods=backend.prepare();folder,plugin=backend.target(w,mods)
    owner=backend.owner(folder,plugin,w)
    if not owner:raise ValueError('Publish the project first.')
    plugins=backend.plan(folder/plugin,data,master,folder,plugin,mods)
    if not any(p.lower().startswith('textures/pbr/') for p in owner.get('assets',{})):
        return {'status':'No published PBR maps.','ok':None,'log':None}
    if not cli:return {'status':'Native PBR validation skipped: configure fnvtool in Game & NVForever setup.','ok':None,'log':None}
    c=CancelAdapter(control);b=Backend();events=[]
    def emit(kind,text):events.append((kind,text))
    checks={};errors=[]
    commands=[('pbr check',[str(folder)],'fnv.pbr.check/1')]
    if listing:commands.append(('pbr list',['--data',str(backend.data),*plugins,'--mods',str(mods)],'fnv.pbr.listing/1'))
    for cmd,args,schema in commands:
        if control:control.stage('NVForever '+cmd+'…')
        try:
            h=b.probe(cli,cmd,c,emit)
            if h.code!=0 or h.stopped or h.truncated:raise ValueError('Local help unavailable.')
            r=b.execute(cli,cmd,args,c,emit,timeout=120)
            if c.is_set():raise PublishCancelled('Native PBR inspection cancelled.')
            doc,note=parse_result(r,schema)
            if doc is None:raise ValueError(note+((' '+r.stopped) if r.stopped else ''))
            if cmd=='pbr check' and (type(doc.get('ok')) is not bool or not isinstance(doc.get('totals'),dict) or not isinstance(doc.get('findings'),list)):
                raise ValueError('Unexpected PBR check fields.')
            if cmd=='pbr list' and (r.code!=0 or not isinstance(doc.get('sets'),list) or not isinstance(doc.get('mount'),dict)):
                raise ValueError('Material listing did not complete successfully.')
            checks[cmd]=(r.code,doc)
        except PublishCancelled:raise
        except Exception as e:errors.append(cmd+': '+str(e));emit('error',errors[-1]+'\n')
    if c.is_set():raise PublishCancelled('Native PBR inspection cancelled.')
    logs=checked_path(backend.home,'ftt-launch-logs');logs.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix='pbr-validation-',suffix='.log',dir=logs,delete=False,mode='w',encoding='utf-8') as f:
        log=f.name
        f.write('Read-only inspection of published mod: '+str(folder)+'\n')
        if listing:f.write('Listing uses the planned isolated mod roots and plugin order; custom engine INI archive/code page settings are not mirrored.\n')
        for kind,txt in events:f.write('['+kind+'] '+txt+'\n')
    ok=None;status='Native PBR check unavailable.';findings=[]
    if 'pbr check' in checks:
        code,doc=checks['pbr check'];ok=doc['ok'] and code==0;tot=doc['totals'];findings=doc['findings']
        gpu=tot.get('gpu_bytes_estimate');mem=f' • {gpu/1048576:.2f} MiB estimated GPU payload' if type(gpu) is int and gpu>=0 else ''
        status=f'Native PBR check: {"passed" if ok else "failed"} • {tot.get("errors","?")} errors, {tot.get("warnings","?")} warnings'+mem
    if 'pbr list' in checks:
        _,doc=checks['pbr list'];status+=f'\nNative listing: {len(doc["sets"])} sets in planned mount (see log for sources).'
    if errors:status+='\n'+'; '.join(errors)
    return {'status':status,'ok':ok,'log':log,'findings':findings}
