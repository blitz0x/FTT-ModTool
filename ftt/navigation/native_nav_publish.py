"""Opt-in project-only NAVI override. Engine merge semantics remain unverified.
No original mesh overrides, no master map copying, no new global record ID.
"""
from collections import Counter
from core import walk,fields,P,U,record,group,node_count
from ftt.navigation.native_nav_map import inspect_blob

MAP_ID=0x14B92
MAP_VERSION=11

def payload(blob):
    data=inspect_blob(blob)
    recs=list(walk(blob)); own=len(data['masters'])
    if not data['masters'] or data['masters'][0].lower()!='falloutnv.esm':raise ValueError('NAVI requires FalloutNV.esm as first master')
    meshes=[r for r in recs if r.typ=='NAVM']
    if any(r.id>>24!=own or r.flags&0x20 for r in meshes):raise ValueError('Experimental NAVI cannot include original or deleted NAVMs')
    if any(r.fields().get('NVER')!=P('<I',11) or U('<6I',r.fields()['DATA'])[4] for r in meshes):raise ValueError('Experimental NAVI requires version 11 NAVMs without cover arrays')
    if data['skipped']:raise ValueError('NAVI candidate rejected: '+str(data['skipped'][0]))
    if data['summary']['with_grid']!=len(meshes):raise ValueError('Enable NVGD spatial grids for every exported exterior navigation mesh before enabling NAVI')
    rows=sorted(data['maps'],key=lambda r:int(r['mesh'],16))
    if len(rows)!=len(meshes) or len({r['mesh'] for r in rows})!=len(rows):raise ValueError('Incomplete or duplicate NAVI candidates')
    return [('NVER',P('<I',MAP_VERSION))]+[(k,bytes.fromhex(r[name])) for k,name in [('NVMI','nvmi'),('NVCI','nvci')] for r in rows]

def verify(blob):
    """Validate emitted NAVI against final plugin, including every repeated entry."""
    maps=[r for r in walk(blob) if r.typ=='NAVI']
    if not maps:return False
    if len(maps)!=1 or maps[0].id!=MAP_ID or maps[0].path!=((0,b'NAVI'),) or maps[0].flags&0x20:raise ValueError('Unexpected NAVI record identity')
    expected=payload(blob)
    if len(expected)==1 or list(fields(maps[0].data()))!=expected:raise ValueError('NAVI payload does not match final NAVMs')
    from ftt.navigation.nav_doors import verify as verify_doors
    verify_doors(blob)
    return True

def finalize(blob,master,report):
    """Insert after remap, before atomic write. Disabled by default by caller."""
    recs=list(walk(blob))
    if not any(r.typ=='NAVM' for r in recs):return blob
    if getattr(master,'navi_header',None)!=(MAP_ID,MAP_VERSION,15):raise ValueError('Base master lacks the supported NAVI identity/version; reload a supported FalloutNV.esm')
    if any(r.id==MAP_ID or r.typ=='NAVI' for r in recs):raise ValueError('Refusing to replace an existing NAVI')
    from ftt.navigation.nav_finalize import audit_plugin
    audit_plugin(blob)
    parts=payload(blob)
    head=recs[0];offset=24+len(head.raw);body=blob[offset:]
    # Canonical top-group placement: before DIAL/QUST/CELL/WRLD etc.
    from records import ORDER
    at=0
    while at<len(body):
        tag,n=U('<4sI',body,at)
        if tag!=b'GRUP':raise ValueError('Expected top-level group')
        label=body[at+8:at+12].decode('ascii')
        if label in ORDER and ORDER.index(label)>ORDER.index('NAVI'):break
        at+=n
    body=body[:at]+group(0,'NAVI',record('NAVI',MAP_ID,parts,0,15))+body[at:]
    out=record('TES4',0,[(k,P('<fII',U('<f',b)[0],node_count(body),U('<I',b,8)[0]) if k=='HEDR' else b) for k,b in fields(head.data())],head.flags,head.version)+body
    if not verify(out):raise ValueError('Missing finalized NAVI')
    if len({r.id for r in walk(out) if r.id})!=sum(bool(r.id) for r in walk(out)):raise ValueError('Duplicate FormID after NAVI generation')
    report.update(bytes=len(out),records=dict(Counter(r.typ for r in walk(out))),groups_and_records=node_count(out)-1,navigation_preflight=audit_plugin(out),navigation_map_entries=(len(parts)-1)//2)
    return out
