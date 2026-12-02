"""Editable multi-task starters. No invented records or implicit actor assignments."""
from ftt.narrative.quest_sequence import MODES, VISIT, DEFEAT, target_issue

TALK, COLLECT, DELIVER = MODES[:3]
# Each row: requirement, role (for conversations), objective, player line, reply.
JOURNEYS = {
    'Missing shipment': ('Trace a lost delivery through witnesses, search a location, recover cargo and report back.', 150, 100, (
        (TALK,'Dispatcher','Ask the dispatcher about the missing shipment.','What happened to the shipment?','It never arrived. Ask the witness along the route.'),
        (TALK,'Witness','Interview the last witness.','Did you see the shipment?','I saw it near an abandoned building. Search there.'),
        (VISIT,None,'Investigate the last known location.','',''),
        (COLLECT,'Dispatcher','Recover the missing cargo and hand it to the dispatcher.','I found the cargo.','Good work. Let the client know it was recovered.'),
        (TALK,'Client','Report the recovery to the client.','Your cargo is safe.','Thank you. This will settle the matter.'))),
    'The supply chain': ('A five-part delivery and procurement job with two item handovers.', 175, 125, (
        (TALK,'Supplier','Speak to the supplier about the order.','Can you fill this order?','We have a shipment ready to go.'),
        (DELIVER,'Recipient','Deliver the supplied shipment.','Here is your shipment.','Thank you. We still need additional supplies.'),
        (COLLECT,'Recipient','Find and hand over the additional supplies.','I found the supplies.','Excellent. Please notify the supplier.'),
        (TALK,'Supplier','Confirm that the order was received.','The order is complete.','The account is settled. Report back to your employer.'),
        (TALK,'Quest giver','Report the completed order.','Everything was delivered.','You have earned your payment.'))),
    'The investigation': ('Interview several contacts, visit two sites, recover evidence and report your findings.', 250, 150, (
        (TALK,'Witness','Interview the first witness.','Tell me what you saw.','Start by investigating the first location.'),
        (VISIT,None,'Investigate the first location.','',''),
        (TALK,'Informant','Question the informant.','What do you know about the incident?','There is another site worth searching.'),
        (VISIT,None,'Investigate the second location.','',''),
        (COLLECT,'Investigator','Recover and submit the evidence.','I brought the evidence.','This confirms our suspicions.'),
        (TALK,'Quest giver','Report the findings.','The investigation is complete.','We can act on this information now.'))),
    'Missing person search': ('Follow leads across two interiors and locate a missing character. No escort or combat is implied.', 200, 100, (
        (TALK,'Witness','Ask the witness about the missing person.','When did you last see them?','Try searching their last known location.'),
        (VISIT,None,'Search the last known location.','',''),
        (TALK,'Informant','Follow up on the lead.','Do you know where they went?','I think they went into another building.'),
        (VISIT,None,'Search the second location.','',''),
        (TALK,'Missing person','Locate and speak to the missing person.','People have been looking for you.','I am safe. Tell them where I am.'),
        (TALK,'Quest giver','Report that the missing person has been found.','I found them.','Thank you for finding them.'))),
    'Outpost preparations': ('A seven-task settlement job involving a survey, supplies and several contacts.', 300, 200, (
        (TALK,'Foreman','Meet the outpost foreman.','What needs to be done?','Survey the building before we start.'),
        (VISIT,None,'Survey the designated building.','',''),
        (TALK,'Engineer','Discuss the building with the engineer.','What do we need to get it ready?','Bring me the necessary materials.'),
        (COLLECT,'Engineer','Gather and hand over construction supplies.','Here are the materials.','We can begin work. Speak to the quartermaster.'),
        (TALK,'Quartermaster','Arrange the next shipment.','Is the shipment ready?','Yes. Take it to the foreman.'),
        (DELIVER,'Foreman','Deliver the shipment to the foreman.','The shipment has arrived.','Everything is in place. Report to the coordinator.'),
        (TALK,'Quest giver','Report that preparations are complete.','The outpost is ready.','Your work is appreciated.'))),
    'Across the wastes': ('An eight-task expedition spanning several locations and contacts.', 400, 250, (
        (TALK,'Guide','Speak to the expedition guide.','Where should I begin?','Start with the first survey site.'),
        (VISIT,None,'Reach the first survey site.','',''),
        (TALK,'Scout','Check in with the scout.','What is the next stop?','Investigate the second site.'),
        (VISIT,None,'Reach the second survey site.','',''),
        (COLLECT,'Scout','Recover the requested samples and return them to the scout.','I have the samples.','Take the report to the quartermaster.'),
        (DELIVER,'Quartermaster','Deliver the supplied report.','Here is the survey report.','Good. Visit the final site before returning.'),
        (VISIT,None,'Reach the final survey site.','',''),
        (TALK,'Quest giver','Report the expedition results.','The expedition is complete.','You have earned your reward.'))),
    'Bounty trail': ('Investigate a bounty, travel to a hideout, defeat a named target and report back.', 250, 300, (
        (TALK,'Sheriff','Ask the sheriff about the bounty.','Who is wanted?','Speak to the witness for the last known location.'),
        (TALK,'Witness','Interview the witness.','Where did they go?','Search the hideout.'),
        (VISIT,None,'Reach the hideout.','',''),
        (DEFEAT,'Bounty target','Defeat the wanted NPC.','',''),
        (TALK,'Quest giver','Report that the bounty is resolved.','The target is down.','Here is your payment.'))),
    'Clear the outpost': ('Locate and defeat two distinct enemies, then recover supplies and report.', 350, 250, (
        (TALK,'Scout','Ask the scout about the occupied outpost.','What is the situation?','Two enemies are holding the outpost.'),
        (VISIT,None,'Reach the occupied outpost.','',''),
        (DEFEAT,'First enemy','Defeat the first enemy.','',''),
        (DEFEAT,'Second enemy','Defeat the second enemy.','',''),
        (COLLECT,'Quartermaster','Recover the supplies and hand them over.','I recovered the supplies.','We can reopen the outpost.'),
        (TALK,'Quest giver','Report the outpost cleared.','The outpost is secure.','Excellent work.'))),
}

def roles(name):
    return tuple(dict.fromkeys(role for _,role,*_ in JOURNEYS[name][3] if role and role!='Quest giver'))

def draft(name,giver,contacts):
    """Unassigned locations and items intentionally remain blank until the author selects them."""
    _,xp,caps,rows=JOURNEYS[name];tasks=[]
    if not giver or any(not contacts.get(role) for role in roles(name)):
        raise ValueError('Assign a project NPC to every named role.')
    for mode,role,objective,choice,response in rows:
        if mode==VISIT:tasks.append(dict(mode=mode,objective=objective,destination=None))
        elif mode==DEFEAT:tasks.append(dict(mode=mode,npc=contacts[role],objective=objective))
        else:
            s=dict(mode=mode,npc=giver if role=='Quest giver' else contacts[role],objective=objective,choice=choice,response=response)
            if mode in (COLLECT,DELIVER):s.update(item=None,count=1)
            tasks.append(s)
    return tasks,xp,caps

def missing(step,npcs,destinations,master=None):
    if not step.get('objective','').strip():return 'Objective required'
    if step.get('mode')==VISIT:return '' if step.get('destination') in destinations and step.get('destination') is not None else 'Choose destination'
    if step.get('mode')==DEFEAT:return target_issue(npcs.get(step.get('npc'),{}),master)
    if step.get('npc') not in npcs:return 'Choose contact'
    if not all(step.get(k,'').strip() for k in ('choice','response')):return 'Complete dialogue'
    if step.get('mode') in (COLLECT,DELIVER) and (step.get('item') is None or type(step.get('count')) is not int or not 1<=step['count']<=16777216):return 'Choose item / quantity'
    return ''
