"""Typed project form calls, standard vanilla bytecode. No arbitrary FormIDs."""
import struct
from ftt.gameplay.script_inventory import resolve_form,form_label
# opcode, record type, player subject, query
CALLS={
    "ShowMessage":(0x1059,"MESG",False,False),
    "PlaySound":(0x1026,"SOUN",False,False),
    "AddNote":(0x117c,"NOTE",False,False),
    "RemoveNote":(0x117d,"NOTE",False,False),
    "GetHasNote":(0x117e,"NOTE",False,True),
    "Player.AddPerk":(0x1176,"PERK",True,False),
    "Player.RemovePerk":(0x11a8,"PERK",True,False),
    "Player.HasPerk":(0x11c1,"PERK",True,True),
    "Player.AddSpell":(0x101c,"SPEL",True,False),
    "Player.RemoveSpell":(0x101d,"SPEL",True,False),
}
LOOKUP={k.casefold():k for k in CALLS}
KIND="Project record action"
def match(head,query):
    cmd=LOOKUP.get(head.casefold())
    return cmd if cmd and CALLS[cmd][3]==query else None
def parse(cmd,arg,s):
    return resolve_form(s,arg,{CALLS[cmd][1]})
def source(cmd,n,s,query):
    if cmd not in CALLS or CALLS[cmd][3]!=query:raise ValueError("Unsupported project record call")
    ed=form_label(s,n,{CALLS[cmd][1]})
    if parse(cmd,ed,s)!=n:raise ValueError("Ambiguous project record")
    return cmd+" "+ed
def emit(row,c):
    if set(row)!={"kind","command","record"}:raise ValueError("Invalid project record action")
    cmd,n=row["command"],row["record"];line=source(cmd,n,c.s,False)
    op,typ,player,_=CALLS[cmd];prefix=c.ref(0x14) if player else None
    i=c.emit(op,struct.pack("<H",1)+c.ref(n))
    if prefix:c.prefixes[i]=struct.pack("<H",0x1c)+prefix[1:]
    return line
def expression(node,c):
    if len(node)!=3:raise ValueError("Invalid project record query")
    _,cmd,n=node;source(cmd,n,c.s,True);op,typ,player,_=CALLS[cmd]
    prefix=c.ref(0x14) if player else b"";body=struct.pack("<H",1)+c.ref(n)
    return b" "+prefix+b"X"+struct.pack("<HH",op,len(body))+body
