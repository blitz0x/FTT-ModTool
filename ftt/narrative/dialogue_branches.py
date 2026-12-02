"""Guided branch creation and read-only structural conversation walkthroughs."""
from copy import deepcopy
from ftt.narrative.dialogue_graph import links, entry, layout, validate_topics, next_stage
from ftt.narrative.dialogue_conditions import validate_row, INVERT
from records import textbytes
from narrative import allocate
from ftt.narrative.quest_actions import compile_topic


def add_branch(s, quest, parent, options, check=None):
    """Atomically append two native dialogue topics; no parallel graph format."""
    topics = s['quests'][quest]['topics']
    source = topics.get(parent)
    if not source or source['goodbye']:
        raise ValueError('Select a topic that does not end the conversation.')
    if len(options) != 2:
        raise ValueError('Enter two choices.')
    if check is not None:
        validate_row(check, s)
    draft = deepcopy(s)
    target = draft['quests'][quest]['topics']
    created = []
    for i, option in enumerate(options):
        name, response = (option[k].strip() for k in ('name', 'response'))
        if not name or not response:
            raise ValueError('Both choices need player text and an NPC response.')
        textbytes(name); textbytes(response)
        key = allocate(draft)
        topic = dict(edid='FTT_Topic_'+format(int(key),'06X'), name=name, response=response,
                     speaker=source['speaker'], stage=next_stage(source,quest), goodbye=bool(option.get('goodbye',False)),
                     once=False, top_level=False, choices=[])
        if check is not None:
            row = deepcopy(check)
            if i: row['op'] = INVERT[row['op']]
            topic['conditions'] = [[row]]
        if option.get('set_stage') is not None:
            topic['actions'] = [dict(kind='Set stage', quest=quest, index=option['set_stage'])]
            compile_topic(topic,draft,scope=quest)
        target[key] = topic
        target[parent].setdefault('choices',[]).append(key)
        created.append(key)
    # Place new topics adjacent to their parent without moving existing nodes.
    positions=layout(target)
    for k,d in target.items():
        if k not in created: d.setdefault('graph_pos',positions[k])
    x,y=target[parent]['graph_pos']; x=min(100000,x+300)
    for k in created:
        while any(abs(x-d['graph_pos'][0])<260 and abs(y-d['graph_pos'][1])<132 for d in target.values() if 'graph_pos' in d):
            y+=158
            if y>100000: raise ValueError('Move or auto-layout the graph before adding more choices.')
        target[k]['graph_pos']=[x,y]
    validate_topics(target)
    s['next']=draft['next']; topics.clear(); topics.update(target)
    return created


class Walkthrough:
    """Explore authored links, not an emulation of runtime condition evaluation."""
    def __init__(self, topics):
        self.topics=topics; self.path=[]
    @property
    def current(self):return self.path[-1] if self.path else None
    def choices(self):
        if self.current is None:return [k for k,d in self.topics.items() if entry(d)]
        d=self.topics[self.current]
        return [] if d['goodbye'] else [k for k in links(d) if k in self.topics]
    def choose(self,key):
        if key not in self.choices():raise ValueError('Choice is not connected to this topic.')
        self.path.append(key)
    def back(self):
        if self.path:self.path.pop()
    def restart(self):self.path.clear()
