"""Stable gate slots; slot zero retains the legacy arrival and FormIDs."""
from world_capacity import generated_door_slot
import copy, math
MAX_GATES=128

def gates(w):
    if w.route:yield 0,w.route,w.arrival
    for q in w.extra_gates:yield q['slot'],q['route'],q['arrival']

def has_gates(w):return bool(w.route or w.extra_gates)
def gate_ids(slot):return (0x01000802,0x01000803) if slot==0 else (0x01000900+2*(slot-1),0x01000901+2*(slot-1))
def gate_view(w,route,arrival):
    v=copy.copy(w);v.route=route;v.arrival=arrival;v.extra_gates=[];return v

def get(w,slot):
    if slot==0:return w.route,w.arrival
    for s,q,a in gates(w):
        if s==slot:return q,a
    return None,{}
def put(w,slot,route,arrival):
    if slot==0:w.route=route;w.arrival=arrival;return
    w.extra_gates=[q for q in w.extra_gates if q['slot']!=slot]
    if route:w.extra_gates.append(dict(slot=slot,route=route,arrival=arrival));w.extra_gates.sort(key=lambda q:q['slot'])
def free_slot(w):
    used={s for s,_,_ in gates(w)}
    return next((s for s in range(1,MAX_GATES) if s not in used),None)
def validate_extra(w):
    from ftt.travel.arrival import validate,anchor
    if not isinstance(w.extra_gates,list) or len(w.extra_gates)>=MAX_GATES:raise ValueError('Invalid additional entrances')
    seen=set();moves={}
    for q in w.extra_gates:
        if not isinstance(q,dict) or set(q)!={'slot','route','arrival'} or type(q['slot'])!=int or not 1<=q['slot']<MAX_GATES or q['slot'] in seen or not isinstance(q['route'],dict) or not q['route']:raise ValueError('Invalid entrance slot')
        seen.add(q['slot']);validate(gate_view(w,q['route'],q['arrival']))
    positions=[]
    for slot,q,a in gates(w):
        x,y,off,_,_=anchor(gate_view(w,q,a));p=(x,y,w.height(x,y)+off);v=tuple(float(q[k]) for k in ('x','y','z'))
        for other,cell,old_p,old_v in positions:
            if math.dist(p,old_p)<16 or (cell==q['cell'] and math.dist(v,old_v)<16):raise ValueError(f'Entrance {slot+1} overlaps entrance {other+1}; move one of the doors.')
        positions.append((slot,q['cell'],p,v))
        for key,move in q.get('moves',{}).items():
            if key in moves and moves[key]!=move:raise ValueError('Two entrances have conflicting edits to the same original object')
            moves[key]=move


def exterior_gate_object(w,slot,q,arrival):
    """The generated exterior reference, in the same transform as export."""
    from ftt.travel.arrival import anchor
    x,y,off,a,_=anchor(gate_view(w,q,arrival))
    return dict(slot=1000000+slot,base=q['door'],x=x,y=y,offset=off,angle=a,scale=1.)


def linked_exterior_object(cell,o):
    l=o['link']
    return dict(slot=generated_door_slot(cell['slot'],o['slot']),base=o['base'],x=l['x'],y=l['y'],offset=l['offset'],angle=l['angle'],scale=o['scale'])


def generated_exterior_objects(w):
    """Render-only references. Never append these to the editable object list."""
    for slot,q,a in gates(w):yield exterior_gate_object(w,slot,q,a)
    for c in w.interiors:
        for o in c['objects']:
            if o.get('link'):yield linked_exterior_object(c,o)
