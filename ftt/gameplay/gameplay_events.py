"""Managed condition transitions over the existing compiled GameMode backend.
An initially true predicate counts as activation; a repeating trigger rearms on
an observed false sample. No engine callbacks or private bytecode are assumed.
"""
from dataclasses import dataclass
import re

ID=r'[A-Za-z][A-Za-z0-9_]*'
KINDS=('Inventory threshold reached','Player enters interior','Quest stage reached','Player combat state','Player equips item','Player level reached','Character creation finished')

@dataclass(frozen=True)
class Event:
    kind:str
    target:str
    amount:int
    recurring:bool
    flag:str
    start:int
    tail:int
    @property
    def mode(self):return 'event'
    @property
    def names(self):return (self.flag,)
    @property
    def label(self):
        labels={KINDS[0]:f'Inventory: {self.target} ≥ {self.amount}',KINDS[1]:f'Enter {self.target}',KINDS[2]:f'Quest {self.target}: stage {self.amount}',KINDS[3]:'Player in combat / hunted' if self.amount else 'Player out of combat',KINDS[4]:f'Equipped: {self.target}',KINDS[5]:f'Player level ≥ {self.amount}',KINDS[6]:'Doc Mitchell character creation completed'}
        return labels[self.kind]+(' (on each transition)' if self.recurring else ' (once)')


def predicate(kind,target,amount):
    if kind not in KINDS or not re.fullmatch(ID,target):raise ValueError('Select a valid trigger target.')
    if type(amount) is not int:raise ValueError('Use a whole number.')
    if kind==KINDS[6]:
        if target.casefold()!='vcg01' or amount!=1:raise ValueError('Invalid character creation trigger.')
        return 'GetQuestCompleted VCG01 == 1'
    if kind==KINDS[0]:
        if not 1<=amount<=2147483647:raise ValueError('Inventory threshold must be 1–2147483647.')
        return f'Player.GetItemCount {target} >= {amount}'
    if kind==KINDS[1]:
        if amount!=1:raise ValueError('Invalid interior trigger.')
        return f'Player.GetInCell {target} == 1'
    if kind==KINDS[3]:
        if target!='Player' or amount not in (0,1):raise ValueError('Choose in combat or out of combat.')
        return f'Player.IsInCombat == {amount}'
    if kind==KINDS[4]:
        if amount!=1:raise ValueError('Invalid equipment trigger.')
        return f'Player.GetEquipped {target} == 1'
    if kind==KINDS[5]:
        if target!='Player' or not 1<=amount<=32767:raise ValueError('Player level must be 1–32767.')
        return f'Player.GetLevel >= {amount}'
    if not 0<=amount<=32767:raise ValueError('Quest stage must be 0–32767.')
    return f'GetStage {target} == {amount}'


def detect(decl,body):
    from ftt.gameplay.visual_gameplay import declarations,block_end,token
    rows=body.splitlines()
    if len(rows)<5:return None
    def plain(s):return re.sub(r'\s+',' ',s.strip().replace('(','').replace(')',''))
    kinds=[r'If Player\.GetItemCount ('+ID+r') >= (\d+)',r'If Player\.GetInCell ('+ID+r') == (1)',r'If GetStage ('+ID+r') == (\d+)',r'If (Player)\.IsInCombat == ([01])',r'If Player\.GetEquipped ('+ID+r') == (1)',r'If (Player)\.GetLevel >= (\d+)',r'If GetQuestCompleted (VCG01) == (1)']
    for kind,pattern in zip(KINDS,kinds):
        m=re.fullmatch(pattern,plain(rows[0]),re.I)
        if m:break
    else:return None
    target,amount=m[1],int(m[2])
    if kind in (KINDS[3],KINDS[5]):target='Player'
    try:predicate(kind,target,amount)
    except ValueError:return None
    m=re.fullmatch(r'If (FTT_EventLatch\d*) == 0',plain(rows[1]),re.I)
    if not m:return None
    flag=m[1];slot=declarations(decl).get(flag.casefold())
    if not slot or slot[1]!='short' or plain(rows[2]).casefold()!=f'Set {flag} to 1'.casefold():return None
    try:
        if block_end(rows,0)!=len(rows)-1:return None
        inner=block_end(rows,1)
    except ValueError:return None
    tail=rows[inner:]
    norm=[plain(x).casefold() for x in tail]
    recurring=norm==['endif','else',f'set {flag.casefold()} to 0','endif']
    if not recurring and norm!=['endif','endif']:return None
    depth=0
    for row in rows[1:inner+1]:
        t=token(row)
        if t in ('else','elseif') and depth==1:return None
        depth+=(t=='if')-(t=='endif')
    return Event(kind,target,amount,recurring,slot[0],3,len(tail))


def unwrap(decl,body):
    t=detect(decl,body)
    if not t:return decl,body
    return decl,'\n'.join(x[8:] if x.startswith(' '*8) else x for x in body.splitlines()[t.start:-t.tail])


def wrap(decl,body,kind,target,amount,recurring=False):
    from ftt.gameplay.visual_gameplay import declarations,add_declaration,repeat
    from ftt.gameplay.gameplay_timers import unwrap as unwrap_timer
    condition=predicate(kind,target,amount)
    if type(recurring) is not bool:raise ValueError('Invalid recurrence mode.')
    old=detect(decl,body)
    if old and (old.kind,old.target.casefold(),old.amount,old.recurring)==(kind,target.casefold(),amount,recurring):return decl,body
    decl,body=unwrap(decl,body);decl,body=unwrap_timer(decl,body);decl,body=repeat(decl,body)
    flag='FTT_EventLatch';i=2
    while flag.casefold() in declarations(decl):flag='FTT_EventLatch'+str(i);i+=1
    decl=add_declaration(decl,'short',flag)
    rows=['If '+condition,f'    If {flag} == 0',f'        Set {flag} to 1']
    rows.extend('        '+x if x.strip() else x for x in body.splitlines())
    rows.append('    EndIf')
    if recurring:rows.extend(['Else',f'    Set {flag} to 0'])
    rows.append('EndIf')
    return decl,'\n'.join(rows)
