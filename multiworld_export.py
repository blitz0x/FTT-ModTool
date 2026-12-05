"""Merge individually verified canonical world exports, then translate once.
Only generated IDs and known reference fields are relocated. Original CELL data stays opaque.
"""
from collections import Counter
from pathlib import Path
from copy import copy
import os
from core import P,U,HEADER,fid,fields,record,group,walk,node_count,z,string,PERSIST
from multiworld import worlds,STRIDE,cross_pose,validate_cross,project_edid
from world_allocation import canonical_id, ensure

class Group:
    def __init__(self,kind,label,children=None):self.kind=kind;self.label=label;self.children=children or []
    def bytes(self):return group(self.kind,self.label,*(encode(c) for c in self.children))
def encode(n):return n.bytes() if isinstance(n,Group) else n

def parse(blob,start=0,end=None):
    end=len(blob) if end is None else end;out=[];i=start
    while i<end:
        t,n=U('<4sI',blob,i)
        if t==b'GRUP':
            label,kind=U('<4si',blob,i+8);out.append(Group(kind,label,parse(blob,i+24,i+n)));i+=n
        else:out.append(blob[i:i+24+n]);i+=24+n
    return out

def merge(dst,src):
    groups={(n.kind,n.label):n for n in dst if isinstance(n,Group)}
    records={U('<I',n,12)[0]:n for n in dst if not isinstance(n,Group)}
    for n in src:
        if isinstance(n,Group):
            key=(n.kind,n.label);old=groups.get(key)
            if old is not None:merge(old.children,n.children)
            else:dst.append(n);groups[key]=n
        else:
            form=U('<I',n,12)[0];old=records.get(form)
            if old is None:dst.append(n);records[form]=n
            elif old!=n:raise ValueError(f'Conflicting original record overrides: {form:08X}')

def relocate(nodes,offset,ids):
    def change(n):return (offset(n) if callable(offset) else n+offset) if n in ids else n
    def ref(b):return fid(change(U('<I',b)[0]))+b[4:]
    for i,n in enumerate(nodes):
        if isinstance(n,Group):
            if n.kind in (1,6,8,9,10):n.label=ref(n.label)
            relocate(n.children,offset,ids);continue
        r=next(walk(n));new=change(r.id)
        # A legacy record may retain its ID but point at a relocated overflow
        # record (e.g. an existing door linked to a newly allocated door).
        # Do not touch opaque original-game overrides.
        if r.id not in ids:continue
        if new==r.id and r.typ not in ('REFR','ACHR','ACRE','CELL','NAVM'):continue
        parts=[]
        for k,b in fields(r.raw):
            if (r.typ in ('REFR','ACHR','ACRE') and k in ('NAME','XTEL')) or (r.typ=='CELL' and k=='XCWT') or (r.typ=='NAVM' and k=='DATA'):b=ref(b)
            elif r.typ=='NAVM' and k=='NVEX':b=b''.join(b[j:j+4]+ref(b[j+4:j+10]) for j in range(0,len(b),10))
            parts.append((k,b))
        if new!=r.id or parts!=list(fields(r.raw)):
            nodes[i]=record(r.typ,new,parts,r.flags,r.version)

def find_group(nodes,kind,label):
    for n in nodes:
        if isinstance(n,Group):
            if n.kind==kind and n.label==fid(label):return n
            g=find_group(n.children,kind,label)
            if g:return g

def take_record(nodes,form):
    for i,n in enumerate(nodes):
        if isinstance(n,Group):
            r=take_record(n.children,form)
            if r is not None:return r
        elif U('<I',n,12)[0]==form:return nodes.pop(i)

def add_portal(nodes,key,xtel,w=None):
    from ftt.travel.door_network import ref_id
    slot,cell,obj=key;form=canonical_id(w,slot,ref_id((cell,obj)))
    raw=take_record(nodes,form)
    if raw is None:raise ValueError('Missing cross-world door record')
    r=next(walk(raw));parts=list(fields(r.raw))
    if 'XTEL' in dict(parts):raise ValueError('Cross-world door already linked')
    parts.insert(-1,('XTEL',xtel));raw=record(r.typ,form,parts,r.flags|PERSIST,r.version)
    cid=canonical_id(w,slot,0x01000801 if cell==-1 else 0x01004000+cell)
    target=find_group(nodes,6,cid)
    if target is None:
        if cell!=-1:raise ValueError('Missing interior group')
        parent=find_group(nodes,1,canonical_id(w,slot,0x01000800))
        if parent is None:raise ValueError('Missing exterior group')
        target=Group(6,fid(cid));parent.children.insert(1,target)
    persistent=next((g for g in target.children if isinstance(g,Group) and g.kind==8),None)
    if persistent is None:persistent=Group(8,fid(cid));target.children.insert(0,persistent)
    persistent.children.append(raw)

def export_project(w,m,path):
    from core import export
    from dlc import translate_plugin,master_names,combine_master_tables
    from world_records import attach,merge as merge_custom
    from ftt.travel.door_network import ref_id
    w.validate();ensure(w);path=Path(path)
    if path.suffix.lower() not in ('.esp','.esm') or (w.other_worlds and path.suffix.lower()!='.esp'):
        raise ValueError('Multi-exterior projects currently export as ESP; a single world may use ESP or ESM.')
    ws=worlds(w);base=getattr(m,'_project_base',m);combined=copy(w);combined.custom_records={k:v for s in ws.values() for k,v in s.custom_records.items()};master=attach(combined,base);validate_cross(w,master)
    nodes=[];tables=[];prefixes=[];reports=[];interior_nav_reports=[];head=None;root_report=None
    for slot,v in sorted(ws.items()):
        v=copy(v);v.custom_records=combined.custom_records;v.original_areas=w.original_areas;v.record_registry=w.record_registry;v._export_npc_cells=getattr(w,"_export_npc_cells",None);v._export_script_original_ids=__import__('ftt.gameplay.script_references', fromlist=["*"]).original_ids(w);v._export_dialogue_dependencies=__import__('ftt.narrative.dialogue_conditions', fromlist=["*"]).required_refs(w);v._export_npc_items=__import__('ftt.actors.npc_inventory', fromlist=["*"]).required_ids(w);v._export_npc_factions=__import__('ftt.actors.npc_factions', fromlist=["*"]).required_ids(w);v._export_npc_classes=__import__('ftt.actors.npc_stats', fromlist=["*"]).required_ids(w);v._export_npc_styles=__import__('ftt.actors.npc_behavior', fromlist=["*"]).required_ids(w)
        v._resident_patrols=getattr(w,'_resident_patrols',w.narrative.get('resident_patrols',{}))
        v._export_persistent_npc_cells=getattr(w,"_export_persistent_npc_cells",None)
        blob,required,report=export(v,base,path,_canonical=True)
        if slot==0:root_report=report
        tables.append(required)
        prefixes.append((v.name,report['_pinned_master_prefix']))
        reports.append(dict(slot=slot,world=v.name,arrival=report['arrival']))
        interior_nav_reports.extend(dict(row,world_slot=slot) for row in report.get('interior_navigation',[]))
        recs=list(walk(blob));head=recs[0];ids={r.id for r in recs if r.id>>24==1}
        part=parse(blob)[1:];relocate(part,lambda n:canonical_id(w,slot,n),ids);merge(nodes,part)
    slots,_=combine_master_tables(master,tables,prefixes)
    for l in w.cross_links:
        a,b=tuple(l['a']),tuple(l['b'])
        for src,dst,side in ((a,b,'b'),(b,a,'a')):
            target=canonical_id(w,dst[0],ref_id(dst[1:]));add_portal(nodes,src,P('<I6fI',target,*cross_pose(w,dst,l,side),0),w)
    body=b''.join(map(encode,nodes));recs=list(walk(body));ids={r.id for r in recs}
    if len(ids)!=len(recs):raise ValueError('Duplicate FormID after merging worldspaces')
    if sum(r.typ=='LAND' for r in recs)!=sum((v.size*v.height_cells) for v in ws.values()):raise ValueError('Missing merged terrain')
    by={r.id:r for r in recs};edids=set()
    for r in recs:
        d=r.fields()
        if r.id>>24==1 and 'EDID' in d:
            n=string(d['EDID']).casefold()
            if n in edids:raise ValueError('Duplicate exported Editor ID: '+n)
            edids.add(n)
        if 'XTEL' in d and r.id>>24==1:
            target=by.get(U('<I',d['XTEL'])[0]);back=target.fields().get('XTEL') if target else None
            if not back or U('<I',back)[0]!=r.id or not r.flags&PERSIST:raise ValueError('Nonreciprocal merged door connection')
    header=record('TES4',0,[('HEDR',P('<fII',m.header_version,node_count(body),max((r.id&0xffffff)+1 for r in recs if r.id>>24==1))),('CNAM',z('FTT ModTool')),('SNAM',z('Multi-world project: '+project_edid(w))),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1 if path.suffix.lower()=='.esm' else 0,head.version)
    from ftt.navigation.nav_doors import annotate,verify
    enabled={canonical_id(w,slot,0x01000800) for slot,v in ws.items() if v.navigation.get('export') and v.navigation.get('door_links')}
    from interiors import cell_id
    door_cells={canonical_id(w,slot,cell_id(c)):c for slot,v in ws.items() for c in v.interiors if c.get('navigation_export') and c.get('navigation_door_links')}
    canonical,door_warnings=annotate(header+body,enabled,door_cells)
    names=master_names(m);blob=translate_plugin(canonical,slots,custom_ids={int(n) for n in combined.custom_records}|__import__('ftt.actors.actor_placement', fromlist=["*"]).ids(combined),names=names);blob=merge_custom(blob,combined,slots)
    if enabled or door_cells:verify(blob)
    final=list(walk(blob));final_ids={r.id for r in final if r.id}
    if len(final_ids)!=len(final)-1 or U('<I',final[0].fields()['HEDR'],4)[0]!=node_count(blob)-1:raise ValueError('Merged plugin structural validation failed')
    from ftt.navigation.nav_finalize import audit_records
    preflight=audit_records(r for r in final if r.typ=='NAVM' and r.id>>24==len(slots))
    report=dict(arrival=w.edid+'_Arrival',worlds=reports,world_count=len(ws),cross_connections=len(w.cross_links),navigation_door_warnings=door_warnings,navigation_preflight=preflight,interior_navigation=interior_nav_reports,records=dict(Counter(r.typ for r in final)),bytes=len(blob),masters=[names[s] for s in slots],validation='Internal structural checks passed; not engine validation')
    report['groups_and_records']=node_count(blob)-1
    if len(ws)==1 and root_report:
        marker=dict(root_report['arrival_marker']);marker['form_id']=f'{(len(slots)<<24)|0x804:08X}'
        report.update(arrival_marker=marker,route=root_report['route'],gate_count=root_report['gate_count'])
    if w.navi_export:
        from ftt.navigation.native_nav_publish import finalize
        blob=finalize(blob,m,report)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_bytes(blob);os.replace(tmp,path)
    return report
