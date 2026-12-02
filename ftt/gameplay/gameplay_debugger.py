"""Read-only graph analysis and manually driven single-pass walkthrough.
No game functions execute here; conditions are explicit scenario decisions.
"""
from dataclasses import dataclass
import re
from collections import defaultdict

@dataclass(frozen=True)
class Issue:
    node: object
    title: str
    detail: str
    severity: str = 'warning'

# Non-idempotent operations, including calls with an explicit reference prefix.
_REPEAT = {'additem','removeitem','rewardxp','modactorvalue','forceactorvalue',
           'damageactorvalue','restoreactorvalue','moveto','activate','showmessage','playsound'}

def analyze(decl, body, attached=False):
    from ftt.gameplay.visual_gameplay import guard_name, token
    from ftt.gameplay.gameplay_events import detect as event
    from ftt.gameplay.gameplay_timers import detect as timer
    from ftt.gameplay.gameplay_graph import flow
    rows=body.splitlines(); trigger=None if attached else timer(decl,body) or event(decl,body)
    guard=None if attached else guard_name(decl,body)
    protection=(trigger.start,trigger.tail) if trigger else bool(guard)
    label='Native event invocation' if attached else trigger.label if trigger else 'Once per saved game' if guard else 'Repeated gameplay pass'
    issues=[]
    try:indices,edges=flow(rows,protection)
    except (ValueError,KeyError) as exc:
        return rows,[],[],label,[Issue('start','Broken control flow',str(exc),'error')]
    outgoing=defaultdict(list)
    for edge in edges:outgoing[edge.source].append(edge.target)
    reachable=set();todo=['start']
    while todo:
        k=todo.pop()
        if k in reachable:continue
        reachable.add(k);todo.extend(outgoing[k])
    if not any(token(rows[i]) not in ('','if','elseif','else','endif','return') for i in indices):
        issues.append(Issue('start','No action nodes','This pass has no gameplay action. Add an action if a visible effect is intended.','info'))
    frequent=not guard and not trigger and not attached
    for i in indices:
        t=token(rows[i]);cmd=t.rsplit('.',1)[-1]
        if i not in reachable and t not in ('','else','endif'):
            issues.append(Issue(i,'Unreachable node','No control-flow path reaches this line, for example after an unconditional Return.'))
        if i in reachable and cmd in _REPEAT and frequent:
            issues.append(Issue(i,'Possible repeated effect','This action can run on every eligible gameplay pass. A condition alone may stay true. Use a once, timer or transition trigger if repetition is not intended.'))
        if i in reachable and cmd=='moveto' and (attached or (trigger and (getattr(trigger,'recurring',False) or trigger.mode=='timer'))):
            issues.append(Issue(i,'Repeated travel','Every qualifying event may teleport the player again. Confirm that this is intentional.'))
        if i in reachable and (guard or trigger):
            names=trigger.names if trigger else (guard,)
            m=re.match(r'\s*(?:Set|Let)\s+(\w+)\s+(?:to\b|:=)',rows[i],re.I)
            if m and m[1].casefold() in {n.casefold() for n in names}:
                issues.append(Issue(i,'Trigger state changed','This node changes a managed guard or timer variable. It can defeat the configured trigger.'))
    return rows,indices,edges,label,issues

class Walkthrough:
    """One eligible invocation, not an interpreter or a runtime debugger."""
    def __init__(self,rows,edges):
        self.rows=rows;self.outgoing=defaultdict(list)
        for edge in edges:self.outgoing[edge.source].append(edge)
        self.reset()
    def reset(self):self.current='start';self.trace=[]
    @property
    def choices(self):return tuple(e.label for e in self.outgoing[self.current])
    def step(self,choice=None):
        if self.current=='end':return False
        edges=self.outgoing[self.current]
        if not edges:return False
        if len(edges)>1:
            if choice not in ('True','False'):return False
            edge=next((e for e in edges if e.label==choice),None)
            if edge is None:return False
        else:edge=edges[0]
        self.trace.append((self.current,edge.label));self.current=edge.target;return True
    def run(self):
        # Only follow deterministic edges, pause before every decision.
        for _ in range(len(self.rows)+2):
            if not self.step():break
