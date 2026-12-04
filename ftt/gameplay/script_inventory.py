"""Native inventory script references; stable official master IDs, never load-order IDs."""
from core import string
from records import valid_name
from ftt.narrative.dialogue_conditions import official, ITEM_TYPES
from ftt.actors.npc_inventory import catalog

# Exclude lists: a rolled list is not a concrete delivery item.
TYPES=ITEM_TYPES-{'FLST'}
CAPS=0xF
PLAYER=0x14
from ftt.actors.npc_inventory import is_project,PROJECT_BASE

def project_options(w,types=TYPES):
    from ftt.records.record_usage import labels
    return {PROJECT_BASE+k[1]:(name,typ) for k,name,typ,_ in labels(w.record_registry) if k[0]=="project" and typ in types}

def project_entry(s,n):
    value=s.get("script_items",{}).get(str(n))
    if not isinstance(value,str) or ":" not in value:raise ValueError("Unregistered project script record")
    typ,ed=value.split(":",1);return typ,valid_name(ed)

def form_label(s,n,types):
    if not is_project(n):raise ValueError("Choose a project-created record")
    typ,ed=project_entry(s,n)
    if typ not in types:raise ValueError("Incompatible project script record type: "+typ)
    return ed

def resolve_form(s,name,types):
    hits=[int(k) for k in s.get("script_items",{}) if is_project(int(k)) and project_entry(s,int(k))[0] in types and project_entry(s,int(k))[1].casefold()==name.casefold()]
    if len(hits)!=1:raise ValueError("Unknown or ambiguous project record: "+name)
    return hits[0]

def register_project(s,n,w,types=TYPES):
    options=project_options(w,types)
    if n not in options:raise ValueError("Choose a compatible project record")
    ed,typ=options[n];s.setdefault("script_items",{})[str(n)]=typ+":"+valid_name(ed)
    if resolve_form(s,ed,types)!=n:raise ValueError("Ambiguous project record Editor ID")
    return n

def validate_project(w):
    s=__import__("narrative").state(w)
    if not w.narrative or not any(is_project(int(k)) for k in s.get("script_items",{})):return
    refs={n for n in all_used(s) if is_project(n)}
    if not refs:return
    opts=project_options(w,{"MESG","NOTE","PERK","SPEL","SOUN"}|TYPES)
    for n in refs:
        typ,ed=project_entry(s,n)
        if n not in opts or opts[n]!=(ed,typ):raise ValueError("Project script record missing, renamed or incompatible: "+ed+". Remove its script references before deleting or renaming it.")

def label(s,n):
    if isinstance(n,str):
        if n not in s.get("quest_items",{}):raise ValueError("Missing custom quest item")
        return valid_name(s["quest_items"][n]["edid"])
    if is_project(n):return form_label(s,n,TYPES)
    official(n)
    if n==PLAYER:raise ValueError('Player reference is not an item')
    name='Caps001' if n==CAPS else s.get('script_items',{}).get(str(n))
    if not isinstance(name,str):raise ValueError(f'Unregistered script item {n:08X}')
    return valid_name(name)

def resolve(s,name):
    ids={CAPS,*[int(k) for k in s.get('script_items',{})],*s.get("quest_items",{})}
    hits=[n for n in ids if (not is_project(n) or project_entry(s,n)[0] in TYPES) and label(s,n).casefold()==name.casefold()]
    if len(hits)!=1:raise ValueError('Unknown or ambiguous script item: '+name)
    return hits[0]

def register(s,n,m,w=None):
    if is_project(n):
        if w is None:raise ValueError("Project required for custom item")
        register_project(s,n,w)
        if resolve(s,label(s,n))!=n:raise ValueError("Ambiguous item Editor ID")
        return n
    if isinstance(n,str):label(s,n);return n
    official(n);r=catalog(m).get(n)
    if r is None or r.typ not in TYPES:raise ValueError('Choose a concrete item from loaded game data')
    ed=valid_name(string(r.fields().get('EDID',b'')))
    if n==CAPS and ed.casefold()!='caps001':raise ValueError('Unexpected caps record')
    s.setdefault('script_items',{})[str(n)]=ed
    if resolve(s,ed)!=n:raise ValueError('Ambiguous item Editor ID')
    return n

def check(s,n,m):
    from ftt.gameplay.alternate_start import OPENING_QUESTS
    for name,form in OPENING_QUESTS.items():
        if n!=form:continue
        r=getattr(m,"dialogue_quests",{}).get(n)
        if r is None or r.typ!="QUST" or string(r.fields().get("EDID",b"")).casefold()!=name.casefold():raise ValueError("Missing or changed original character-creation quest "+name)
        return
    ed=label(s,n);r=catalog(m).get(n)
    if r is None or r.typ not in TYPES or string(r.fields().get('EDID',b'')).casefold()!=ed.casefold():raise ValueError(f'Missing or changed script item {ed} [{n:08X}]')

def all_used(s):
    from ftt.narrative.quest_actions import compile_topic
    streams=[(d,None,False) for q in s['quests'].values() for d in q['topics'].values()]
    streams.extend((r,None,False) for q in s['quests'].values() for r in q['stages'] if r.get('actions'))
    streams.extend((q['script'],k,False) for k,q in s['quests'].items() if 'script' in q)
    streams.extend(({'actions':rows},None,True) for d in s['npcs'].values() for rows in d.get('events',{}).values())
    streams.extend(({'actions':rows},None,True) for d in s.get('object_events',{}).values() for rows in d['events'].values())
    return {n for topic,scope,attached in streams for n in compile_topic(topic,s,scope,attached=attached)[1].refs if type(n)==int and n!=PLAYER}


def used(s):
    return {n for n in all_used(s) if not is_project(n)}
