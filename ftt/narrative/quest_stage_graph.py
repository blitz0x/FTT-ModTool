"""Stage graph over native quest records, not a parallel quest representation."""
from dataclasses import dataclass
from copy import copy, deepcopy
from narrative import allocate, validate
from records import textbytes

@dataclass(frozen=True)
class Edge:
    source: int | None
    target: int
    kind: str
    label: str
    owner: str


def exact_stage(expr, key):
    """Only infer an equality that must hold; OR and negative tests are unknown."""
    if not isinstance(expr, list) or len(expr)!=4 or expr[0]!='binary':return None
    op,a,b=expr[1:]
    if op=='&&':
        x,y=exact_stage(a,key),exact_stage(b,key)
        return x if y is None or x==y else y if x is None else None
    if op=='==':
        for lhs,rhs in ((a,b),(b,a)):
            if lhs==['query','GetStage',key,[]] and isinstance(rhs,list) and len(rhs)==2 and rhs[0]=='number' and str(rhs[1]).isdigit():return int(rhs[1])
    return None


def scan(rows,key,source,kind,label,owner):
    # Track positive guard contexts. Else branches do not inherit the positive guard.
    stack=[];result=[];changed=False
    for row in rows:
        k=row.get('kind')
        if k=='If':stack.append(exact_stage(row.get('expr'),key))
        elif k in ('Else','ElseIf') and stack:stack[-1]=exact_stage(row.get('expr'),key) if k=='ElseIf' else None
        elif k=='EndIf' and stack:stack.pop()
        elif k=='Set stage' and row.get('quest')==key:
            known={x for x in [source,*stack] if x is not None}
            result.append(Edge(next(iter(known)) if len(known)==1 and not changed else None,row['index'],kind,label,owner))
            # A subsequent SetStage may run after an earlier stage change. A fresh
            # explicit GetStage guard in a separate top-level block can recover it.
            changed=True
        if k=='EndIf' and not stack and source is None:changed=False
    return result


def edges(s,key):
    q=s['quests'][key];out=[]
    for qk,quest in s['quests'].items():
        local=qk==key
        for t,d in quest.get('topics',{}).items():
            out.extend(scan(d.get('actions',[]),key,d.get('stage') if local else None,'Dialogue' if local else 'Other quest',d['name'],t if local else qk))
        for row in quest.get('stages',[]):
            out.extend(scan(row.get('actions',[]),key,row['index'] if local else None,'Stage action' if local else 'Other quest',f"Stage {row['index']} result",str(row['index']) if local else qk))
        out.extend(scan(quest.get('script',{}).get('actions',[]),key,None,'Quest script' if local else 'Other quest',quest['name'],qk))
    for group in ('npcs','object_events'):
        for n,d in s.get(group,{}).items():
            for event,rows in d.get('events',{}).items():out.extend(scan(rows,key,None,'Event',f"{d.get('name',n)} / {event}",n))
    return out


def nodes(q):
    return {0:dict(index=0,flag=0,text='Before acceptance'),**{r['index']:r for r in q['stages']}}


def warnings(s,key):
    q=s['quests'][key];ns=nodes(q);es=edges(s,key);seen={0};changed=True
    while changed:
        before=len(seen);seen.update(e.target for e in es if e.source in seen);changed=len(seen)!=before
    out=[]
    if not q['start']:out.append('Quest is not start-enabled; an external start may be required.')
    if not any(r['flag'] for r in q['stages']):out.append('No completion or failure stage is defined.')
    if any(e.source is None for e in es):out.append('Some transitions have no provable source stage; inspect the unscoped transition list.')
    if any(e.target not in ns for e in es):out.append('A transition targets a missing stage.')
    for i,r in sorted(ns.items()):
        if i and i not in seen:out.append(f'Stage {i}: no known path from acceptance.')
        if not r['flag'] and not any(e.source==i for e in es):out.append(f'Stage {i}: no known outgoing transition.')
        if r['flag'] and any(e.source==i for e in es):out.append(f'Stage {i}: terminal stage has outgoing actions; review.')
    if any(sum(e.source==i for e in es)>1 for i in ns):out.append('Alternative routes: review skipped objectives and path-specific rewards. Only explicit actions execute.')
    if any(e.source is not None and e.target<=e.source for e in es):out.append('Backward or repeated stage changes detected; review engine stage semantics.')
    return out


def positions(s,key):
    ns=nodes(s['quests'][key]);es=edges(s,key);ranks={0:0}
    # Increasing edges only, so cyclic custom logic cannot hang layout.
    for i in sorted(ns):
        if i==0:continue
        parents=[ranks[e.source] for e in es if e.target==i and e.source in ranks and e.source<i]
        ranks[i]=max(parents)+1 if parents else 1
    counts={};out={}
    for i,rank in sorted(ranks.items(),key=lambda p:(p[1],p[0])):
        lane=counts.get(rank,0);counts[rank]=lane+1;out[i]=(35+rank*270,45+lane*150)
    return out


def validated(world,s):
    candidate=copy(world);candidate.narrative=s;validate(candidate)


def add_transition(world,s,key,source,target,speaker,choice,response,complete=True,show=True):
    """Create a real, guarded dialogue result; no implicit rewards or item actions."""
    draft=deepcopy(s);q=draft['quests'][key];ns=nodes(q)
    if source not in ns or target not in ns or target<=source or ns[source]['flag']:
        raise ValueError('Choose an active source and a higher destination stage.')
    if speaker not in draft['npcs']:raise ValueError('Choose a project NPC.')
    choice,response=choice.strip(),response.strip()
    if not choice or not response:raise ValueError('Enter player choice and NPC response.')
    textbytes(choice);textbytes(response)
    t=allocate(draft);obj={r['index'] for r in q['objectives']}
    eq=lambda fn,args,n:['binary','==',['query',fn,key,args],['number',str(n)]]
    act=lambda kind,index:dict(kind=kind,quest=key,index=index)
    rows=[dict(kind='If',expr=['binary','&&',eq('GetStage',[],source),eq('GetStageDone',[target],0)])]
    if complete and source in obj:rows.append(act('Complete objective',source))
    rows.append(act('Set stage',target))
    if show and target in obj and not ns[target]['flag']:rows.append(act('Show objective',target))
    rows.append(dict(kind='EndIf'))
    q['topics'][t]=dict(edid='FTT_StageLink_'+format(int(t),'06X'),name=choice,speaker=speaker,response=response,stage=source,goodbye=bool(ns[target]['flag']),once=False,top_level=True,actions=rows)
    validated(world,draft)
    return draft,t


def put_stage(world,s,key,index,text,flag,objective=None,adding=False):
    draft=deepcopy(s);q=draft['quests'][key];old=next((r for r in q['stages'] if r['index']==index),None)
    if type(index) is not int or not 1<=index<=32767 or flag not in (0,1,2):raise ValueError('Stage ID must be 1–32767; stage 0 is reserved in this editor.')
    if adding==(old is not None):raise ValueError('Stage ID already exists.' if adding else 'Stage no longer exists.')
    text=text.strip()
    if not text:raise ValueError('Enter stage journal text.')
    textbytes(text)
    if old is None:q['stages'].append(dict(index=index,text=text,flag=flag))
    else:old.update(text=text,flag=flag)
    if objective is not None and objective.strip():
        textbytes(objective.strip());row=next((r for r in q['objectives'] if r['index']==index),None)
        if row is None:q['objectives'].append(dict(index=index,text=objective.strip()))
        else:row['text']=objective.strip()
    validated(world,draft);return draft


def remove_stage(world,s,key,index):
    """Remove only an unused stage; never discard scripts or associated objectives."""
    draft=deepcopy(s);q=draft['quests'][key];row=next((r for r in q['stages'] if r['index']==index),None)
    if index==0 or row is None:raise ValueError('Choose an authored stage other than stage 0.')
    if row.get('actions') or any(e.source==index or e.target==index for e in edges(s,key)):
        raise ValueError('Stage has actions or transitions. Remove or edit those references first.')
    if any(o['index']==index for o in q['objectives']):raise ValueError('Stage has a matching objective. Manage that objective in the quest editor first.')
    q['stages'].remove(row);validated(world,draft);return draft
