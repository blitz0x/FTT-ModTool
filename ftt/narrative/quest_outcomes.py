"""Guided terminal quest outcomes using existing native stages and actions."""
from copy import deepcopy, copy
from records import textbytes
from ftt.narrative.quest_actions import compile_topic
from ftt.gameplay.script_inventory import register, CAPS


def configure(world, s, quest, active, journal, *, topic=None, death_npc=None,
              failed=False, objectives=(), xp=0, caps=0, rewards=(), master=None):
    """Validate a detached draft before changing the caller's narrative in place.

    Death rules only fire while the specified stage is current. Dialogue rules
    require an action-free leaf; existing scripts and voice data are preserved.
    """
    draft = deepcopy(s)
    q = draft['quests'][quest]
    if (topic is None) == (death_npc is None):
        raise ValueError('Choose either a dialogue ending or an NPC death trigger.')
    if type(active) is not int or active <= 0 or not any(r['index']==active and r['flag']==0 for r in q['stages']):
        raise ValueError('Choose an existing, active (non-terminal) quest stage.')
    if not journal.strip(): raise ValueError('Enter an outcome journal message.')
    textbytes(journal.strip())
    if any(type(n) is not int or not 0<=n<=2147483647 for n in (xp,caps)):
        raise ValueError('XP and caps must be nonnegative integers.')
    if failed and (xp or caps or rewards or objectives):
        raise ValueError('Failed outcomes do not grant rewards or complete objectives.')
    if len(rewards)>32: raise ValueError('Maximum 32 item rewards.')
    if len(set(objectives))!=len(objectives) or any(type(n) is not int or n not in {r['index'] for r in q['objectives']} for n in objectives):
        raise ValueError('Select valid, unique quest objectives.')
    if death_npc is not None:
        npc=draft['npcs'].get(death_npc,{})
        if not failed or not npc.get('clone') or not npc.get('placement') or npc.get('stats',{}).get('essential'):
            raise ValueError('Choose a placed, nonessential independent NPC for the death failure.')
        if npc.get('events',{}).get('OnDeath'):
            raise ValueError('This NPC already has death actions. Use its event editor to combine the rules without overwriting them.')
    else:
        d=q['topics'].get(topic)
        if not d or d.get('choices') or d.get('actions'):
            raise ValueError('Select a dialogue leaf with no existing actions. Add a linked choice for a new ending.')
        if d.get('stage') not in (None,active):
            raise ValueError('The selected dialogue requires a different quest stage.')
    highest=max(r['index'] for r in q['stages'])
    if highest>=32767:raise ValueError('No higher quest stage ID is available.')
    end=min(highest+10,32767)
    q['stages'].append(dict(index=end,flag=2 if failed else 1,text=journal.strip()))
    def act(kind,index):return dict(kind=kind,quest=quest,index=index)
    def eq(query,args,n):return ['binary','==',['query',query,quest,args],['number',str(n)]]
    guard=['binary','&&',eq('GetStage',[],active),eq('GetStageDone',[end],0)]
    rows=[dict(kind='If',expr=guard)]
    rows.extend(act('Complete objective',n) for n in objectives)
    rows.append(act('Set stage',end))
    if xp:rows.append(dict(kind='Award XP',index=xp))
    if caps:
        register(draft,CAPS,master,world);rows.append(dict(kind='Give item',item=CAPS,count=caps))
    combined={}
    for item,count in rewards:
        if type(count) is not int or not 1<=count<=2147483647:raise ValueError('Item quantities must be positive integers.')
        register(draft,item,master,world);combined[item]=combined.get(item,0)+count
        if combined[item]>2147483647:raise ValueError('Combined item quantity is too large.')
    for item,count in combined.items():rows.append(dict(kind='Give item',item=item,count=count))
    rows.append(dict(kind='EndIf'))
    if death_npc is not None:
        from ftt.actors.npc_events import update
        update(draft,death_npc,'OnDeath',rows)
    else:
        d.update(stage=active,goodbye=True,actions=rows)
        d.pop('compiled_actions',None)
        compile_topic(d,draft,scope=quest)
    from narrative import validate
    candidate=copy(world);candidate.narrative=draft;validate(candidate)
    s.clear();s.update(draft)
    return end
