"""Two exclusive forward dialogue routes, with a shared, guarded completion."""
from copy import deepcopy, copy
from narrative import state, allocate, validate
from records import textbytes
from ftt.gameplay.script_inventory import register, CAPS
from ftt.narrative.quest_targets import can_mark_npc

# Each template has a decision, two two-step routes, and a shared report.
# Rows are (role, objective, player dialogue, NPC reply).
TEMPLATES = {
    'Settlement dispute': (
        'Choose which side to investigate in a dispute between settlers and traders.', 200, 150,
        'Decide whose account to investigate.',
        ('Investigate the settlers’ account.', 'Speak with the settlers and their witness.'),
        ('Investigate the traders’ account.', 'Speak with the traders and their witness.'),
        (('Settler','Hear the settlers’ account.','What happened here?','Our supplies were delayed. Speak to our witness.'),
         ('Settler witness','Interview the settlers’ witness.','Can you confirm the story?','Yes. Report what you have learned.')),
        (('Trader','Hear the traders’ account.','Why were the supplies delayed?','There was a dispute over payment. Ask our witness.'),
         ('Trader witness','Interview the traders’ witness.','Can you confirm the account?','Yes. Report what you have learned.')),
        ('Quest giver','Report your investigation.','I have investigated the dispute.','Thank you. We can now review the situation.')),
    'A difficult negotiation': (
        'Choose direct negotiation or an intermediary to resolve a disagreement.', 250, 175,
        'Choose a negotiation strategy.',
        ('I will negotiate directly.', 'Speak to the representative and their adviser.'),
        ('I will seek an intermediary.', 'Speak to the mediator and their assistant.'),
        (('Representative','Meet the representative.','Can we discuss a compromise?','Ask my adviser what terms we could accept.'),
         ('Adviser','Discuss acceptable terms.','What terms would work?','Take our proposed terms back to your contact.')),
        (('Mediator','Meet the mediator.','Can you help resolve this?','My assistant has prepared a proposal.'),
         ('Mediator assistant','Review the proposed compromise.','What have you prepared?','Take our proposed terms back to your contact.')),
        ('Quest giver','Report the proposed resolution.','I have a proposal.','Thank you for working on an agreement.')),
    'Two leads': (
        'Follow either of two independent leads to investigate a disappearance.', 225, 125,
        'Choose which lead to follow.',
        ('I will follow the caravan lead.', 'Speak with the caravan contact.'),
        ('I will follow the local lead.', 'Speak with the local contact.'),
        (('Caravan contact','Question the caravan contact.','Did you see the missing person?','Our scout may know more.'),
         ('Scout','Interview the caravan scout.','What did you discover?','I heard where they were headed. Report this lead.')),
        (('Local contact','Question the local contact.','Do you know anything about the disappearance?','Ask the local witness.'),
         ('Local witness','Interview the local witness.','What did you learn?','I heard where they were headed. Report this lead.')),
        ('Quest giver','Report the lead you followed.','I have followed up on the lead.','Thank you. We have information to work with.')),
}

# Stage numbers are increasing on both paths; the skipped path is never displayed.
ROUTES=((20,30),(40,50))

def template(name):
    description,xp,caps,decision,a,b,ra,rb,finish=TEMPLATES[name]
    def row(r):return dict(role=r[0],npc=None,objective=r[1],choice=r[2],response=r[3])
    return dict(name=name,description=description,xp=xp,caps=caps,giver=None,offer='Can I help?',response='Yes. There are two ways to approach this.',decision=decision,branches=[dict(choice=c,response=r) for c,r in (a,b)],tasks=[row(r) for r in (*ra,*rb,finish)])


def build_branch(world, plan, master=None, markers=True):
    s=deepcopy(state(world));p=plan
    def text(v):
        if not isinstance(v,str) or not v.strip():raise ValueError('Complete all quest, objective and dialogue fields.')
        v=v.strip();textbytes(v);return v
    giver=p.get('giver');tasks=p['tasks'];branches=p['branches']
    if giver not in s['npcs']:raise ValueError('Choose a quest giver.')
    if len(tasks)!=5 or len(branches)!=2:raise ValueError('The template requires two routes of two tasks and one final report.')
    for i,t in enumerate(tasks):
        if t.get('npc') not in s['npcs']:raise ValueError(f'Choose the contact for {t.get("role",i+1)}.')
        for f in ('objective','choice','response'):text(t[f])
    if text(branches[0]['choice']).casefold()==text(branches[1]['choice']).casefold():raise ValueError('Give the two player choices distinct dialogue.')
    for b in branches:text(b['response'])
    xp,caps=p['xp'],p['caps']
    if any(type(n) is not int or not 0<=n<=2147483647 for n in (xp,caps)):raise ValueError('Rewards must be nonnegative whole numbers up to 2147483647.')
    rewards=[]
    if xp:rewards.append(dict(kind='Award XP',index=xp))
    if caps:register(s,CAPS,master);rewards.append(dict(kind='Give item',item=CAPS,count=caps))
    k=allocate(s);prefix='FTT_Quest_'+format(int(k),'06X')
    q=s['quests'][k]=dict(edid=prefix,name=text(p['name']),priority=50,start=True,stages=[],objectives=[],topics={})
    def act(kind,n):return dict(kind=kind,quest=k,index=n)
    def eq(fn,args,n):return ['binary','==',['query',fn,k,args],['number',str(n)]]
    def stage(n,objective,npc):
        q['stages'].append(dict(index=n,text=text(objective),flag=0));r=dict(index=n,text=text(objective))
        if markers and can_mark_npc(s['npcs'][npc]):r['targets']=[npc]
        q['objectives'].append(r)
    def topic(suffix,source,dest,npc,choice,reply,finish=False):
        guard=eq('GetStageDone',[dest],0)
        if not finish:guard=['binary','&&',eq('GetStage',[],source),guard]
        rows=[dict(kind='If',expr=guard)]
        if source:rows.append(act('Complete objective',source))
        rows.append(act('Set stage',dest));rows.extend(rewards if finish else [act('Show objective',dest)]);rows.append(dict(kind='EndIf'))
        t=allocate(s);q['topics'][t]=dict(edid=prefix+'_'+suffix,name=text(choice),speaker=npc,response=text(reply),stage=source,goodbye=finish,once=False,top_level=True,actions=rows)
    stage(10,p['decision'],giver)
    for n,t in zip((20,30,40,50,60),tasks):stage(n,t['objective'],t['npc'])
    q['stages'].append(dict(index=100,text='Quest completed.',flag=1))
    topic('Offer',0,10,giver,p['offer'],p['response'])
    for i,(first,last) in enumerate(ROUTES):
        b=branches[i];topic(f'Choice{i+1}',10,first,giver,b['choice'],b['response'])
        for j,(src,dst) in enumerate(((first,last),(last,60))):
            t=tasks[i*2+j];topic(f'Route{i+1}Task{j+1}',src,dst,t['npc'],t['choice'],t['response'])
    t=tasks[-1];topic('Finish',60,100,t['npc'],t['choice'],t['response'],True)
    candidate=copy(world);candidate.narrative=s;validate(candidate)
    return s,k
