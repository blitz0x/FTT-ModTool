"""Opt-in, editable furnishing layouts. No assumptions about actual mesh bounds.
Layouts are deliberately not complete rooms: shell, collision and navigation remain
user-reviewed. Assets resolve against the current game's catalog, never fixed IDs.
"""
from dataclasses import dataclass
from copy import deepcopy,copy
from asset_browser import helper
from interiors import MAX_OBJECTS,validate,free_slot

@dataclass(frozen=True)
class Role:
    label:str
    types:tuple
    words:tuple
    dx:int
    dy:int
    z:int=0

LIGHT=Role('Light',('LIGH',),(),0,-160,144)
STORAGE=Role('Storage',('CONT',),('locker','footlocker','cabinet','chest','crate'),160,96)
LAYOUTS={
    'Rest & storage':(Role('Bed',('FURN','STAT'),('bed','mattress'),-160,96),STORAGE,LIGHT),
    'Small shop':(Role('Counter or desk',('STAT','FURN'),('counter','desk'),0,128),STORAGE,LIGHT),
    'Meeting space':(Role('Table',('STAT','FURN'),('table',),0,128),Role('Seat',('FURN','STAT'),('chair','stool','bench'),-160,128),LIGHT),
}

def candidates(master,role):
    if master is None:return []
    def text(e):return (e.edid+' '+e.name+' '+e.model).casefold()
    entries=[e for e in master.entries.values() if e.id and e.typ in role.types and not helper(e) and (e.model or e.typ=='LIGH') and (not role.words or any(w in text(e) for w in role.words))]
    from lighting import lookup
    def rank(e):
        t=text(e);light=lookup(master,e.id) if e.typ=='LIGH' else None
        preferred= (e.typ=='FURN' if role.label in ('Bed','Seat') else any(w in t for w in ('locker','cabinet','footlocker')) if role.label=='Storage' else bool(light and light.active) if role.label=='Light' else True)
        return (not preferred,any(w in t for w in ('broken','destroy','wreck','rubble','dirtydebris')),e.source.casefold()!='falloutnv.esm',(e.name or e.edid).casefold(),e.id)
    if role.label=='Light':
        entries=[e for e in entries if not lookup(master,e.id) or lookup(master,e.id).active]
    return sorted(entries,key=rank)

def plan(cell,master,layout,ids,allow_empty=False):
    """Prepare placements without mutating input. Only empty interiors allowed."""
    if cell['objects']:raise ValueError('Starter layouts are available only in empty interiors. Existing objects are never replaced.')
    roles=LAYOUTS.get(layout)
    if roles is None or len(ids)!=len(roles):raise ValueError('Choose a starter layout and its assets.')
    result=[];x,y,z,_=cell['spawn']
    for role,n in zip(roles,ids):
        if n is None:continue
        if n not in {e.id for e in candidates(master,role)}:raise ValueError('A selected asset is no longer available. Reopen the template.')
        result.append(dict(slot=free_slot(result,MAX_OBJECTS),base=n,x=x+role.dx,y=y+role.dy,offset=z+role.z,angle=0.,angle_x=0.,angle_y=0.,scale=1.))
    if not result and not allow_empty:raise ValueError('Select at least one furnishing.')
    return result

def plan_room(cell,master,layout,ids,shell=None,room_size=None):
    placements=plan(cell,master,layout,ids,allow_empty=bool(shell))
    if shell:
        from ftt.construction.room_layouts import SIZES
        factor=SIZES.get(room_size,576.)/576.
        x,y,z,_=cell['spawn']
        for o in placements:
            o['x']=x+(o['x']-x)*factor;o['y']=y+(o['y']-y)*factor
            o['offset']=z-8+(o['offset']-z)*min(factor,1.)
        placements=list(shell)+placements
        for i,o in enumerate(placements):o['slot']=i
    return placements

def apply(editor,layout,ids,shell=None,room_size=None):
    cell=editor.cell();app=editor.app
    if not cell:raise ValueError('Choose an interior first.')
    placements=plan_room(cell,app.game_master,layout,ids,shell,room_size)
    candidate=copy(app.world);candidate.interiors=deepcopy(app.world.interiors)
    next(c for c in candidate.interiors if c['slot']==cell['slot'])['objects'].extend(placements);validate(candidate)
    if not editor.commit('Build starter room' if shell else 'Add starter furnishings',lambda:cell['objects'].extend(placements)):return False
    editor.fit()
    if shell and hasattr(editor,'cut'):
        editor.plane.set(str(cell['spawn'][2]-8.));editor.cut_height.set('112');editor.cut.set(True);editor.schedule()
    return True
