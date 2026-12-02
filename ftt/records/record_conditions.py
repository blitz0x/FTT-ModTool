"""Typed FNV CTDA codec; shared across record contexts. Unknown layouts are opaque.
Rows: [function, parameter, operator, comparison, run-on, or-next].
References use the universal record identity syntax. Player is the fixed 00000014 reference.
"""
import math,struct,re
from dataclasses import dataclass
from core import P
from ftt.narrative.dialogue_conditions import OPS
from ftt.records.record_lists import ITEM_TYPES

@dataclass(frozen=True)
class Function:
    name:str
    types:tuple=()
    actor_value:bool=False

FUNCTIONS={14:Function('Actor value',actor_value=True),277:Function('Base actor value',actor_value=True),495:Function('Permanent actor value',actor_value=True),47:Function('Inventory item count',tuple(t for t in ITEM_TYPES if t not in ('LVLI','CCRD','LIGH','MSTT','STAT'))+('FLST',)),56:Function('Quest running',('QUST',)),58:Function('Quest stage',('QUST',)),546:Function('Quest completed',('QUST',)),71:Function('Faction membership',('FACT',)),73:Function('Faction rank',('FACT',)),74:Function('Global value',('GLOB',)),80:Function('Level'),18:Function('Time of day'),77:Function('Random percent'),289:Function('In combat'),286:Function('Sneaking'),431:Function('Health percentage'),449:Function('Has perk',('PERK',)),214:Function('Has effect',('MGEF',)),586:Function('Hardcore mode')}
# No global-comparison flag, arbitrary reference or unknown function is synthesized.
RUNS={'Subject':(0,0),'Target':(1,0),'Player':(2,0x14)}
TOKEN=re.compile(r'(?:[0-9a-fA-F]{8}|[^:/\\]+\.(?:esm|esp):[0-9a-fA-F]{6}|project:[0-9a-fA-F]{6})',re.I)

def validate(rows):
    if not isinstance(rows,list) or len(rows)>256:raise ValueError('Conditions: maximum 256 checks.')
    for r in rows:
        if not isinstance(r,list) or len(r)!=6:raise ValueError('Invalid condition row.')
        fn,param,op,value,run,join=r
        if type(fn)!=int or fn not in FUNCTIONS or not isinstance(op,str) or op not in OPS or not isinstance(run,str) or run not in RUNS or type(join)!=bool:raise ValueError('Unsupported condition function, operator or subject.')
        if type(value) not in (int,float) or not -3.4028234e38<=value<=3.4028234e38:raise ValueError('Comparison must be a finite float32.')
        f=FUNCTIONS[fn]
        if f.types:
            if not isinstance(param,str) or not TOKEN.fullmatch(param):raise ValueError('Choose a compatible condition record.')
        elif f.actor_value:
            if type(param)!=int or not 0<=param<=76:raise ValueError('Choose an actor value.')
        elif param is not None:raise ValueError('This condition has no parameter.')
    if rows and rows[-1][-1]:raise ValueError('The final condition cannot join to a missing next condition.')
    return rows

def decode(blobs):
    rows=[]
    for b in blobs:
        if len(b)!=28 or b[1:4]!=b'\0'*3:raise ValueError('Unsupported CTDA layout.')
        flag,v,fn,p1,p2,run,ref=struct.unpack('<B3xfIIIII',b)
        f=FUNCTIONS.get(fn);op=next((k for k,v in OPS.items() if v==flag&0xe0),None);subject=next((k for k,v in RUNS.items() if v==(run,ref)),None)
        if not f or op is None or subject is None or flag&0x1e or p2 or (not f.types and not f.actor_value and p1):raise ValueError('Unsupported CTDA function, flags or target.')
        rows.append([fn,f'{p1:08X}' if f.types else p1 if f.actor_value else None,op,v,subject,bool(flag&1)])
    return validate(rows)

def resolve_rows(index,source,rows,locals):
    from ftt.records.record_lists import resolve
    return [[fn,resolve(index,source,FUNCTIONS[fn],p,locals) if FUNCTIONS[fn].types else p,op,v,run,join] for fn,p,op,v,run,join in validate(rows)]

def identities(rows):
    return [p for fn,p,*_ in rows if FUNCTIONS[fn].types]

def encode(rows,slots):
    out=[]
    for fn,p,op,v,run,join in rows:
        f=FUNCTIONS[fn];param=slots[p[0]]<<24|p[1] if f.types else p if f.actor_value else 0
        on,ref=RUNS[run];out.append(('CTDA',P('<B3xfIIIII',OPS[op]|int(join),v,fn,param,0,on,ref)))
    return out

def offsets(b):
    # Decode a single row independently; OR may legitimately link to the next row.
    try:
        row=decode([bytes([b[0]&~1])+b[1:]])[0]
    except (ValueError,IndexError):return None
    f=FUNCTIONS[row[0]]
    return [(12,f.types)] if f.types else []

def recipe_rows(parts):
    pos=[i for i,(k,b) in enumerate(parts) if k=='CTDA']
    data=[i for i,(k,b) in enumerate(parts) if k=='DATA']
    if len(data)!=1 or (pos and (pos!=list(range(pos[0],pos[-1]+1)) or pos[-1]+1!=data[0])):raise ValueError('Unsupported recipe condition placement.')
    return decode([parts[i][1] for i in pos])

def effect_groups(parts):
    pos=[i for i,(k,b) in enumerate(parts) if k in ('EFID','EFIT','CTDA')]
    if not pos or pos!=list(range(pos[0],pos[-1]+1)):raise ValueError('Unsupported effect layout.')
    i=pos[0];end=pos[-1]+1;groups=[]
    while i<end:
        if i+1>=end or parts[i][0]!='EFID' or len(parts[i][1])!=4 or parts[i+1][0]!='EFIT' or len(parts[i+1][1])!=20:raise ValueError('Unsupported effect pair.')
        a=parts[i][1];b=parts[i+1][1];i+=2;checks=[]
        while i<end and parts[i][0]=='CTDA':checks.append(parts[i][1]);i+=1
        groups.append((a,b,decode(checks)))
    return groups


def package_anchor(parts):
    # Conditions occupy a single block after schedule/target and before idle data.
    anchors=[i for i,(k,b) in enumerate(parts) if k=='IDLF' and len(b)==1]
    schedules=[i for i,(k,b) in enumerate(parts) if k=='PSDT' and len(b)==8]
    if len(anchors)!=1 or len(schedules)!=1 or schedules[0]>=anchors[0]:raise ValueError('Unsupported package condition placement.')
    a=anchors[0];start=schedules[0]+1
    if start<a and parts[start][0]=='PTDT':start+=1
    if any(k!='CTDA' for k,b in parts[start:a]) or any(k=='CTDA' for k,b in parts[:start]+parts[a:]):raise ValueError('Unsupported package condition placement.')
    return start,a

def package_rows(parts):
    start,end=package_anchor(parts)
    return decode([b for k,b in parts[start:end]])
