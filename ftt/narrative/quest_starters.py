"""Editable starter text and a human-readable review of compiled quest drafts."""
STARTERS = {
    'Conversation / introduction': ('Conversation only', 'Speak to the contact.', 'Do you need help?', 'Yes. Please speak to my contact.', 'I spoke to your contact.', 'Thank you for your help.'),
    'Scavenger / collection': ('Collect items', 'Find the requested supplies and return them.', 'What supplies do you need?', 'Bring me the supplies I need.', 'I have the supplies.', 'Excellent. Here is your reward.'),
    'Courier / delivery': ('Deliver supplied items', 'Deliver the package to the contact.', 'Do you have a delivery for me?', 'Take this package to my contact.', 'I have a package for you.', 'Thanks for the delivery.'),
    'Explorer / visit': ('Visit interior', 'Visit the destination and report back.', 'Is there somewhere I should investigate?', 'Visit the location and tell me what you find.', 'I visited the location.', 'Thank you for investigating.'),
    'Bounty / defeat target': ('Death of ', 'Defeat the target and report back.', 'Do you have a bounty for me?', 'There is a target I need you to deal with.', 'The target is dead.', 'You have earned your reward.'),
}


def starter(name, targets):
    target, *lines = STARTERS[name]
    if target == 'Death of ':
        if not any(k.startswith(target) for k in targets):
            raise ValueError('Add a placed, nonessential independent target NPC without an existing death event first.')
        target = 'Choose defeat target…'
    return dict(zip(('target', 'objective', 'offer', 'response', 'finish', 'thanks'), (target, *lines)))


def review(s, key, giver, recipient, target, item_text='', destination='', reward_text=''):
    q = s['quests'][key]
    npc = s['npcs']; g = npc[giver]; r = npc[recipient or giver]
    topics = list(q['topics'].values())
    lines = [q['name'], '', 'ACCEPT — '+g['name'], 'Player: '+topics[0]['name'], 'NPC: '+topics[0]['response'], '', 'TASK — '+target]
    if item_text: lines.append(item_text)
    if destination: lines.append(destination)
    for o in q['objectives']:
        lines.append('• '+o['text'] + (' [compass marker]' if o.get('targets') else ' [no marker]'))
    lines += ['', 'COMPLETE — '+r['name'], 'Player: '+topics[-1]['name'], 'NPC: '+topics[-1]['response'], '', 'REWARD — '+reward_text, '', 'Generated: '+str(len(q['stages']))+' stages, '+str(len(q['objectives']))+' objectives, '+str(len(topics))+' dialogue topics. Rewards are gated to one completion.', '', 'Validation passed. This is a draft; in-game behavior still needs playtesting.']
    for actor in dict.fromkeys((giver,recipient or giver)):
        d=npc[actor]
        if d.get('clone') and not d.get('placement'):
            lines.append('WARNING: '+d['name']+' has no placement. Place this NPC before playtesting.')
    return '\n'.join(lines)
