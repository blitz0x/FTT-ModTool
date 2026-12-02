"""Conservative perk structure support. Rank indices are zero-based on disk.
Only pure ability-effect blocks are rewritten; entry-point/quest/script blocks stay opaque.
"""
import json,struct
from core import P
from ftt.records.record_conditions import decode

def split(parts):
    end=next((i for i,(k,b) in enumerate(parts) if k=='PRKE'),len(parts))
    prefix,tail=parts[:end],parts[end:]
    data=[i for i,(k,b) in enumerate(prefix) if k=='DATA']
    if len(data)!=1 or len(prefix[data[0]][1])!=5 or data[0]!=len(prefix)-1:raise ValueError('Unsupported perk header.')
    return prefix,tail

def requirements(parts):
    prefix,_=split(parts);pos=[i for i,(k,b) in enumerate(prefix) if k=='CTDA']
    if pos and pos!=list(range(pos[0],len(prefix)-1)):raise ValueError('Unsupported perk condition placement.')
    return decode([prefix[i][1] for i in pos])

def abilities(parts):
    prefix,tail=split(parts);rows=[]
    if len(tail)%3 or len(tail)//3>4096:raise ValueError('Complex perk effects are protected.')
    ranks=prefix[-1][1][2]
    for i in range(0,len(tail),3):
        (a,h),(b,d),(c,end)=tail[i:i+3]
        if (a,b,c)!=('PRKE','DATA','PRKF') or len(h)!=3 or h[0]!=1 or len(d)!=4 or end or h[1]>=ranks or not int.from_bytes(d,'little'):raise ValueError('Complex or malformed perk effects are protected.')
        rows.append([f'{int.from_bytes(d,"little"):08X}',h[1]+1,h[2]])
    return rows

def validate_ranks(parts,changes):
    if 'DATA.ranks' not in changes and 'abilities' not in changes:return
    prefix,tail=split(parts);count=prefix[-1][1][2]
    if 'abilities' in changes:
        rows=json.loads(changes['abilities'])
        if any(row[1]>count for row in rows):raise ValueError('Ability rank exceeds the perk rank count.')
    elif any(k=='PRKE' and (len(b)!=3 or b[1]>=count) for k,b in tail):raise ValueError('An existing effect would exceed the new rank count.')

def replace_abilities(parts,rows,slots):
    prefix,_=split(parts);out=list(prefix)
    for ident,(rank,priority) in rows:
        out.extend([('PRKE',bytes((1,rank-1,priority))),('DATA',P('<I',slots[ident[0]]<<24|ident[1])),('PRKF',b'')])
    return out
