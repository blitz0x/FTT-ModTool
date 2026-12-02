"""Typed, source-derived variable sockets for the structured gameplay graph.
Connections bind persistent locals; they are not a second execution engine.
"""
from dataclasses import dataclass
import re

NUM=('short','long','float')
COLORS={'Number':'#73b7ef','Text':'#db9ad9','Array':'#e5c079'}
OUTPUTS={
 'Set numeric variable':('Variable','Number'),
 'Read player stat (NVF)':('Variable','Number'),
 'Read gameplay seconds (NVF)':('Variable','Number'),
 'Read player level (NVF)':('Variable','Number'),
 'Read player health fraction (NVF)':('Variable','Number'),
 'Check equipped item (NVF)':('Variable','Number'),
 'Read array size (NVF)':('Variable','Number'),
 'Read text length (NVF)':('Variable','Number'),
 'Set text variable (NVF)':('Text variable','Text'),
 'Create integer array (NVF)':('Array variable','Array'),
}
from ftt.gameplay.visual_gameplay import READ_FORMS
OUTPUTS.update({name:('Variable','Number') for name in READ_FORMS})
INPUTS={
 'Set numeric variable':(('Value / expression','Number','Value'),),
 'If variable matches':(('Variable','Number','Variable'),('Value / expression','Number','Compare to')),
 'If player has items':(), # inventory counts must remain literal in the current compiler
 'Read array size (NVF)':(('Array variable','Array','Array'),),
 'Read text length (NVF)':(('Text variable','Text','Text'),),
}

@dataclass(frozen=True)
class Socket:
    node:int
    field:str
    kind:str
    label:str
    value:str
    output:bool=False


def local_kind(decl,name):
    row=decl.get(name.casefold())
    return ('Number' if row[1] in NUM else 'Text' if row[1]=='string_var' else 'Array' if row[1]=='array_var' else None) if row else None


def sockets(lines,decl,indices):
    from ftt.gameplay.visual_gameplay import identify,FORMS,declarations,guard_name
    declared=declarations(decl);guard=guard_name(decl,'\n'.join(lines));result=[]
    from ftt.gameplay.gameplay_timers import detect
    t=detect(decl,'\n'.join(lines));protected={n.casefold() for n in t.names} if t else {(guard or '').casefold()}
    for i in indices:
        form,args=identify(lines[i].split(';',1)[0])
        if not form:continue
        fields=dict(zip(FORMS[form][0],args));out=OUTPUTS.get(form)
        if out:
            field,kind=out;value=fields[field]
            if local_kind(declared,value)==kind and value.casefold() not in protected:result.append(Socket(i,field,kind,'Result',value,True))
        for field,kind,label in INPUTS.get(form,()):
            value=fields[field]
            # A wire is an exact local binding, not an arbitrary expression replacement.
            # Permit literal inputs and named locals, but do not expose complex expressions.
            if value.casefold() in protected:continue
            if kind=='Number' and not re.fullmatch(r'(?:[A-Za-z][A-Za-z0-9_]*|-?\d+(?:\.\d+)?)',value):continue
            result.append(Socket(i,field,kind,label,value))
    return result


def reaching(lines,edges,ports):
    """Forward may-reaching definitions. None means inherited/unknown value.
    Unknown source statements invalidate certainty; branch merges preserve ambiguity.
    """
    from ftt.gameplay.visual_gameplay import identify,token
    names={p.value.casefold() for p in ports if p.output};initial={n:{None} for n in names}
    writes={p.node:p.value.casefold() for p in ports if p.output};incoming={};after={'start':initial};before={}
    for e in edges:incoming.setdefault(e.target,[]).append(e.source)
    for i in sorted(k for k in incoming if isinstance(k,int)):
        parents=[after[p] for p in incoming[i] if p in after]
        if not parents:continue
        state={n:set().union(*(p[n] for p in parents)) for n in names};before[i]=state
        state={n:set(v) for n,v in state.items()}
        form,_=identify(lines[i].split(';',1)[0]);t=token(lines[i])
        if not form and t not in ('','else','elseif','endif'):state={n:{None} for n in names}
        if i in writes:state[writes[i]]={i}
        after[i]=state
    return before


def links(lines,edges,ports):
    before=reaching(lines,edges,ports);outputs={(p.node,p.value.casefold(),p.kind):p for p in ports if p.output};result=[]
    for p in ports:
        if p.output:continue
        ids=before.get(p.node,{}).get(p.value.casefold(),set())
        if len(ids)==1:
            src=outputs.get((next(iter(ids)),p.value.casefold(),p.kind))
            if src:result.append((src,p))
    return result


def connect(lines,decl,edges,ports,source,target):
    from ftt.gameplay.visual_gameplay import identify,FORMS,make_line
    if source not in ports or target not in ports or not source.output or target.output:raise ValueError('Connect a result socket to an input socket.')
    if source.kind!=target.kind:raise ValueError(f'Cannot connect {source.kind} to {target.kind}.')
    defs=reaching(lines,edges,ports).get(target.node,{}).get(source.value.casefold(),set())
    if defs!={source.node}:raise ValueError('The result must be written by this node on every execution path before the input. Reorder nodes or use the same branch.')
    form,args=identify(lines[target.node].split(';',1)[0]);fields=FORMS[form][0];args[fields.index(target.field)]=source.value
    old=lines[target.node];indent=old[:len(old)-len(old.lstrip())];comment=';'+old.split(';',1)[1] if ';' in old else ''
    result=list(lines);result[target.node]=indent+make_line(form,args)+(' '+comment if comment else '')
    return result


def example():
    from ftt.gameplay.visual_gameplay import once
    return once('long PlayerLevel\nlong ReadLevel\nstring_var SourceMarker', 'Let PlayerLevel := Player.GetLevel\nSet ReadLevel to PlayerLevel\nIf ReadLevel > 0\n    Player.AddItem Caps001 223\nEndIf')
