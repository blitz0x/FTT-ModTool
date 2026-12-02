"""Project-owned, script-free activators only. Native object event records.
OnActivate = 0x02 with a parameter count (NVForever script-functions.md, encodings.json).
No original record overrides or inherited behavior replacement.
"""
from copy import deepcopy
from core import fid,string,fields,record,walk
from ftt.actors.npc_events import compile_blocks

EVENTS={'OnActivate':(0x02,True),'OnLoad':(0x15,False),'GameMode':(0,False)}
LABELS={'OnActivate':'When activated (any activator)','OnLoad':'When loaded','GameMode':'While loaded (repeated)'}

def name(sid):return 'FTT_ObjectScript_'+format(int(sid),'06X')

def eligible(item):
    if item.get('type')!='ACTI' or 'variant_token' in item:return False
    return all(t!='SCRI' or b==b'\0'*4 for t,b in fields(bytes.fromhex(item['raw'])))

def objects(w):
    from multiworld import worlds
    result={}
    for a in worlds(w).values():
        for k,item in a.custom_records.items():
            if eligible(item):result[k]=item
    return result

def label(item):
    d=dict(fields(bytes.fromhex(item['raw'])))
    return string(d.get('FULL',b'')) or string(d['EDID'])

def compile_script(d,s):
    return compile_blocks(name(d['id']),d['events'],EVENTS,s)

def update(s,key,event,rows):
    if event not in EVENTS:raise ValueError('Unsupported object event')
    old=deepcopy(s.get('object_events',{}));prior=s['next'];new=deepcopy(old)
    d=new.get(key)
    if d is None:
        if not rows:return
        from narrative import allocate
        d=new[key]={'id':allocate(s),'events':{}}
    if rows:d['events'][event]=deepcopy(rows)
    else:d['events'].pop(event,None)
    if not d['events']:new.pop(key,None)
    try:
        if key in new:compile_script(d,s)
    except Exception:
        s['next']=prior;raise
    if new:s['object_events']=new
    else:s.pop('object_events',None)

def validate(w,s,identity):
    entries=s.get('object_events',{})
    if not isinstance(entries,dict):raise ValueError('Invalid object scripts')
    if not entries:return
    available=objects(w)
    for k,d in entries.items():
        if k not in available:raise ValueError('Object script requires an independent, script-free custom activator: '+k)
        identity(d['id']);compile_script(d,s)

def emit(nodes,s,form,script_form,add,add_name,version):
    from multiworld_export import Group
    for key,d in s.get('object_events',{}).items():
        sid=d['id'];base=form(int(key)&0xffffff);target=None
        for group in nodes:
            if isinstance(group,Group) and group.kind==0 and group.label==b'ACTI':
                for i,raw in enumerate(group.children):
                    if isinstance(raw,Group):continue
                    r=next(walk(raw))
                    if r.id==base:target=(group,i,r);break
        if target is None:raise ValueError('Missing exported custom activator '+key)
        group,i,r=target;parts=list(fields(r.data()))
        if any(t=='SCRI' and b!=b'\0'*4 for t,b in parts):raise ValueError('Refusing to replace an inherited activator script')
        parts=[(t,b) for t,b in parts if t!='SCRI'];pos=next((i for i,(t,b) in enumerate(parts) if t in ('SNAM','VNAM','INAM','RNAM','WNAM','ANAM','FNAM')),len(parts));parts.insert(pos,('SCRI',fid(form(sid))))
        group.children[i]=record('ACTI',r.id,parts,r.flags,r.version)
        add_name({'edid':name(sid)})
        add('SCPT',[record('SCPT',form(sid),[(t,fid(script_form(b)) if t=='SCRO' else b) for t,b in compile_script(d,s)],0,version)])
