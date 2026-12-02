"""Compile an ordered quest plan into the same native narrative records as the other editors."""
from copy import deepcopy, copy
from narrative import state, allocate, validate
from records import textbytes
from ftt.gameplay.script_inventory import register, CAPS

MODES=('Talk to NPC','Collect and hand over items','Deliver supplied items','Visit interior','Defeat NPC')
VISIT=MODES[3]
DEFEAT=MODES[4]
AUTOMATIC=(VISIT,DEFEAT)


def target_issue(npc, master=None):
    """Only existing supported persistent project-actor references are eligible."""
    p=npc.get('placement')
    if not npc.get('clone') or not p or p['world']<0:
        return 'Choose an independent NPC placed in a project-owned location.'
    stats=npc.get('stats')
    if stats is not None:
        if stats.get('essential') or stats.get('respawn'):
            return 'Target must be nonessential and non-respawning.'
    elif master is not None:
        from narrative import template_records
        from core import U
        r=template_records(master).get(npc['base'])
        if r is None:return 'Starting NPC record is unavailable.'
        flags=r.fields().get('ACBS',b'')
        if len(flags)!=24:return 'Starting NPC has unsupported actor flags.'
        if npc.get('origin')!='generic' and U('<I',flags)[0] & (2|8):return 'Target must be nonessential and non-respawning. Set its actor stats first.'
    if npc.get('companion'):return 'Choose a target who is not a companion.'
    return ''


def combat_plan_issue(steps, giver, npcs, master=None):
    defeated=set()
    contacts={step.get('npc') for step in steps if step.get('mode') not in AUTOMATIC}
    for i,step in enumerate(steps,1):
        npc=step.get('npc')
        if step.get('mode')==DEFEAT:
            issue=target_issue(npcs.get(npc,{}),master)
            if issue:return f'Task {i}: {issue}'
            if npc==giver:return f'Task {i}: the quest giver cannot be a defeat target.'
            if npc in defeated:return f'Task {i}: the same NPC cannot be defeated twice.'
            if npc in contacts:return f'Task {i}: a defeat target cannot also be a required conversation contact.'
            defeated.add(npc)
        elif step.get('mode')!=VISIT and npc in defeated:
            return f'Task {i}: this contact is defeated in an earlier task. Choose another NPC.'
    return ''


def build_sequence(world, name, giver, offer, response, steps, xp=100, caps=0, rewards=(), master=None, markers=True, *, validate_result=True):
    s=deepcopy(state(world))
    def text(value):
        value=value.strip()
        if not value:raise ValueError('Enter all quest and task dialogue fields.')
        textbytes(value);return value
    name,offer,response=map(text,(name,offer,response))
    if giver not in s['npcs']:raise ValueError('Choose a quest giver.')
    if not 1<=len(steps)<=9:raise ValueError('Add 1–9 ordered tasks.')
    if steps[-1].get('mode') in AUTOMATIC:raise ValueError('Add a final conversation or handover after automatic tasks so the quest has a completion contact.')
    issue=combat_plan_issue(steps,giver,s['npcs'],master)
    if issue:raise ValueError(issue)
    if any(type(n) is not int or not 0<=n<=2147483647 for n in (xp,caps)):raise ValueError('Rewards must be nonnegative integers.')
    if len(rewards)>32:raise ValueError('Maximum 32 item rewards.')
    reward_actions=[]
    if xp:reward_actions.append(dict(kind='Award XP',index=xp))
    if caps:register(s,CAPS,master);reward_actions.append(dict(kind='Give item',item=CAPS,count=caps))
    for n,count in rewards:
        if type(count) is not int or not 1<=count<=2147483647:raise ValueError('Invalid reward quantity.')
        register(s,n,master);reward_actions.append(dict(kind='Give item',item=n,count=count))
    k=allocate(s);prefix='FTT_Quest_'+format(int(k),'06X')
    q=s['quests'][k]=dict(edid=prefix,name=name,priority=50,start=True,stages=[],objectives=[],topics={})
    def act(kind,index):return dict(kind=kind,quest=k,index=index)
    def topic(suffix,npc,choice,reply,stage,actions,conditions=None):
        t=allocate(s);d=q['topics'][t]=dict(edid=prefix+'_'+suffix,name=text(choice),speaker=npc,response=text(reply),stage=stage,goodbye=False,once=False,top_level=True,actions=actions)
        if conditions:d['conditions']=conditions
        return d
    def supply(step):
        return [dict(kind='Give item',item=step['item'],count=step['count'])] if step['mode']=='Deliver supplied items' else []
    from ftt.narrative.quest_targets import can_mark_npc,register as register_cell
    visits={}
    for i,step in enumerate(steps,1):
        mode=step['mode'];npc=step.get('npc');objective=text(step['objective']);stage=i*10
        if mode not in MODES or (mode!=VISIT and npc not in s['npcs']):raise ValueError(f'Task {i}: choose a valid task and NPC.')
        if mode==VISIT:visits[stage]=register_cell(s,world,master,step.get('destination'))
        if mode in MODES[1:3]:
            if type(step.get('count')) is not int or not 1<=step['count']<=16777216:raise ValueError('Task quantity must be 1–16777216.')
            register(s,step.get('item'),master)
        q['stages'].append(dict(index=stage,flag=0,text=objective));row=dict(index=stage,text=objective)
        if mode==VISIT:
            if markers and step['destination'][0]=='interior':row['targets']=[visits[stage]]
        elif markers and can_mark_npc(s['npcs'][npc]):row['targets']=[npc]
        q['objectives'].append(row)
    q['stages'].append(dict(index=100,flag=1,text='Quest completed.'))
    topic('Offer',giver,offer,response,0,[dict(kind='If',expr=['binary','==',['query','GetStageDone',k,[10]],['number','0']]),act('Set stage',10),act('Show objective',10),*supply(steps[0]),dict(kind='EndIf')])
    automatic_blocks=[]
    for i,step in enumerate(steps,1):
        stage=i*10;last=i==len(steps);next_stage=100 if last else stage+10
        if step['mode'] in AUTOMATIC:
            if step['mode']==VISIT:requirement=['in_cell',visits[stage]]
            else:
                from ftt.gameplay.script_references import NPC_PREFIX
                requirement=['reference_query',NPC_PREFIX+format(int(step['npc']),'06x'),'GetDead',[]]
            expr=['binary','&&',['binary','==',['query','GetStage',k,[]],['number',str(stage)]],['binary','==',requirement,['number','1']]]
            expr=['binary','&&',expr,['binary','==',['query','GetStageDone',k,[next_stage]],['number','0']]]
            automatic_blocks.append([dict(kind='If',expr=expr),act('Complete objective',stage),act('Set stage',next_stage),act('Show objective',next_stage),*supply(steps[i]),dict(kind='EndIf')]);continue
        guard=['binary','==',['query','GetStageDone',k,[next_stage]],['number','0']]
        # The final topic retains the recognized guided reward pattern; export
        # adds its active-stage check. Intermediate topics need their own check.
        if not last:guard=['binary','&&',['binary','==',['query','GetStage',k,[]],['number',str(stage)]],guard]
        take=[];conditions=None
        if step['mode']!=MODES[0]:
            n,count=step['item'],step['count'];guard=['binary','&&',guard,['binary','>=',['item_count',n],['number',str(count)]]];take=[dict(kind='Take item',item=n,count=count)];conditions=[[dict(kind='Inventory item',ref=n,op='>=',value=count)]]
        # Match the established guided_finish pattern for final-stage reward export.
        actions=[dict(kind='If',expr=guard),act('Complete objective',stage),act('Set stage',next_stage),*take]
        if last:actions+=reward_actions
        else:actions = [actions[0],*take,actions[1],actions[2],act('Show objective',next_stage),*supply(steps[i])]
        actions.append(dict(kind='EndIf'))
        topic('Finish' if last else f'Task{i}',step['npc'],step['choice'],step['response'],stage,actions,conditions)
    if automatic_blocks:
        from ftt.narrative.quest_actions import compile_topic
        from ftt.narrative.persistent_quests import update_script
        # Reverse stage order prevents cascading through multiple automatic tasks in one script tick.
        rows=[r for block in reversed(automatic_blocks) for r in block]
        update_script(s,k,'',compile_topic({'actions':rows},s,scope=k)[0])
    if validate_result:
        candidate=copy(world);candidate.narrative=s;validate(candidate)
    return s,k
