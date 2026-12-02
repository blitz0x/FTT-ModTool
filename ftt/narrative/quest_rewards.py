"""Split the original wizard's exact completion pattern into a stage reward script.
Custom scripts are deliberately left alone. Stored project actions remain editable.
"""
from copy import deepcopy


def guided_finish(q, key):
    """Find the untouched wizard completion sequence, including zero-reward quests."""
    if not any(r['index']==100 and r['flag']==1 for r in q['stages']):return None
    # Only the wizard's own finish topic with an unmodified sequence is eligible.
    matches=[(t,d) for t,d in q['topics'].items() if d['edid']==q['edid']+'_Finish']
    if len(matches)!=1:return None
    t,d=matches[0];rows=d.get('actions',[])
    if len(rows)<4:return None
    guard=['binary','==',['query','GetStageDone',key,[100]],['number','0']]
    expr=rows[0].get('expr'); valid=expr==guard
    if len(rows)>4 and rows[3].get('kind')=='Take item':
        valid=expr==['binary','&&',guard,['binary','>=',['item_count',rows[3]['item']],['number',str(rows[3]['count'])]]]
    if not valid or rows[0].get('kind')!='If' or rows[-1]!={'kind':'EndIf'}:return None
    if rows[1].get('kind')!='Complete objective' or rows[1].get('quest')!=key or rows[2]!=dict(kind='Set stage',quest=key,index=100):return None
    rest=rows[3:-1]; take=[]
    if rest and rest[0].get('kind')=='Take item':take=rest[:1];rest=rest[1:]
    if any(r.get('kind') not in ('Award XP','Give item') for r in rest):return None
    return t,d,rows,take,rest

def plan(q,key,state=None):
    stages={};topics={}
    # Explicit stage scripts own their result; leave guided rewards in dialogue.
    if any(r.get('actions') for r in q.get('stages',[])):return stages,topics
    match=guided_finish(q,key)
    if match is None:return stages,topics
    t,d,rows,take,rest=match
    if not rest and not take:return stages,topics
    # Don't relocate rewards if another action advances this quest to stage 100.
    streams=[d2.get('actions',[]) for other,d2 in q['topics'].items() if other!=t]
    if state is not None:
        streams.extend(d2.get('actions',[]) for qk,q2 in state['quests'].items() if qk!=key for d2 in q2['topics'].values())
        streams.extend(q2.get('script',{}).get('actions',[]) for q2 in state['quests'].values())
        streams.extend(r.get('actions',[]) for q2 in state['quests'].values() for r in q2.get('stages',[]))
        streams.extend(rows for d2 in state['npcs'].values() for rows in d2.get('events',{}).values())
    if any(r.get('kind')=='Set stage' and r.get('quest')==key and r.get('index')==100 for rows2 in streams for r in rows2):return stages,topics
    # Stage script runs when the stage is reached; take delivery items before completion.
    if rest:stages[100]={'actions':deepcopy(rest)}
    topics[t]={**d,'actions':deepcopy([rows[0],*take,rows[1],rows[2],rows[-1]])}
    return stages,topics


def summary(q):
    from ftt.gameplay.script_inventory import CAPS
    rows=[r for d in q.get('topics',{}).values() for r in d.get('actions',[])];xp=sum(r.get('index',0) for r in rows if r.get('kind')=='Award XP');caps=sum(r.get('count',0) for r in rows if r.get('kind')=='Give item' and r.get('item')==CAPS)
    return f'Dialogue reward actions: {xp} XP / {caps} caps (sum across topics). Edit in Dialogue graph → Quest actions.' if xp or caps else 'No XP or caps reward configured in dialogue. Add rewards in Dialogue graph → Quest actions.'


def payment(q,key):
    match=guided_finish(q,key)
    if match is None:return None
    from ftt.gameplay.script_inventory import CAPS
    rest=match[-1]
    return (sum(r['index'] for r in rest if r['kind']=='Award XP'),sum(r['count'] for r in rest if r['kind']=='Give item' and r['item']==CAPS))


def configure_payment(q,key,xp,caps,s,master):
    from ftt.gameplay.script_inventory import CAPS,register
    if any(type(n) is not int or not 0<=n<=2147483647 for n in (xp,caps)):raise ValueError('XP and caps must be nonnegative integers up to 2147483647')
    match=guided_finish(q,key)
    if match is None:raise ValueError('Guided completion changed; edit reward actions in the dialogue graph.')
    t,d,rows,take,rewards=match
    rest=[r for r in rewards if r['kind']!='Award XP' and not (r['kind']=='Give item' and r['item']==CAPS)]
    if xp:rest.insert(0,dict(kind='Award XP',index=xp))
    if caps:
        register(s,CAPS,master);rest.insert(int(bool(xp)),dict(kind='Give item',item=CAPS,count=caps))
    d['actions']=[*rows[:3],*take,*rest,rows[-1]]
