"""Conservative NPC appearance resource inspection and isolated eye/hair variants.
Record layouts: https://tes5edit.github.io/fopdoc/FalloutNV/Records/{NPC_,RACE,HAIR,EYES,HDPT}.html
Private race cloning is experimental; no FaceGen regeneration. Shared path replacement requires separate explicit export.
"""
from dataclasses import dataclass
from pathlib import Path
import struct, tempfile, os, zipfile, uuid
from core import fields, string, record, group, node_count, z, P, COMP
from records import valid_name
from meshes import normalize, model_path
from ftt.materials.texture_import import validate_dds, MAX_TEXTURE_BYTES

@dataclass(frozen=True)
class Resource:
    label:str
    path:str
    kind:str
    row:object
    editable:bool=False
    model:str=''
    slot:object=None
    tag:str=''

def path_for(b,kind):
    if not b:return ''
    p=normalize(string(b))
    if not p.endswith('.dds' if kind=='texture' else '.nif'):return ''
    folder='textures/' if kind=='texture' else 'meshes/'
    return p if p.startswith(folder) else folder+p

def resolve(index,row,raw,typ):
    if len(raw)!=4:return None
    n=struct.unpack('<I',raw)[0];ctx=index.sources[row.source].context
    if not n or n>>24>=len(ctx):return None
    r=index.winners.get((ctx[n>>24],n&0xffffff))
    return r if r and r.typ==typ and r.top and not r.flags&0x20 else None

class Character:
    def __init__(self,index,row,library,project_template=False):
        if row.typ!='NPC_' or not index.editable(row) or (not project_template and index.winners.get(row.identity)!=row):raise ValueError('Select a current, valid NPC record')
        self.index=index;self.row=row;self.library=library;self.parts=list(fields(index.read(row).data()));d=dict(self.parts);self.resources=[];self.notes=[];self.replacements={};self.shared_replacements={};self.private_replacements={};self.private_meshes={};self.shared_meshes={};self.shape_values={};self.shape_regions={};self.shape_masks=[];self.sculpt_strokes=[];self.outfit_corrections={};self.face_paint_layers=None;self.token=uuid.uuid4().hex[:12];self.fitted_outfits=[];self.individual_body=False
        self.templated=bool(any(d.get('TPLT',b'')))
        acbs=d.get('ACBS',b'');self.female=bool(acbs and acbs[0]&1)
        self.race=resolve(index,row,d.get('RNAM',b''),'RACE')
        if self.templated:self.notes.append('NPC has a template; inherited appearance is not resolved. Export disabled.')
        if not self.race:self.notes.append('Race not resolved.')
        if self.race:self.race_parts()
        for tag,typ,label in [('HNAM','HAIR','Hair'),('ENAM','EYES','Eyes')]:
            r=resolve(index,row,d.get(tag,b''),typ)
            if r:self.component(r,label,True)
            else:self.notes.append(label+' has no resolved explicit record.')
        for tag,b in self.parts:
            if tag=='PNAM':
                r=resolve(index,row,b,'HDPT')
                if r:self.component(r,'Head part '+(r.name or r.edid),False)
        if d.get('MODL'):self.add('NPC model',d['MODL'],'model',row)
        self.original_resources=tuple(self.resources);self.hair_choice=None;self.hair_color=None;self.native_facegen=None;self.texture_only=False;self.remove_eyebrows=False
    def add(self,label,b,kind,row,editable=False,model='',slot=None,tag=''):
        try:p=path_for(b,kind)
        except ValueError:return
        if p:self.resources.append(Resource(label,p,kind,row,editable,model,slot,tag))
    def component(self,r,label,editable):
        d=self.index.read(r).fields();model=path_for(d.get('MODL',b''),'model')
        if model:self.add(label+' mesh',d['MODL'],'model',r)
        if d.get('ICON'):self.add(label+' texture',d['ICON'],'texture',r,editable and not self.templated,model)
    def race_parts(self):
        from ftt.characters.character_variants import race_slots
        labels={'head':['Head','Ears','Mouth','Lower teeth','Upper teeth','Tongue','Left eye','Right eye'],'body':['Upper body','Left hand','Right hand','Body skin']}
        for i,section,part,tag,b in race_slots(list(fields(self.index.read(self.race).data())),self.female):
            self.add(labels[section][part]+' '+('mesh' if tag=='MODL' else 'texture')+' (shared race)',b,'model' if tag=='MODL' else 'texture',self.race,slot=i,tag=tag)
    def private_allowed(self,r):
        from ftt.characters.character_variants import private_allowed
        return private_allowed(self,r)
    def replace_private(self,r,raw):
        if not self.private_allowed(r):raise ValueError('Not a supported private race texture slot')
        raw=validate_dds(raw)
        if sum(len(b) for k,b in self.private_replacements.items() if k!=r)+len(raw)>2*MAX_TEXTURE_BYTES:raise ValueError('Private texture budget exceeded')
        self.private_replacements[r]=raw
    def body_mesh_allowed(self,r):
        from ftt.characters.character_variants import body_mesh_allowed
        return body_mesh_allowed(self,r)
    def replace_mesh(self,r,raw,shared=False):
        from ftt.characters.character_variants import load_edited_body
        mesh=load_edited_body(self,r,raw)
        target=self.shared_meshes if shared else self.private_meshes
        if sum(len(b) for k,(b,m) in target.items() if k!=r)+len(raw)>128*1024*1024:raise ValueError('Mesh replacement budget exceeded')
        if shared:
            for k in list(target):
                if k!=r and k.path==r.path:del target[k]
        target[r]=(raw,mesh)
    def texture(self,resource,original=False):
        if not original:
            if resource in self.replacements:return self.replacements[resource]
            if resource in self.private_replacements:return self.private_replacements[resource]
            if resource.path in self.shared_replacements:return self.shared_replacements[resource.path]
        return self.library.read_asset(resource.path)
    def replace(self,resource,raw):
        if resource not in self.resources or not resource.editable:raise ValueError('Shared race and unresolved template resources are inspection-only')
        raw=validate_dds(raw)
        if sum(len(b) for r,b in self.replacements.items() if r!=resource)+len(raw)>2*MAX_TEXTURE_BYTES:raise ValueError('Total replacement budget exceeded (256 MiB)')
        self.replacements[resource]=raw
    def shared_allowed(self,resource):
        return resource in self.resources and resource.kind=='texture' and resource.row.typ=='RACE' and not self.templated
    def replace_shared(self,resource,raw):
        if not self.shared_allowed(resource):raise ValueError('Not a resolved shared race texture')
        raw=validate_dds(raw)
        if sum(len(b) for p,b in self.shared_replacements.items() if p!=resource.path)+len(raw)>2*MAX_TEXTURE_BYTES:raise ValueError('Shared replacement budget exceeded (256 MiB)')
        self.shared_replacements[resource.path]=raw
    def export_shared(self,path):
        p=Path(path)
        if not (self.shared_replacements or self.shared_meshes):raise ValueError('Import a shared resource first')
        if p.suffix.lower()!='.zip':raise ValueError('Choose a ZIP archive')
        allowed={r.path for r in self.resources if self.shared_allowed(r)}
        if not set(self.shared_replacements)<=allowed:raise ValueError('Unknown shared texture path')
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:tmp=Path(f.name)
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as archive:
                for key,raw in self.shared_replacements.items():archive.writestr(key,raw)
                for r,(raw,mesh) in self.shared_meshes.items():
                    if not self.body_mesh_allowed(r):raise ValueError('Unknown shared body mesh')
                    archive.writestr(r.path,raw)
            os.replace(tmp,p)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
    def build(self,name):
        from sculpt import active
        from ftt.characters.native_facegen import changed as native_changed,apply_fields as apply_native,verify_geometry,geometry_changed
        if self.individual_body or any(self.shape_values.values()) or active(self) or self.outfit_corrections:
            if geometry_changed(self):verify_geometry(self)
            from shape_nif import baked_character
            return baked_character(self).build(name)
        valid_name(name)
        from ftt.characters.hair_studio import changed,apply_fields
        if not (self.replacements or self.private_replacements or self.private_meshes or changed(self) or native_changed(self) or self.texture_only or self.remove_eyebrows or self.fitted_outfits) or self.templated:raise ValueError('Import an NPC-only resource first')
        index=self.index;row=self.row;ctx=index.sources[row.source].context
        # Preserve opaque NPC data exactly by keeping the source master slots as a prefix.
        for armor,_,_ in self.fitted_outfits:
            other=index.sources[armor.source].context
            short,long=sorted((ctx,other),key=len)
            if long[:len(short)]!=short:raise ValueError('Incompatible NPC and armor master tables; outfit fitting blocked')
            ctx=long
        needed=set(ctx)
        if self.hair_choice:needed.update(index.sources[self.hair_choice.source].context)
        for resource in list(self.replacements)+list(self.private_replacements)+list(self.private_meshes):needed.update(index.sources[resource.row.source].context)
        for n in reversed(index.sources):
            if n in needed:needed.update(index.sources[n].context)
        context=ctx+tuple(n for n in index.sources if n in needed and n not in ctx)
        if len(context)>253 or any(any(d not in context[:i] for d in index.sources[n].context[:-1]) for i,n in enumerate(context)):raise ValueError('Incompatible master order')
        if (name+'.esp').lower() in index.sources:raise ValueError('Choose a new plugin name')
        if not getattr(self,'project_identity',None) and index.winners.get(row.identity)!=row:raise ValueError('NPC winner changed')
        current=index.read(row);npc=list(self.parts) if getattr(self,'project_identity',None) else list(fields(current.data()));bytype={};assets={};refs={};next_id=0x800
        for resource,raw in self.replacements.items():
            r=resource.row
            if not resource.editable or r.typ not in ('HAIR','EYES') or index.winners.get(r.identity)!=r:raise ValueError('Invalid appearance source')
            rec=index.read(r);parts=list(fields(rec.data()));allowed={'EDID','FULL','MODL','MODB','MODT','ICON','DATA'}
            if any(k not in allowed for k,b in parts) or sum(k=='ICON' for k,b in parts)!=1 or sum(k=='EDID' for k,b in parts)!=1:raise ValueError('Unsupported eye/hair record layout; no export performed')
            rel=f'characters/nvfmt_variants/{self.token}/{r.typ.lower()}.dds';assets['textures/'+rel]=raw
            # Preserve conventional companion maps when available, under the new basename.
            for suffix in ('_n','_s','_g'):
                try:companion=self.library.read_asset(resource.path[:-4]+suffix+'.dds')
                except (OSError,ValueError):continue
                assets['textures/'+rel[:-4]+suffix+'.dds']=companion
            eid=f'NVFMT_{self.token}_{r.typ}';parts=[(k,z(eid) if k=='EDID' else z(rel.replace('/','\\')) if k=='ICON' else b) for k,b in parts]
            form=(len(context)<<24)|next_id;next_id+=1;bytype[r.typ]=record(r.typ,form,parts,rec.flags&~COMP,rec.version);refs['HNAM' if r.typ=='HAIR' else 'ENAM']=form
        apply_fields(self,npc,refs,context)
        apply_native(self,npc)
        from ftt.characters.eyebrow_parts import apply as apply_eyebrows
        apply_eyebrows(self,npc)
        if self.texture_only:
            from ftt.characters.native_facegen import color_baseline
            color_baseline(npc)
            npc=[(k,bytes(200) if k=="FGTS" else b) for k,b in npc]
        if self.private_replacements or self.private_meshes or self.texture_only:
            from ftt.characters.character_variants import build_race
            form=(len(context)<<24)|next_id;next_id+=1
            bytype['RACE']=build_race(self,context,form,assets,refs);refs['RNAM']=form
        if any(sum(k==tag for k,b in npc)!=1 for tag in refs):raise ValueError('Missing or ambiguous NPC appearance field')
        armor_records=[];inventory_map={}
        from ftt.characters.outfit_fit import build_armor,local_id
        for armor,path,raw in self.fitted_outfits:
            local=local_id(armor);form=(len(context)<<24)|local
            if form in inventory_map.values():raise ValueError('Fitted armor FormID collision')
            next_id=max(next_id,local+1)
            armor_records.append(build_armor(self,armor,path,raw,context,form,assets));inventory_map[armor.identity]=form
        if inventory_map:
            updated=[]
            for k,b in npc:
                if k=='CNTO' and len(b)==8:
                    armor=resolve(index,row,b[:4],'ARMO')
                    if armor and armor.identity in inventory_map:b=P('<I',inventory_map[armor.identity])+b[4:]
                updated.append((k,b))
            npc=updated
        npc=[(k,P('<I',refs[k]) if k in refs else b) for k,b in npc];form=(context.index(row.owner)<<24)|row.object_id
        if getattr(self,'project_identity',None):
            # The template is a read-only seed, never the identity of this bundle.
            form=(len(context)<<24)|int(self.project_identity.split(':',1)[1])
            if form in inventory_map.values():raise ValueError('Fitted armor collides with project NPC identity')
            next_id=max(next_id,(form&0xffffff)+1)
        body=b''.join(group(0,t,bytype[t]) for t in ('HAIR','EYES','RACE') if t in bytype)+(group(0,'ARMO',*armor_records) if armor_records else b'')+group(0,'NPC_',record('NPC_',form,npc,current.flags&~COMP,current.version))
        head=[('HEDR',P('<fII',index.sources['falloutnv.esm'].version,node_count(body),next_id)),('CNAM',z('FTT ModTool')),('SNAM',z('Isolated NPC appearance variant'))]
        for n in context:head.extend([('MAST',z(index.sources[n].name)),('DATA',P('<Q',0))])
        return name+'.esp',record('TES4',0,head)+body,assets
    def export(self,name,path):
        if getattr(self,'project_identity',None):raise ValueError('Publish the full project to include this new NPC.')
        plugin,blob,assets=self.build(name);p=Path(path)
        if p.suffix.lower()!='.zip':raise ValueError('Choose a ZIP archive')
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:tmp=Path(f.name)
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(plugin,blob)
                for path,raw in assets.items():archive.writestr(path,raw)
            os.replace(tmp,p)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
        return plugin
