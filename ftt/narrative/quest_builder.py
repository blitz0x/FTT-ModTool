"""Generate editable project-native quest records from a guided authoring form."""
from copy import deepcopy,copy
from narrative import state,allocate,validate
from records import textbytes


def build(world, name, speaker, objective, offer, response, finish, thanks, xp=0, completion_speaker=None, death_target=None, *, item_mode=None, task_item=None, task_count=1, caps=0, reward_item=None, reward_count=1, master=None, rewards=(), custom_item_name=None, visit_target=None, markers=False, validate_result=True):
    s=deepcopy(state(world));name=name.strip();objective=objective.strip()
    for label,value in [('Quest name',name),('Objective',objective),('Offer',offer),('NPC response',response),('Completion choice',finish),('Completion response',thanks)]:
        if not value.strip():raise ValueError(label+' is required')
        textbytes(value)
    if speaker not in s['npcs'] or (completion_speaker is not None and completion_speaker not in s['npcs']):raise ValueError('Choose a project NPC for each conversation')
    if type(xp) is not int or not 0<=xp<=2147483647:raise ValueError('XP must be a nonnegative integer')
    from ftt.gameplay.script_inventory import register,CAPS
    if item_mode not in (None,'Collect items','Deliver supplied items') or sum(x is not None for x in (item_mode,death_target,visit_target))>1:raise ValueError('Choose one completion trigger')
    if type(caps) is not int or not 0<=caps<=2147483647:raise ValueError('Caps must be a nonnegative integer')
    if item_mode:
        if type(task_count) is not int or not 1<=task_count<=16777216:raise ValueError('Task quantity must be 1–16777216')
        if custom_item_name:
            if item_mode!='Deliver supplied items':raise ValueError('Custom items are currently supplied by delivery quests')
            from ftt.narrative.custom_quest_items import create
            task_item=create(s,custom_item_name,task_item,master)
        register(s,task_item,master)
    if reward_item is not None:
        if type(reward_count) is not int or not 1<=reward_count<=2147483647:raise ValueError('Reward quantity must be a positive integer')
        register(s,reward_item,master)
    if len(rewards)>32:raise ValueError('Maximum 32 extra rewards')
    for n,count in rewards:
        if type(count) is not int or not 1<=count<=2147483647:raise ValueError('Reward quantity must be a positive integer')
        register(s,n,master)
    if caps:register(s,CAPS,master)
    key=allocate(s);a=allocate(s);b=allocate(s);prefix='FTT_Quest_'+format(int(key),'06X')
    def act(kind,index=None):return dict(kind=kind,quest=key,index=index)
    def topic(id,text,npc,reply,stage,actions):return dict(edid=prefix+'_'+id,name=text.strip(),speaker=npc,response=reply.strip(),stage=stage,goodbye=False,once=False,top_level=True,actions=actions)
    # Start-game-enabled makes the offer available. The task itself is inactive until stage 10.
    # Completion is gated by stage 10 and a stage-done guard; no claim of item/kill verification.
    actions=[dict(kind='If',expr=['binary','==',['query','GetStageDone',key,[100]],['number','0']]),act('Complete objective',10),act('Set stage',100)]
    if xp:actions.append(dict(kind='Award XP',index=xp))
    if caps:actions.append(dict(kind='Give item',item=CAPS,count=caps))
    if reward_item is not None:actions.append(dict(kind='Give item',item=reward_item,count=reward_count))
    actions.extend(dict(kind='Give item',item=n,count=count) for n,count in rewards)
    actions.append(dict(kind='EndIf'))
    s['quests'][key]=dict(edid=prefix,name=name,priority=50,start=True,stages=[dict(index=10,flag=0,text=objective),dict(index=100,flag=1,text='Completed: '+objective if len(('Completed: '+objective).encode('cp1252'))<=512 else objective)],objectives=[dict(index=10,text=objective)],topics={a:topic('Offer',offer,speaker,response,0,[act('Set stage',10),act('Show objective',10)]),b:topic('Finish',finish,completion_speaker or speaker,thanks,10,actions)})
    if death_target is not None:
        target=s['npcs'].get(death_target,{})
        if not target.get('clone') or not target.get('placement') or death_target in (speaker,completion_speaker or speaker):raise ValueError('Choose a separate, placed independent target NPC.')
        if target.get('stats',{}).get('essential'):raise ValueError('An essential NPC cannot be a death objective.')
        if target.get('events',{}).get('OnDeath'):raise ValueError('Target already has a death event. Choose another target or author the event manually.')
        from ftt.narrative.quest_actions import parse_source
        from ftt.narrative.persistent_quests import update_script
        from ftt.actors.npc_events import update
        q=s['quests'][key];q['stages'].insert(1,dict(index=20,flag=0,text='Target defeated. Return to the contact.'))
        q['objectives'].append(dict(index=20,text='Return to '+s['npcs'][completion_speaker or speaker]['name']+'.'))
        q['topics'][b]['stage']=20
        q['topics'][b]['actions'][1]=act('Complete objective',20)
        update_script(s,key,'short TargetDead','')
        advance=f'SetObjectiveCompleted {prefix} 10 1\nSetStage {prefix} 20\nSetObjectiveDisplayed {prefix} 20 1'
        q['topics'][a]['actions']+=parse_source(f'If {prefix}.TargetDead == 1\n{advance}\nEndIf',s)
        update(s,death_target,'OnDeath',parse_source(f'Set {prefix}.TargetDead to 1\nIf GetStage {prefix} == 10\n{advance}\nEndIf',s))
    if item_mode:
        q=s['quests'][key];end=q['topics'][b];start=q['topics'][a]
        end['conditions']=[[dict(kind='Inventory item',ref=task_item,op='>=',value=task_count)]]
        end['actions'][0]['expr']=['binary','&&',end['actions'][0]['expr'],['binary','>=',['item_count',task_item],['number',str(task_count)]]]
        end['actions'].insert(3,dict(kind='Take item',item=task_item,count=task_count))
        if item_mode=='Deliver supplied items':
            start['actions']=[dict(kind='If',expr=['binary','==',['query','GetStageDone',key,[10]],['number','0']]),*start['actions'],dict(kind='Give item',item=task_item,count=task_count),dict(kind='EndIf')]
    q=s['quests'][key]
    if visit_target is not None:
        from ftt.narrative.quest_targets import register as register_cell,label
        from ftt.narrative.persistent_quests import update_script
        dest=register_cell(s,world,master,visit_target)
        q['stages'].insert(1,dict(index=20,flag=0,text='Destination visited. Return to the contact.'))
        q['objectives'].append(dict(index=20,text='Return to '+s['npcs'][completion_speaker or speaker]['name']+'.'))
        q['topics'][b]['stage']=20;q['topics'][b]['actions'][1]=act('Complete objective',20)
        update_script(s,key,'',f'If GetStage {prefix} == 10 && Player.GetInCell {label(s,dest)} == 1\nSetObjectiveCompleted {prefix} 10 1\nSetStage {prefix} 20\nSetObjectiveDisplayed {prefix} 20 1\nEndIf')
        if markers and visit_target[0]=='interior':q['objectives'][0]['targets']=[dest]
    if markers:
        from ftt.narrative.quest_targets import can_mark_npc
        recipient=completion_speaker or speaker
        target=death_target if death_target is not None else recipient
        if visit_target is None and can_mark_npc(s['npcs'][target]):q['objectives'][0]['targets']=[target]
        if len(q['objectives'])>1 and can_mark_npc(s['npcs'][recipient]):q['objectives'][1]['targets']=[recipient]
    if validate_result:
        candidate=copy(world);candidate.narrative=s;validate(candidate)
    return s,key
