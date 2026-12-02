"""Graph metadata on existing project topics; no independent conversation store."""
import math
from collections import deque


def links(topic):
    return topic.get('choices', [])


def entry(topic):
    return topic.get('top_level', True)


def validate_topics(topics):
    for key, d in topics.items():
        if type(entry(d)) is not bool:
            raise ValueError('Invalid top-level dialogue flag')
        edges = links(d)
        if not isinstance(edges, list) or any(type(t) is not str for t in edges) or len(set(edges)) != len(edges):
            raise ValueError('Invalid or duplicate dialogue choices')
        if edges and d['goodbye']:
            raise ValueError('Ending dialogue cannot have outgoing choices: '+d['name'])
        for t in edges:
            if t not in topics:
                raise ValueError('Missing dialogue choice from '+d['name'])
            if topics[t]['speaker'] != d['speaker']:
                raise ValueError('Player dialogue choices must use the same NPC speaker: '+d['name'])
        if 'graph_pos' in d:
            p = d['graph_pos']
            if not isinstance(p, list) or len(p) != 2 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0 <= x <= 100000 for x in p):
                raise ValueError('Invalid dialogue node position')


def reachable(topics):
    seen = set(); queue = deque(k for k,d in topics.items() if entry(d))
    while queue:
        k = queue.popleft()
        if k in seen or k not in topics: continue
        seen.add(k); queue.extend(links(topics[k]))
    return seen


def next_stage(topic, quest):
    """Infer a new exact stage only for simple unconditional same-quest actions."""
    stage=topic['stage']
    rows=topic.get('actions',[])
    # Arbitrary source, control flow and other actions can change the outcome.
    safe={'Set stage','Show objective','Hide objective','Complete objective','Reopen objective','Complete all objectives','Award XP'}
    if any(r.get('kind') not in safe for r in rows):return stage
    for row in rows:
        if row['kind']=='Set stage' and row.get('quest')==quest:stage=row['index']
    return stage


def warnings(topics, quest=None):
    out = []
    try: validate_topics(topics)
    except ValueError as exc: out.append(str(exc))
    unseen = set(topics)-reachable(topics)
    out.extend('Unreachable: '+d['name'] for k,d in topics.items() if k in unseen)
    for k,d in topics.items():
        for t in links(d):
            target = topics.get(t)
            expected=next_stage(d,quest) if quest is not None else d['stage']
            if target and expected is not None and target['stage'] is not None and expected != target['stage']:
                out.append('Different required stages: '+d['name']+' → '+target['name'])
    return out


def remove_topic(topics, key):
    del topics[key]
    for d in topics.values():
        if key in links(d): d['choices'] = [t for t in links(d) if t != key]


def layout(topics):
    # Deterministic breadth-first columns, including disconnected/cyclic nodes.
    depth = {}; queue = deque((k,0) for k,d in topics.items() if entry(d))
    while queue:
        k,n = queue.popleft()
        if k in depth or k not in topics: continue
        depth[k] = n; queue.extend((t,n+1) for t in links(topics[k]))
    tail = max(depth.values(),default=-1)+1
    rows = {}; result = {}
    for k in topics:
        n=depth.get(k,tail); row=rows.get(n,0); rows[n]=row+1
        result[k]=[30+n*300,30+row*158]
    return result
