"""Persistent gameplay-clock triggers, represented as ordinary validated source.
Managed prefix/suffix are recognized on reload, including compiler parentheses.
"""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Timer:
    mode: str
    seconds: int
    elapsed: str
    delta: str
    done: str|None
    start: int
    tail: int
    @property
    def names(self):return tuple(x for x in (self.elapsed,self.delta,self.done) if x)
    @property
    def label(self):return ('After ' if self.mode=='delay' else 'Every ')+str(self.seconds)+' gameplay seconds'+(' (once)' if self.mode=='delay' else '')


def detect(decl,body):
    from ftt.gameplay.visual_gameplay import declarations,block_end,token
    rows=body.splitlines();names=declarations(decl)
    if len(rows)<5:return None
    def compact(s):return re.sub(r'[\s()]','',s).casefold()
    done=None;offset=0
    m=re.fullmatch(r'if(ftt_timerdone\d*)==0',compact(rows[0]))
    if m:done=m[1];offset=1
    if len(rows)<5+offset*2:return None
    m=re.fullmatch(r'Let\s+(FTT_TimerDelta\d*)\s*:=\s*GetSecondsPassed',rows[offset].strip(),re.I)
    if not m:return None
    delta=m[1];m=re.fullmatch(r'set(ftt_timerelapsed\d*)to\1\+'+re.escape(delta.casefold()),compact(rows[offset+1]))
    if not m:return None
    elapsed=m[1];m=re.fullmatch(r'if'+re.escape(elapsed)+r'>=([0-9]+)',compact(rows[offset+2]))
    if not m or not 1<=int(m[1])<=86400:return None
    seconds=int(m[1]);reset=f'set{done}to1' if done else f'set{elapsed}to0'
    if compact(rows[offset+3])!=reset:return None
    if any(names.get(n.casefold(),('',None))[1]!=t for n,t in [(elapsed,'float'),(delta,'float')]+([(done,'short')] if done else [])):return None
    try:
        if block_end(rows,offset+2)!=len(rows)-1-offset or (done and block_end(rows,0)!=len(rows)-1):return None
    except ValueError:return None
    depth=0
    for line in rows[offset+2:len(rows)-offset]:
        t=token(line)
        if t in ('else','elseif') and depth==1:return None
        depth+=(t=='if')-(t=='endif')
    if done:
        # The outer flag must only enclose the clock and the threshold.
        if token(rows[-1])!='endif' or token(rows[-2])!='endif':return None
    return Timer('delay' if done else 'timer',seconds,names[elapsed][0],names[delta.casefold()][0],names[done][0] if done else None,offset+4,offset+1)


def unwrap(decl,body):
    t=detect(decl,body)
    if not t:return decl,body
    indent=8 if t.done else 4
    return decl,'\n'.join(x[indent:] if x.startswith(' '*indent) else x for x in body.splitlines()[t.start:-t.tail])


def wrap(decl,body,seconds,mode):
    from ftt.gameplay.visual_gameplay import declarations,add_declaration,source_mode,repeat
    if type(seconds) is not int or not 1<=seconds<=86400:raise ValueError('Interval must be 1–86400 whole gameplay seconds.')
    if mode not in ('timer','delay'):raise ValueError('Invalid timer mode.')
    old=detect(decl,body)
    if old and old.mode==mode and old.seconds==seconds:return decl,body
    from ftt.gameplay.gameplay_events import unwrap as unwrap_event
    decl,body=unwrap_event(decl,body);decl,body=unwrap(decl,body);decl,body=repeat(decl,body)
    def fresh(base,kind):
        nonlocal decl
        n=base;i=2
        while n.casefold() in declarations(decl):n=base+str(i);i+=1
        decl=add_declaration(decl,kind,n);return n
    # Reuse existing slots when changing an interval of the same type; keep old
    # locals for published saves. Changing type allocates a fresh clock/flag.
    if old and old.mode==mode:elapsed,delta,done=old.elapsed,old.delta,old.done
    else:elapsed=fresh('FTT_TimerElapsed','float');delta=fresh('FTT_TimerDelta','float');done=fresh('FTT_TimerDone','short') if mode=='delay' else None
    decl=source_mode(decl);p='    ' if done else '';q=p+'    '
    rows=([f'If {done} == 0'] if done else [])+[p+f'Let {delta} := GetSecondsPassed',p+f'Set {elapsed} to ({elapsed} + {delta})',p+f'If {elapsed} >= {seconds}',q+(f'Set {done} to 1' if done else f'Set {elapsed} to 0')]
    rows.extend(q+x if x.strip() else x for x in body.splitlines());rows.append(p+'EndIf')
    if done:rows.append('EndIf')
    return decl,'\n'.join(rows)
