"""Static speaker eligibility for the FalloutNV base-game dialogue browser.

CTDA layout/function IDs: https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html
Unknown runtime state is not false; it also isn't evidence of a speaker assignment.
Only general-purpose dialogue pools or positively scoped dialogue are listed.
"""
from core import U,fields,string
from math import isfinite
from operator import eq,ne,gt,ge,lt,le

# Exact general-purpose quest names, not substring matches such as
# vDialogueSloanGeneric or vDialogueGreatKhansGeneric.
GENERAL_POOLS=frozenset(('generic','genericadult','genericadultcombat','genericchild','genericchildcombat','genericdialogue','generichuman','generichumans','genericcombat','generichumancombat','genericcustomvoicecombat','genericcustomvoice','genericgreetings','genericnpc','genericnpcdialogue','vdialoguegeneric','vdialoguegenericcombat','vdialoguegenerichuman','vdialoguegenericgreetings','vdialoguecombat','vdialoguecommon','vdialoguedefault'))
COMPARE={0:eq,0x20:ne,0x40:gt,0x60:ge,0x80:lt,0xa0:le}


def form(f,tag):
    b=f.get(tag,b'');return U('<I',b)[0] if len(b)==4 else None


def profile(npc,m,v):
    seed=getattr(m,'npc_records',{}).get(npc['base']);f=seed.fields() if seed else {};flags=f.get('ACBS',b'');clone=bool(npc.get('clone'));links=npc.get('record_links',{})
    # Cloning strips every source SNAM; original overrides retain SNAM unless
    # the user explicitly changes memberships. Never inherit a template's faction.
    ranks={}
    if clone or 'factions' in npc:
        ranks={r['faction']:r['rank'] for r in npc.get('factions',[]) if type(r['faction'])==int}
    elif seed:
        ranks={U('<I',b)[0]:U('<b',b,4)[0] for t,b in fields(seed.data()) if t=='SNAM' and len(b)==8 and U('<b',b,4)[0]>=0}
    cls=(npc.get('stats') or {}).get('class')
    return dict(actor=0 if clone else npc['base'],clone=clone,voice=v or None,
                race=0 if 'race' in links else form(f,'RNAM'),
                sex=U('<I',flags)[0]&1 if len(flags)>=4 else None,
                cls=0 if 'class' in links else cls if cls is not None else form(f,'CNAM'),
                ranks=ranks,known=seed is not None)


def signature(npc):
    """Only eligibility-affecting fields, so searches do not rebuild the catalogue."""
    return (bool(npc.get('clone')),npc['base'],npc.get('origin'),
            None if 'factions' not in npc else tuple(sorted((str(r['faction']),r['rank']) for r in npc['factions'])),
            (npc.get('stats') or {}).get('class'),tuple(k for k in ('race','class') if k in npc.get('record_links',{})))


def in_list(m,param,actual):
    # A GetIsVoiceType can name a form list. Unknown/missing list is not a match.
    if actual is None:return None
    lists=getattr(m,'dialogue_form_lists',{})
    if param not in lists:return None
    return int(actual in lists[param])


def test_condition(b,p,m):
    """Return (truth or None, positive actor-specific match, explicit audio scope)."""
    if len(b)!=28:return None,False,False
    flags,value,fn,param,_,run,_=U('<B3xfIIIII',b)
    # Target, explicit reference, global comparison, and unfamiliar flags may
    # refer to someone other than this speaker. Never evaluate them as subject.
    op=COMPARE.get(flags&0xe0)
    if run!=0 or flags&0x1e or op is None or not isfinite(value):return None,False,False
    actual=None;scope=False;audio=False
    if fn==72:actual=int(p['actor']==param);scope=bool(p['actor'] and actual)
    elif fn==136 and p['clone']:actual=0 # a newly placed actor cannot be a vanilla ACHR
    elif fn==64:actual=0 # all catalogue subjects are NPC_ records
    elif fn==68 and p['cls'] is not None:actual=int(p['cls']==param);scope=bool(actual)
    elif fn==69 and p['race'] is not None:actual=int(p['race']==param);scope=bool(actual)
    elif fn==70 and p['sex'] is not None:actual=int(p['sex']==param)
    elif fn==71 and p['known']:actual=int(param in p['ranks']);scope=bool(actual)
    elif fn==73 and p['known']:actual=p['ranks'].get(param,-1);scope=actual>=0
    elif fn==427:
        if param in getattr(m,'npc_voice_types',{}) and p['voice'] is not None:actual=int(p['voice']==param)
        else:actual=in_list(m,param,p['voice'])
        audio=bool(actual)
    elif fn==372 and p['actor'] is not None:
        actual=in_list(m,param,p['actor']);scope=bool(actual and p['actor'])
    if actual is None:return None,False,False
    result=op(actual,value)
    # A true negative (e.g. not NCR) does not establish assignment to a quest.
    positive=bool(result and scope and (fn==73 and not op(-1,value) or fn!=73 and not op(0,value)))
    return result,positive,bool(result and audio and not op(0,value))


def conditions(record,quest=False):
    if record is None:return
    for tag,b in fields(record.data()):
        # QUST may contain stage/objective CTDAs. Only the initial dialogue
        # conditions apply to every INFO, not those attached to a stage.
        if quest and tag in ('INDX','QOBJ'):break
        if tag=='CTDA':yield b


def evaluate(rows,p,m):
    """AND of OR groups, with three-valued truth and scope evidence."""
    scoped=False;audio=False;group=[]
    for b in rows:
        group.append(test_condition(b,p,m))
        if b and b[0]&1:continue
        if all(t is False for t,_,_ in group):return False,False,False
        # An OR with an unknown or unscoped passing alternative does not
        # prove the quest belongs to this character.
        possible=[(t,s,a) for t,s,a in group if t is not False]
        scoped|=all(t is True and s for t,s,_ in possible)
        audio|=all(t is True and a for t,_,a in possible)
        group=[]
    if group:return True,False,False # malformed trailing OR: no scope evidence
    return True,scoped,audio


def eligibility(r,m,p,quest_cache=None):
    f=r.fields();speaker=form(f,'ANAM') or 0
    if speaker and speaker!=p['actor']:return False,False
    qid=form(f,'QSTI');q=getattr(m,'dialogue_quests',{}).get(qid)
    if not q:return False,False
    if quest_cache is not None and qid in quest_cache:qok,qs,qa,general=quest_cache[qid]
    else:
        qok,qs,qa=evaluate(conditions(q,quest=True),p,m)
        general=string(q.fields().get('EDID',b'')).casefold() in GENERAL_POOLS
        if quest_cache is not None:quest_cache[qid]=(qok,qs,qa,general)
    if not qok:return False,False
    ok,scope,audio=evaluate(conditions(r),p,m)
    if not ok:return False,False
    return bool(general or speaker or qs or scope),bool(speaker or qa or audio)
