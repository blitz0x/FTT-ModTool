"""Resolve saved connection types into the same two arrival editor endpoints."""
from copy import deepcopy
from ftt.travel.door_network import EXTERIOR,resolve,name,door_name,link_landing,arrival
from multiworld import worlds
from ftt.travel.original_home_links import arrivals


def special(w,key):
    if key is None:return None
    o=resolve(w,key)
    if o and o.get('original_home_link'):
        return ('home',o['original_home_link'])
    full=(w.world_slot,*key)
    for i,l in enumerate(w.cross_links):
        if full in (tuple(l['a']),tuple(l['b'])):return ('cross',i,l,'a' if full==tuple(l['a']) else 'b')
    return None


def home_name(w,m,l):
    from original_locations import title
    return w.original_areas.get(str(l['cell']),{}).get('name') or title(m,l['cell'])


def project_endpoint(v,m,key):
    o=resolve(v,key)
    if not o:return None
    z=o['offset']+(v.height(o['x'],o['y']) if key[0]==EXTERIOR else 0)
    objs=v.objects if key[0]==EXTERIOR else next(c['objects'] for c in v.interiors if c['slot']==key[0])
    return dict(title=name(v,key[0]),label=door_name(m,o),door=(o['x'],o['y'],z,o['angle']),objects=objs,world=v,key=key,asset=o)


def endpoints(w,m,key,ctx):
    if ctx[0]=='home':
        l=ctx[1];inside=project_endpoint(w,m,key);a=w.original_areas.get(str(l['cell']),{});o=a.get('objects',{}).get(l['object'])
        if not o:return [inside,None]
        outside=dict(title=home_name(w,m,l),label=door_name(m,o),door=(o['x'],o['y'],o['offset'],o['angle']),objects=list(a['objects'].values()),original=(l['cell'],l['object']),grid=a['grid'],asset=o)
        c=next(c for c in w.interiors if c['slot']==key[0]);clean={k:v for k,v in l.items() if k not in ('landing_inside','landing_outside')};out,ins=arrivals(c,inside['asset'],clean,o)
        inside.update(automatic=ins,field='landing_inside');outside.update(automatic=out,field='landing_outside');return [inside,outside]
    _,idx,l,side=ctx;ws=worlds(w);result=[]
    for s in (side,'b' if side=='a' else 'a'):
        k=l[s];v=ws[k[0]];e=project_endpoint(v,m,k[1:]);e.update(automatic=link_landing(v,k[1:],{**l,'landing_'+s:None},s),field='landing_'+s);result.append(e)
    return result


def save_special(w,m,key,ctx,manual):
    """Validate and roll back atomically; caller handles history/autosave."""
    from ftt.travel.original_home_links import validate as validate_home
    from multiworld import validate_cross
    current=special(w,key)
    if current!=ctx:raise ValueError('Connection changed. Reopen it before saving.')
    l=current[1] if current[0]=='home' else current[2];before=deepcopy(l)
    es=endpoints(w,m,key,current)
    if not all(es):raise ValueError('A connected door no longer exists.')
    try:
        for e,p in zip(es,manual):
            if p is None:l.pop(e['field'],None)
            else:l[e['field']]=dict(p)
        if current[0]=='home':validate_home(w)
        else:validate_cross(w,m)
    except Exception:
        l.clear();l.update(before);raise
