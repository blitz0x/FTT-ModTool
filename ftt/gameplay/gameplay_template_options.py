"""Template configuration is a pure transformation; the normal compiler validates the draft."""
from dataclasses import dataclass, replace
import re

@dataclass(frozen=True)
class Option:
    key:str
    label:str
    default:int
    minimum:int=1
    maximum:int=32767
    line:int|None=None

# Explicit source row mapping keeps numeric edits out of form IDs and managed guards.
# A row option replaces only its final integer, not arbitrary matching text.
ROWS={
 'starter':[(0,'Starting caps'),(1,'Experience')],
 'standard_read':[(1,'Cap threshold'),(2,'Experience')],
 'savings':[(0,'Experience')], 'level':[(0,'Bonus caps')],
 'combat':[(0,'Experience')], 'delay':[(0,'Delivery caps')],
 'branch':[(0,'Cap threshold'),(1,'Bonus caps'),(3,'Experience')],
 'stats':[(1,'Strength threshold'),(2,'High-strength XP'),(4,'Low-strength XP')],
 'carry':[(0,'Carry weight increase')], 'recovery':[(2,'Health restored')],
 'actor':[(0,'Minimum cap threshold'),(1,'Caps to give')],
 'actor_heal':[(1,'Health threshold'),(2,'Health restored')],
 'actor_training':[(0,'Guns threshold'),(1,'Guns increase')],
 'skip_tutorial':[(0,'Starting caps'),(1,'Vertical landing offset')], 'new_game_start':[(1,'Starting caps'),(2,'Vertical landing offset'),(3,'Total SPECIAL points')],
 'travel_level':[(0,'Vertical landing offset')], 'travel':[(0,'Vertical landing offset')],
 'exchange':[(1,'Experience')], 'resupply':[(0,'Caps per interval')],
 'combat_exit':[(0,'Experience per transition')],
}

def options(example):
    result=[]
    if example.mode in ('delay','timer'):
        result.append(Option('amount','Gameplay seconds',example.amount,1,86400))
    elif example.mode=='Inventory threshold reached':
        result.append(Option('amount','Caps required' if example.key!='exchange' else 'Caps to spend',example.amount,1,2147483647))
    elif example.mode=='Player level reached':
        result.append(Option('amount','Required level',example.amount))
    for i,label in ROWS.get(example.key,[]):
        value=int(re.search(r'(-?\d+)\s*$',example.action.splitlines()[i])[1])
        minimum=-32767 if 'offset' in label else 1
        result.append(Option('row'+str(i),label,value,7 if 'SPECIAL' in label else minimum,70 if 'SPECIAL' in label else 32767,i))
    return tuple(result)

def configure(example,values):
    opts=options(example); allowed={o.key for o in opts}
    if set(values)-allowed:raise ValueError('Unknown template option.')
    rows=example.action.splitlines();amount=example.amount
    for o in opts:
        raw=str(values.get(o.key,o.default)).strip()
        if not re.fullmatch(r'-?\d{1,10}',raw):raise ValueError(f'{o.label}: enter a whole number.')
        val=int(raw)
        if not o.minimum<=val<=o.maximum:raise ValueError(f'{o.label}: use {o.minimum}–{o.maximum}.')
        if o.line is None:amount=val
        else:rows[o.line]=re.sub(r'-?\d+\s*$',str(val),rows[o.line])
    # Spending and its trigger must always use the same quantity.
    if example.key=='exchange':rows[0]=f'Player.RemoveItem Caps001 {amount}'
    return replace(example,amount=amount,action='\n'.join(rows))

def trigger_label(e):
    if not e.start:return 'New Game startup quest • stop intro early, travel, SPECIAL, skills, traits, controls'
    if e.mode=='once':return 'Once per saved script state'
    if e.mode=='delay':return f'After {e.amount} gameplay seconds • once'
    if e.mode=='timer':return f'Every {e.amount} gameplay seconds • repeats'
    from ftt.gameplay.gameplay_events import Event
    return Event(e.mode,e.target,e.amount,e.recurring,'',0,0).label

def uses_source(e):
    return e.mode in ('delay','timer') or 'string_var' in e.decl or 'array_var' in e.decl

# Render the very same action rows / branch edges that will be wrapped on load.
def preview_model(e):
    from ftt.gameplay.gameplay_graph import flow,Edge
    from ftt.gameplay.visual_gameplay import identify,token
    if e.key=='new_game_start':
        from ftt.gameplay.alternate_start import phased_body
        _,caps,move,special=e.action.replace('{actor}','FTT_Npc_000000').splitlines()
        rows=phased_body('FTT_Granted',caps,move,special).splitlines()
    else:rows=e.action.replace('{actor}','FTT_Npc_000000').splitlines()
    indices,edges=flow(rows)
    nodes={'start':('trigger','WHEN',trigger_label(e)),'end':('end','END','Next gameplay pass')}
    for i in indices:
        t=token(rows[i]);form,args=identify(rows[i]);kind='condition' if t in ('if','elseif') else 'join' if t in ('else','endif') else 'action'
        title=form or {'else':'Alternative','endif':'Continue'}.get(t,'Script action')
        detail=' · '.join(args) if form else '' if kind=='join' else rows[i].strip()
        nodes[i]=(kind,title,detail.replace('FTT_Npc_000000','Chosen destination' if e.target_command=='MoveTo' else 'Chosen character'))
    # Else/EndIf are structural source markers, not player-facing mechanics.
    # Collapse them in the gallery preview while preserving every branch.
    joins={k for k,n in nodes.items() if n[0]=='join'}
    outgoing={edge.source:edge for edge in edges if edge.source in joins}
    result=[]
    for edge in edges:
        if edge.source in joins:continue
        target=edge.target;seen=set()
        while target in outgoing and target not in seen:
            seen.add(target);target=outgoing[target].target
        result.append(Edge(edge.source,target,edge.label))
    return {k:n for k,n in nodes.items() if k not in joins},result
