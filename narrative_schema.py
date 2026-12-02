"""Conservative authoring of existing FNV quests, topics and responses.
Reference: fopdoc FalloutNV Records QUST, DIAL and INFO.
Indexed text edits never change stage/response identity or embedded scripts.
"""
from core import fields, string, U


def register(schemas, Property, num):
    def flag(size,fmt,offset,key,label,mask,section):
        return Property('DATA.'+key,label,section,'Preserves all other record flags.','DATA',size,offset,fmt,mask=mask)
    schemas['QUST']=[num('DATA',8,1,'B','priority','Quest priority','Quest settings',0,255,'Higher priority affects dialogue selection.'),num('DATA',8,4,'f','delay','Quest script delay (seconds)','Quest settings',0,86400,'Interval for the attached quest script.'),*[flag(8,'B',0,k,l,m,'Quest settings') for k,l,m in [('startup','Start game enabled',1),('repeat_topics','Allow repeated conversation topics',4),('repeat_stages','Allow repeated stages',8)]]]
    schemas['DIAL']=[num('PNAM',4,0,'f','priority','Topic priority','Dialogue settings',0,100,'Dialogue topic priority.'),flag(2,'B',1,'rumors','Rumors',1,'Dialogue settings'),flag(2,'B',1,'top_level','Top-level topic',2,'Dialogue settings')]
    schemas['INFO']=[flag(4,'H',2,k,l,m,'Dialogue settings') for k,l,m in [('goodbye','Goodbye',1),('random','Random response',2),('say_once','Say once',4),('immediate','Run immediately',8),('refusal','Info refusal',16),('random_end','Random end',32),('daily','Say once a day',256),('darken','Always darken',512)]]


def slots(rec):
    out={};stage=None;objective=None;response=None;counts={}
    for i,(k,b) in enumerate(fields(rec.data())):
        if rec.typ=='QUST':
            if k=='INDX':stage=U('<h',b)[0] if len(b)==2 else None;objective=None
            if k=='QOBJ':objective=U('<i',b)[0] if len(b)==4 else None;stage=None
            label=f'Stage {stage} journal entry' if k=='CNAM' and stage is not None else f'Objective {objective} text' if k=='NNAM' and objective is not None else None
        elif rec.typ=='INFO':
            if k=='TRDT':response=b[12] if len(b)==24 else None
            label=f'Response {response} subtitle' if k=='NAM1' and response is not None else 'Player prompt' if k=='RNAM' else None
        else:continue
        if label and b.endswith(b'\0') and b'\0' not in b[:-1]:
            counts[k]=counts.get(k,0)+1;out[f'menu.{k}.{counts[k]}']=(label,string(b),i)
    return out


def condition_anchor(typ,parts):
    if typ=='QUST':
        heads=[i for i,(k,b) in enumerate(parts) if k=='DATA' and len(b)==8]
        if len(heads)!=1:raise ValueError('Unsupported quest header.')
        start=heads[0]+1;end=start
        while end<len(parts) and parts[end][0]=='CTDA':end+=1
        if end<len(parts) and parts[end][0] not in ('INDX','QOBJ'):raise ValueError('Unsupported quest condition placement.')
        return start,end
    if typ=='INFO':
        # Conditions follow response blocks and precede topic links / embedded scripts.
        tail=next((i for i,(k,b) in enumerate(parts) if k in ('TCLT','TCLF','TCFU','SCHR')),len(parts))
        if tail==len(parts):raise ValueError('Unsupported dialogue condition placement.')
        start=tail
        while start and parts[start-1][0]=='CTDA':start-=1
        if any(k=='CTDA' for k,b in parts[:start]+parts[tail:]):raise ValueError('Unsupported dialogue condition placement.')
        return start,tail
    raise ValueError('Unsupported narrative record.')


def condition_rows(typ,parts):
    from ftt.records.record_conditions import decode
    a,b=condition_anchor(typ,parts)
    return decode([v for k,v in parts[a:b]])
