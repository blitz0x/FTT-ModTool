"""One connection operation for stable project door identities (storage slot, cell, object).
Storage slots are not travel parents; use the legacy encoding for local pairs
and the existing relocated cross-world encoding otherwise.
"""
from multiworld import worlds,validate_cross
from ftt.travel.door_network import connect,resolve,pairs,is_door

def connect_project(w,m,a,b,existing_index=None,**values):
    a,b=tuple(a),tuple(b);ws=worlds(w)
    if a==b:raise ValueError('Choose two different placed doors.')
    if a[0] not in ws or b[0] not in ws:raise ValueError('A location no longer exists.')
    if a[0]==b[0]:
        v=ws[a[0]]
        # Local World wrappers for inactive storage slots do not carry global links.
        used={tuple(l[s]) for l in w.cross_links for s in ('a','b')}
        if a in used or b in used:raise ValueError('A selected door already has a connection.')
        if existing_index is not None:raise ValueError('Cannot convert an existing link here.')
        return connect(v,m,a[1:],b[1:],**values)
    before=list(w.cross_links)
    if existing_index is not None:
        old=w.cross_links[existing_index]
        if tuple(old['a'])!=a or tuple(old['b'])!=b:raise ValueError('Connection changed. Reopen it before editing.')
        item={**old,**values}
    else:item=dict(a=list(a),b=list(b),**values)
    try:
        if existing_index is None:w.cross_links.append(item)
        else:w.cross_links[existing_index]=item
        validate_cross(w,m)
    except Exception:
        w.cross_links[:]=before;raise
    return item
