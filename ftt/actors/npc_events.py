"""Native event scripts for independent project NPCs.
Format: NVForever docs/spec-notes/scripts.md 1.2, 2.2; script-functions.md 3.3;
crates/fnv-script/data/encodings.json compiler.begin_params.
No inherited scripts, no external tools, no unverified event filters.
"""
import struct
from core import fid,z
from ftt.narrative.quest_actions import compile_topic

# (event code, has parameter count even for no filter)
EVENTS={'OnLoad':(0x15,False),'OnDeath':(0x0a,True),'OnHit':(0x08,True),'OnStartCombat':(0x19,True),'OnCombatEnd':(0x0c,False),'GameMode':(0,False)}
LABELS={'OnLoad':'When loaded','OnDeath':'When killed (any cause)','OnHit':'When hit','OnStartCombat':'When combat starts','OnCombatEnd':'When combat ends','GameMode':'While loaded (repeated)'}

def name(key):return 'FTT_ActorScript_'+format(int(key),'06X')

def compile_script(key,s):
    d=s['npcs'][key];script=d.get('events',{})
    if not d['clone']:raise ValueError('Event scripts can only be attached to independent project NPCs')
    slots=bool(d.get('companion_slots'))
    if not isinstance(script,dict) or (not script and not slots) or any(k not in EVENTS for k in script):raise ValueError('Invalid NPC event script')
    return compile_blocks(name(key),script,EVENTS,s,slots)

def compile_blocks(script_name,script,events,s,slots=False):
    if not isinstance(script,dict) or (not script and not slots) or any(k not in events for k in script):raise ValueError('Invalid event script')
    refs=[];code=bytearray(struct.pack('<HH',0x1d,0));src=['scn '+script_name]
    if slots:
        from ftt.actors.npc_companion import WHEEL_VARIABLES
        src.extend('short '+v for v in WHEEL_VARIABLES)
    if slots and not script:
        code+=struct.pack('<HHHIHH',0x10,6,0,4,0x11,0);src.extend(['Begin GameMode','End'])
    for event,rows in script.items():
        if not rows:raise ValueError('Empty NPC event: '+event)
        source,result=compile_topic({'actions':rows},s,refs=refs,attached=True)
        refs=list(result.refs);op,count=events[event];body=result.code+struct.pack('<HH',0x11,0)
        params=struct.pack('<H',0) if count else b''
        code+=struct.pack('<HHHI',0x10,6+len(params),op,len(body))+params+body
        src.extend(['Begin '+event,*['    '+line for line in source.splitlines()],'End'])
    if len(code)>65535:raise ValueError('NPC event script exceeds native size limit')
    return [('EDID',z(script_name)),('SCHR',struct.pack('<4sIIIHH',b'\0'*4,len(refs),len(code),len(WHEEL_VARIABLES) if slots else 0,0,1)),('SCDA',bytes(code)),('SCTX','\r\n'.join(src).encode('ascii')),*([p for i,v in enumerate(WHEEL_VARIABLES,1) for p in [('SLSD',struct.pack('<I12xB7x',i,1)),('SCVR',z(v))]] if slots else []),*[('SCRO',r) for r in refs]]

def parts(key,s,form):return [(t,fid(form(b)) if t=='SCRO' else b) for t,b in compile_script(key,s)]

def update(s,key,event,rows):
    from copy import deepcopy
    d=s['npcs'][key]
    if event not in EVENTS or not d['clone']:raise ValueError('Choose an independent NPC and supported event')
    old=d.get('events');events=deepcopy(old or {})
    if rows:events[event]=deepcopy(rows)
    else:events.pop(event,None)
    if events:d['events']=events
    else:d.pop('events',None)
    try:
        if events:
            compile_script(key,s)
            if 'event_script_id' not in d:
                from narrative import allocate
                d['event_script_id']=allocate(s)
    except Exception:
        if old is None:d.pop('events',None)
        else:d['events']=old
        raise
