"""Bridge narrative identities to Character Workshop without overriding the template."""
from narrative import state, clone_parts
from copy import deepcopy
from original_npcs import editable,override,parts as original_parts,guard
PREFIX='project:'

def key(n):return PREFIX+str(n)
def is_project(k):return k.startswith(PREFIX)
def npc(w,k):
    d=state(w)['npcs'].get(k[len(PREFIX):]) if is_project(k) else None
    if not d or not editable(d):raise ValueError('This project NPC no longer exists or is a linked game actor.')
    return d

def design(d):
    result={k:deepcopy(d.get(k)) for k in ('base','origin','race','female','outfit')}
    if d.get('inventory') is not None:result['inventory']=deepcopy(d['inventory'])
    return result

def row_for(index,w,k):
    d=npc(w,k);r=index.by_key.get(('falloutnv.esm',d['base']))
    if not r or r.typ!='NPC_' or r.source!='falloutnv.esm':raise ValueError('The starting NPC must resolve to its original FalloutNV.esm record. Reload official game sources or choose another template.')
    if override(d) and index.winners.get(r.identity)!=r:raise ValueError('Original actor has a newer loaded override; cannot edit safely.')
    return r

def configure(c,w,m,k):
    d=npc(w,k)
    if c.row.owner!='falloutnv.esm' or c.row.source!='falloutnv.esm' or c.row.object_id!=d['base']:raise ValueError('Project NPC template does not match the character source.')
    c.project_identity=k;c.project_design=design(d);c.project_name=d['name'];c.parts=(original_parts if override(d) else clone_parts)(m.npc_records[d['base']],{k:v for k,v in d.items() if k not in ('stats','behavior')},m)
    from ftt.actors.npc_inventory import preview_parts
    # DLC CNTO entries cannot be resolved against the base template's local
    # master table. Do not silently publish shared body armor for these rows.
    from ftt.actors.npc_inventory import catalog,rows_from_parts,item_label
    from ftt.actors.npc_design import armor_flags
    c.unfitted_dlc_body_items=[item_label(row['item'],catalog(m)[row['item']]) for row in rows_from_parts(c.parts) if row['item']>>24 and row['item'] in catalog(m) and catalog(m)[row['item']].typ=='ARMO' and armor_flags(catalog(m)[row['item']])&4]
    c.parts=preview_parts(c.parts)
    return c

def entries(w):
    for n,d in state(w)['npcs'].items():
        if editable(d):yield key(n),d

def verify(w,k,d):
    current=npc(w,k)
    if d.get('project_design')!=design(current):raise ValueError('NPC starting appearance or clothing changed. Reopen Character Workshop before saving.')
    return current


def change_design(d,new):
    """Return a safely rebased draft for clothing-only changes, or None for a new face seed."""
    old=d.get('project_design',{});new_design=design(new)
    if {k:v for k,v in old.items() if k not in ('outfit','inventory')}!={k:v for k,v in new_design.items() if k not in ('outfit','inventory')}:return None
    result=dict(d,project_design=new_design,name=new['name'])
    if old.get('outfit')!=new_design.get('outfit') or old.get('inventory')!=new_design.get('inventory'):
        from ftt.characters.body_studio import SLIDERS
        # Body deformation may need to bake the new carried armor. Keep edits intact
        # but block publishing until Workshop regenerates the bundle for the new outfit.
        from core import walk
        from ftt.projects.project_characters import dec
        fitted=bool(d.get('bundle') and any(r.typ=='ARMO' for r in walk(dec(d['bundle']))))
        body=any(d.get('sliders',{}).get(k) for k in SLIDERS) or any(s[0]=='Body' for s in d.get('sculpt',[]))
        if fitted or body or d.get('individual_body') or d.get('sculpt') or d.get('outfit_corrections'):
            result['error']='Inventory or clothing changed. Reopen Character Workshop, review outfit fit and Save to project to rebuild the appearance.'
            # Old corrections are tied to old clothing, not the character shape.
            result['outfit_corrections']={}
    return result
