"""Conservative review of unconditional reward effects in repeating action streams."""


def unconditional_rewards(rows):
    depth=0;found=[]
    for i,row in enumerate(rows,1):
        kind=row.get('kind')
        if kind=='If':depth+=1
        elif kind=='EndIf':depth-=1
        elif depth==0 and kind=='Return':break
        elif depth==0 and kind in ('Award XP','Give item'):
            found.append(i)
    return found


def warnings(state):
    for key,q in state['quests'].items():
        lines=unconditional_rewards(q.get('script',{}).get('actions',[]))
        if lines:
            yield ('quests',key,q['name'],lines)
    for key,npc in state['npcs'].items():
        lines=unconditional_rewards(npc.get('events',{}).get('GameMode',[]))
        if lines:
            yield ('npcs',key,npc['name'],lines)
    for key,obj in state.get('object_events',{}).items():
        lines=unconditional_rewards(obj.get('events',{}).get('GameMode',[]))
        if lines:
            yield (None,None,'Object '+key,lines)
