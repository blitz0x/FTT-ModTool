"""FTT ModTool: Fallout NV record I/O and new-world exporter (experimental)."""
from __future__ import annotations
from world_capacity import MAX_WORLD_SIZE, MAX_EXTERIOR_OBJECTS, terrain_cell_id, exterior_reference_id
import math, struct, zlib, json, random, re, os, tempfile, zipfile
from pathlib import Path
from dataclasses import dataclass, field
from landscape import validate_paint, layer_parts
from collections import Counter, defaultdict

P=struct.pack; U=struct.unpack_from
HEADER=struct.Struct('<4sIIIIHH')
PERSIST=0x400; COMP=0x40000
BASE_TYPES={'STAT','SCOL','MSTT','TREE','FURN','DOOR','CONT','ACTI','LIGH','TERM'}

def z(s): return s.encode('cp1252',errors='replace')+b'\0'
def string(b): return b.split(b'\0',1)[0].decode('cp1252',errors='replace')
def fid(n): return P('<I',n)
def sub(t,b):
    t=t.encode() if isinstance(t,str) else t
    return (b'XXXX'+P('<HI',4,len(b))+t+P('<H',0)+b) if len(b)>65535 else t+P('<H',len(b))+b

def fields(b):
    i=0; extended=None
    while i<len(b):
        if i+6>len(b): raise ValueError('Truncated subrecord')
        t,n=U('<4sH',b,i); i+=6
        if t==b'XXXX':
            if n!=4 or i+4>len(b): raise ValueError('Invalid XXXX')
            extended=U('<I',b,i)[0]; i+=4; continue
        if extended is not None: n,extended=extended,None
        if i+n>len(b): raise ValueError('Subrecord exceeds record')
        yield t.decode('ascii'),b[i:i+n]; i+=n
    if extended is not None: raise ValueError('Dangling XXXX')

def record(t,i,parts,flags=0,version=15):
    data=parts if isinstance(parts,bytes) else b''.join(sub(k,v) for k,v in parts)
    return HEADER.pack(t.encode(),len(data),flags,i,0,version,0)+data

def group(kind,label,*children):
    if isinstance(label,int): label=fid(label)
    if isinstance(label,str): label=label.encode()
    data=b''.join(children)
    return P('<4sI4si8s',b'GRUP',24+len(data),label,kind,b'\0'*8)+data

@dataclass
class Rec:
    typ:str; id:int; flags:int; version:int; raw:bytes; path:tuple
    def data(self):
        if self.flags&COMP:
            n=U('<I',self.raw)[0]; b=zlib.decompress(self.raw[4:]);
            if len(b)!=n: raise ValueError('Bad compressed length')
            return b
        return self.raw
    def fields(self): return dict(fields(self.data()))

def walk(buf,start=0,end=None,path=()):
    if end is None: end=len(buf)
    i=start
    while i<end:
        if i+24>end: raise ValueError(f'Truncated header at {i}')
        t,n=U('<4sI',buf,i)
        if t==b'GRUP':
            if n<24 or i+n>end: raise ValueError(f'Invalid group at {i}')
            label,kind=U('<4si',buf,i+8)
            yield from walk(buf,i+24,i+n,path+((kind,label),)); i+=n
        else:
            if i+24+n>end: raise ValueError(f'Invalid record size at {i}')
            _,_,fl,form,_,ver,_=HEADER.unpack_from(buf,i)
            yield Rec(t.decode('ascii'),form,fl,ver,bytes(buf[i+24:i+24+n]),path); i+=24+n

def node_count(buf,start=0,end=None):
    end=len(buf) if end is None else end; c=0; i=start
    while i<end:
        t,n=U('<4sI',buf,i); c+=1
        if t==b'GRUP': c+=node_count(buf,i+24,i+n); i+=n
        else: i+=24+n
    return c

@dataclass
class Entry:
    id:int; typ:str; edid:str; name:str; model:str=''; source:str='FalloutNV.esm'
    def label(self): return f'{self.edid or self.name or "Unnamed"} [{self.typ} {self.id:08X}]' + (f' · {self.source}' if self.source!='FalloutNV.esm' else '')

class Master:
    def __init__(self,path):
        self.path=Path(path); self.entries={}; self.lights={}; self.interiors={}; self.mojave=None; self.mojave_persistent=None; self.mojave_cells={}; self.mojave_markers=[]; self.land_flags=None; self.terrain_texture=None; self.version=15; self.header_version=1.34
        if self.path.name.lower()!='falloutnv.esm': raise ValueError('Select the original FalloutNV.esm, not a mod or DLC.')
        data=self.path.read_bytes(); self.size=len(data); found_header=False; links={}; texture_sets={}; self.landscape_paths={}
        from ftt.actors.npc_inventory import CATEGORIES
        self.npc_voice_types={};self.voice_type_records={};self.dialogue_form_lists={};self.dialogue_quests={};self.dialogue_topics={};self.dialogue_infos={};self.dialogue_reputation={};self.npc_items={};self.npc_classes={};self.npc_combat_styles={};self.npc_factions={};self.npc_records={};self.npc_races={};self.npc_armor={};self.npc_leveled_items=set();self.narrative_edids=set();self.nav_version=12;self.navi_header=None
        nav_found=False
        for r in walk(data):
            if r.typ=='NAVM' and not nav_found and not r.flags&0x20:
                nver=r.fields().get('NVER',b'')
                if len(nver)==4:self.nav_version=U('<I',nver)[0];nav_found=True
            if r.typ=='NAVI' and r.id==0x14B92 and r.path==((0,b'NAVI'),) and not r.flags&0x20:
                nver=r.fields().get('NVER',b'')
                if len(nver)==4:self.navi_header=(r.id,U('<I',nver)[0],r.version)
            if r.typ=='TES4':
                d=r.fields(); found_header=True
                if 'MAST' in d: raise ValueError('Expected a base master with no dependencies')
                if 'HEDR' in d: self.header_version=U('<f',d['HEDR'])[0]
            if r.typ=='INFO' and not r.flags&0x20 and not r.id>>24 and r.path and r.path[-1][0]==7:self.dialogue_infos[r.id]=r
            if r.typ in ('NPC_','QUST','DIAL','FACT','PACK') and not r.flags&0x20 and r.id>>24==0:
                d=r.fields();self.narrative_edids.add(string(d.get('EDID',b'')).casefold())
                if r.typ=='NPC_' and r.path==((0,b'NPC_'),):self.npc_records[r.id]=r
            if not r.flags&0x20 and r.id>>24==0 and r.path==((0,r.typ.encode()),):
                if r.typ in CATEGORIES:self.npc_items[r.id]=r
                if r.typ=='VTYP':self.npc_voice_types[r.id]=string(r.fields().get('EDID',b''));self.voice_type_records[r.id]=r
                if r.typ=='FLST':self.dialogue_form_lists[r.id]=frozenset(U('<I',b)[0] for t,b in fields(r.data()) if t=='LNAM' and len(b)==4)
                if r.typ=='QUST':self.dialogue_quests[r.id]=r
                if r.typ=='DIAL':self.dialogue_topics[r.id]=r
                if r.typ=='REPU':self.dialogue_reputation[r.id]=r
                if r.typ=='CLAS':self.npc_classes[r.id]=r
                if r.typ=='CSTY':self.npc_combat_styles[r.id]=r
                if r.typ=='FACT':self.npc_factions[r.id]=r
                if r.typ=='RACE':self.npc_races[r.id]=r
                elif r.typ=='ARMO':self.npc_armor[r.id]=r
                elif r.typ=='LVLI':self.npc_leveled_items.add(r.id)
            # Map markers live in placed REFR records, often in the persistent
            # cell. Use absolute positions, not the parent CELL identity.
            if r.typ=='REFR' and self.mojave and not r.flags&0x20 and not r.id>>24 and r.path[:2]==((0,b'WRLD'),(1,fid(self.mojave.id))) and (r.flags&COMP or b'XMRK' in r.raw):
                d=r.fields()
                if 'XMRK' in d and len(d.get('DATA',b''))>=24:
                    name=string(d.get('FULL',b'')).strip();x,y=U('<2f',d['DATA'])
                    if name and math.isfinite(x) and math.isfinite(y):self.mojave_markers.append((name,x,y))
            if r.typ not in BASE_TYPES|{'CELL','WRLD','LTEX','CLMT','LAND','TXST','WATR','LGTM','ECZN','ASPC','MUSC'} or r.flags&0x20: continue
            if r.id>>24: continue
            if r.typ=='LAND':
                if self.land_flags is None:
                    d=r.fields()
                    if all(k in d for k in ('VNML','VHGT','VCLR')):
                        self.land_flags=d.get('DATA',fid(7)); self.terrain_texture=U('<I',d['BTXT'])[0] if len(d.get('BTXT',b''))>=4 else None
                continue
            d=r.fields()
            if r.typ=='TXST':
                texture_sets[r.id]=string(d.get('TX00',b'')); continue
            if r.typ=='LTEX' and len(d.get('TNAM',b''))==4:links[r.id]=U('<I',d['TNAM'])[0]
            e=Entry(r.id,r.typ,string(d.get('EDID',b'')),string(d.get('FULL',b'')),string(d.get('MODL',b'')))
            self.entries[r.id]=e
            if r.typ=='LIGH':
                from lighting import parse_light
                light=parse_light(d)
                if light:self.lights[r.id]=light
            if r.typ=='WRLD' and e.edid.lower()=='wastelandnv': self.mojave=r; self.version=r.version
            if r.typ=='CELL' and self.mojave and r.path==((0,b'WRLD'),(1,fid(self.mojave.id))) and r.flags&PERSIST:self.mojave_persistent=r
            if r.typ=='CELL' and self.mojave and r.path[:2]==((0,b'WRLD'),(1,fid(self.mojave.id))) and tuple(k for k,_ in r.path)==(0,1,4,5) and len(d.get('XCLC',b''))>=8:
                self.mojave_cells[U('<ii',d['XCLC'])]=r
            if r.typ=='CELL' and d.get('DATA',b'\0')[0]&1 and tuple(k for k,_ in r.path)==(0,2,3) and e.edid:
                self.interiors[r.id]=r
        self.texture_sets=texture_sets
        for tex,link in links.items():
            path=texture_sets.get(link,'').replace('\\','/').strip('/').lower()
            if path.endswith('.dds'):self.landscape_paths[tex]=path if path.startswith('textures/') else 'textures/'+path
        if not found_header: raise ValueError('Not a TES4-format master')
        if not self.mojave: raise ValueError('Could not locate WastelandNV in the selected master')
    def coc_marker(self):
        matches=[e for e in self.entries.values() if e.typ=='STAT' and e.id>>24==0 and e.edid.lower()=='cocmarkerheading']
        if len(matches)!=1: raise ValueError('Expected one vanilla STAT COCMarkerHeading in FalloutNV.esm; cannot export a reliable arrival point.')
        return matches[0].id
    def search(self,query='',types=None):
        words=query.lower().split(); return sorted((e for e in self.entries.values() if (types is None or e.typ in types) and all(w in (e.label()+' '+e.name+' '+e.model).lower() for w in words)),key=lambda e:(e.edid.lower(),e.id))

@dataclass
class World:
    name:str='Dustwater Basin'; edid:str='NVFMT_Dustwater'; size:int=8; seed:int=42; relief:int=1000; heights:list|None=None; objects:list|None=None; texture:int=0; route:dict|None=None; paint:dict=field(default_factory=dict); roads:list=field(default_factory=list); water:dict=field(default_factory=dict); interiors:list=field(default_factory=list); navigation:dict=field(default_factory=dict); custom_records:dict=field(default_factory=dict); door_links:list=field(default_factory=list); arrival:dict=field(default_factory=dict); extra_gates:list=field(default_factory=list); world_slot:int=0; other_worlds:dict=field(default_factory=dict); cross_links:list=field(default_factory=list); next_world_slot:int=1; project_characters:dict=field(default_factory=dict); shared_bodies:dict=field(default_factory=dict); narrative:dict=field(default_factory=dict); original_areas:dict=field(default_factory=dict); export_exclusions:list=field(default_factory=list); runtime_results:list=field(default_factory=list); pbr_materials:dict=field(default_factory=dict); navi_export:bool=False; variant_assets:dict=field(default_factory=dict); global_textures:dict=field(default_factory=dict); texture_packs:list=field(default_factory=list); record_registry:dict=field(default_factory=dict); environment:dict=field(default_factory=dict); draft_anchor:bool=False; auto_navigation:bool=True; map_markers:dict=field(default_factory=dict); world_allocations:dict=field(default_factory=dict); size_y:int|None=None; construction_layers:dict=field(default_factory=dict)
    def __post_init__(self):
        if self.objects is None: self.objects=[]
        if self.size_y==self.size:self.size_y=None
        if isinstance(self.other_worlds,dict) and any(isinstance(v,dict) and 'size_y' not in v for v in self.other_worlds.values()):
            self.other_worlds={k:dict(v,size_y=None) if isinstance(v,dict) and 'size_y' not in v else v for k,v in self.other_worlds.items()}
        if self.heights is None: self.generate()
    @property
    def n(self): return self.size*32+1
    @property
    def height_cells(self): return self.size if self.size_y is None else self.size_y
    @property
    def ny(self): return self.height_cells*32+1
    @property
    def dimensions(self): return self.size,self.height_cells
    @property
    def extent(self): return self.size*4096,self.height_cells*4096
    def contains(self,x,y): return 0<=x<self.extent[0] and 0<=y<self.extent[1]
    def generate(self):
        if not all(type(v) is int and 1<=v<=MAX_WORLD_SIZE for v in self.dimensions) or not 0<=self.relief<=3000: raise ValueError('Size 1–64, relief 0–3000')
        rng=random.Random(self.seed); phases=[rng.uniform(0,math.tau) for _ in range(5)]; n=self.n; s=self.size*32
        self.heights=[]
        # Reuse separable terms; preserve operation order and seeded terrain.
        columns=[(x/s,.13*math.sin(x/s*8+phases[1])) for x in range(n)]
        for y in range(self.ny):
            row=[];b=y/(self.height_cells*32);curve=.12*math.sin(b*math.tau+phases[0]);ridge=math.cos(b*9+phases[2])
            for x,(a,amplitude) in enumerate(columns):
                valley=abs(a-.5-curve)
                shape=1.6*valley**1.4 + amplitude*ridge+.04*math.sin(a*26+b*17+phases[3])+.025*math.cos(b*40-a*27+phases[4])
                # Flat, blended arrival pad centered in cell 0,0.
                blend=min(1,max(0,(math.hypot(x-16,y-16)-5)/15)); blend=blend*blend*(3-2*blend)
                row.append(round((512+self.relief*shape*blend)/8))
            self.heights.append(row)
    def height(self,x,y):
        a=max(0,min(self.n-1,x/128)); b=max(0,min(self.ny-1,y/128)); i=min(self.n-2,int(a)); j=min(self.ny-2,int(b)); u=a-i; v=b-j
        h=self.heights; return 8*((1-u)*(1-v)*h[j][i]+u*(1-v)*h[j][i+1]+(1-u)*v*h[j+1][i]+u*v*h[j+1][i+1])
    def save(self,path):
        from world_allocation import ensure
        ensure(self,strict=False)
        from project_store import write,is_container
        if Path(path).suffix.lower()=='.ftt' or is_container(path):write(path,self.__dict__)
        else:Path(path).write_text(json.dumps(self.__dict__,separators=(',',':')),encoding='utf8')
    @classmethod
    def load(cls,path,*,paged_terrain=False):
        from project_store import read,is_container
        w=cls(**(read(path,paged_terrain=paged_terrain) if is_container(path) else json.loads(Path(path).read_text(encoding='utf8'))))
        from ftt.gameplay.alternate_start import repair
        w=repair(w)
        if paged_terrain:
            from paged_terrain import page_world
            page_world(w)
        return w
    def validate(self):
        from world_allocation import validate as validate_allocations
        validate_allocations(self)
        from ftt.projects.project_records import validate as validate_records
        validate_records(self.record_registry)
        from location_environment import validate as validate_environment
        validate_environment(self)
        if type(self.navi_export) is not bool or type(self.auto_navigation) is not bool:raise ValueError('Invalid project navigation export setting')
        from ftt.materials.pbr_materials import validate as validate_pbr
        validate_pbr(self)
        from ftt.materials.global_textures import validate as validate_globals
        validate_globals(self)
        from texture_packs import validate_ids
        validate_ids(self.texture_packs)
        from asset_variants import validate as validate_variants
        validate_variants(self)
        from runtime_verification import validate_results
        validate_results(self.runtime_results)
        if not isinstance(self.export_exclusions,list) or any(not isinstance(k,str) or not k for k in self.export_exclusions) or len(set(self.export_exclusions))!=len(self.export_exclusions):raise ValueError('Invalid export inclusion settings')
        from original_locations import validate_areas
        validate_areas(self)
        from original_scenery import validate as validate_scenery
        validate_scenery(self)
        from ftt.travel.original_home_links import validate as validate_home_links
        validate_home_links(self)
        from ftt.travel.map_markers import validate as validate_map_markers
        validate_map_markers(self)
        from narrative import validate as validate_narrative
        validate_narrative(self)
        from ftt.projects.project_characters import validate as validate_characters
        validate_characters(self)
        from ftt.characters.shared_bodies import validate as validate_bodies
        validate_bodies(self)
        if self.other_worlds or self.cross_links or self.world_slot or self.next_world_slot!=1:
            from multiworld import validate
            return validate(self)
        return self.validate_local()
    def validate_local(self):
        from construction_layers import validate as validate_layers
        validate_layers(self)
        for cell in self.interiors:validate_layers(cell)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',self.edid): raise ValueError('Editor ID must start with a letter, max 48 letters/digits/underscores.')
        if not self.name.strip() or len(z(self.name))>256: raise ValueError('Enter a world name (max 255 bytes).')
        if not all(type(v) is int and 1<=v<=MAX_WORLD_SIZE for v in self.dimensions) or len(self.heights)!=self.ny or any(len(r)!=self.n for r in self.heights): raise ValueError('Invalid terrain dimensions')
        from paged_terrain import PagedTerrain
        paged=isinstance(self.heights,PagedTerrain);previous=None
        for y,row in enumerate(self.heights):
            if paged:row=row.copy()
            for x,h in enumerate(row):
                if not isinstance(h,int) or abs(h)>100000: raise ValueError('Invalid terrain height')
                if x and not -128<=h-row[x-1]<=127: raise ValueError(f'Terrain slope exceeds LAND encoding at {x},{y}')
                if y and not -128<=h-previous[x]<=127: raise ValueError(f'Terrain slope exceeds LAND encoding at {x},{y}')
            previous=row
        from ftt.travel.arrival import validate as validate_arrival
        validate_arrival(self)
        from world_gates import validate_extra
        validate_extra(self)
        validate_paint(self)
        from roads import validate_saved_roads
        validate_saved_roads(self)
        from water import validate_water
        validate_water(self)
        from interiors import validate
        validate(self)
        from ftt.travel.door_network import validate as validate_door_network
        validate_door_network(self)
        from ftt.navigation.navigation import validate as validate_navigation
        validate_navigation(self)
        from world_records import validate as validate_custom_records
        validate_custom_records(self)
        from ftt.actors.actor_placement import validate as validate_actors
        validate_actors(self)
        if len(self.objects)>MAX_EXTERIOR_OBJECTS: raise ValueError(f'Outdoor area supports up to {MAX_EXTERIOR_OBJECTS:,} placed objects.')
        if any(not self.contains(o['x'],o['y']) for o in self.objects): raise ValueError('Exterior object outside the worldspace')
        slots=[o.get('slot') for o in self.objects]
        if any(type(s) is not int or not 0<=s<MAX_EXTERIOR_OBJECTS for s in slots) or len(set(slots))!=len(slots): raise ValueError('Invalid or duplicate exterior object slot')

def land_parts(w,cx,cy,texture,flags):
    x0=cx*32; y0=cy*32; h=w.heights; n=w.n; deltas=[]; normals=[]
    from paged_terrain import PagedTerrain
    if isinstance(h,PagedTerrain):
        # LAND needs one extra vertex beyond the cell for normals. Read the
        # small halo in row slices instead of paging each vertex repeatedly.
        left=max(0,x0-1);bottom=max(0,y0-1)
        rows=[h[y][left:min(n,x0+34)] for y in range(bottom,min(w.ny,y0+34))]
        def at(x,y):return rows[y-bottom][x-left]
        for y in range(y0,y0+33):
            for x in range(x0,x0+33):
                value=at(x,y);prev=at(x-1,y) if x>x0 else at(x,y-1) if y>y0 else value
                deltas.append(value-prev)
                dx=(at(min(n-1,x+1),y)-at(max(0,x-1),y))*8/(128*(2 if 0<x<n-1 else 1)); dy=(at(x,min(w.ny-1,y+1))-at(x,max(0,y-1)))*8/(128*(2 if 0<y<w.ny-1 else 1))
                norm=math.sqrt(dx*dx+dy*dy+1); normals.extend(round(127*t/norm) for t in (-dx,-dy,1))
    else:
        for y in range(y0,y0+33):
            for x in range(x0,x0+33):
                prev=h[y][x-1] if x>x0 else h[y-1][x] if y>y0 else h[y][x]
                deltas.append(h[y][x]-prev)
                dx=(h[y][min(n-1,x+1)]-h[y][max(0,x-1)])*8/(128*(2 if 0<x<n-1 else 1)); dy=(h[min(w.ny-1,y+1)][x]-h[max(0,y-1)][x])*8/(128*(2 if 0<y<w.ny-1 else 1))
                norm=math.sqrt(dx*dx+dy*dy+1); normals.extend(round(127*t/norm) for t in (-dx,-dy,1))
    parts=[('DATA',flags),('VNML',P('<3267b',*normals)),('VHGT',P('<f1089b3s',h[y0][x0],*deltas,b'\0'*3)),('VCLR',b'\xff'*3267)]
    parts.extend(layer_parts(w,cx,cy,texture))
    return parts

def decode_height(data):
    base=U('<f',data)[0]; d=U('<1089b',data,4); rows=[]
    for y in range(33):
        row=[]; prev=rows[y-1][0] if y else base
        for x in range(33): prev+=d[y*33+x]; row.append(prev)
        rows.append(row)
    return rows

def export(w:World,m:Master,path,*,_canonical=False,_skip_scenery=False,_voice_archive=False,_skip_registry=False):
    if _canonical:return _export_impl(w,m,path,_canonical=True,_skip_scenery=_skip_scenery,_voice_archive=_voice_archive,_skip_registry=_skip_registry)
    from world_allocation import ensure
    ensure(w)
    from ftt.navigation.automatic_navigation import prepare
    prepared,notes,warnings,count=prepare(w,m)
    from ftt.travel.map_markers import active as active_markers,merge_into as merge_markers
    if active_markers(prepared):
        path=Path(path)
        with tempfile.TemporaryDirectory(prefix='.ftt-map-',dir=path.parent) as stage:
            staged=Path(stage)/path.name
            report=_export_impl(prepared,m,staged,_skip_scenery=_skip_scenery,_voice_archive=_voice_archive,_skip_registry=_skip_registry)
            blob=merge_markers(staged.read_bytes(),prepared,m)
            from ftt.travel.map_markers import coverage_warnings
            issues=coverage_warnings(prepared)
            staged.write_bytes(blob);os.replace(staged,path)
        report.update(bytes=len(blob),records=dict(Counter(r.typ for r in walk(blob))),groups_and_records=node_count(blob)-1,map_markers=len(active_markers(prepared)))
        if issues:report["map_marker_warnings"]=issues
    else:report=_export_impl(prepared,m,path,_skip_scenery=_skip_scenery,_voice_archive=_voice_archive,_skip_registry=_skip_registry)
    if w.auto_navigation:
        from multiworld import worlds
        from ftt.navigation.navigation import authored_count
        exterior_count=sum(sum(bool(authored_count(v.navigation,*map(int,k.split(',')))) for k in v.navigation.get('cells',{})) for v in worlds(prepared).values() if v.navigation.get('export') and 'location:'+str(v.world_slot) not in w.export_exclusions)
        report['automatic_navigation']={'interiors':count,'exterior_cells':exterior_count,'changes':notes}
        if warnings:report.setdefault('navigation_door_warnings',[]).extend(warnings)
    # Original arrivals need review in manual navigation mode too.
    from ftt.navigation.original_nav_check import inspect
    try:rows=inspect(w,m)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        rows=[];report['original_navigation_warnings']=['Original-game arrival inspection unavailable: '+str(exc)]
    if rows:
        report['original_navigation']=rows
        issues=[f"{r['label']}: {r['status']}. {r['scope']}" for r in rows if not r['mesh']]
        if issues:report['original_navigation_warnings']=issues
    for row in report.get('interior_navigation',[]):
        if row.get('step_seam_warning'):
            report.setdefault('navigation_door_warnings',[]).append(f"{row['cell']}: stair/step seams disconnect the exported navigation ({row['regions']} exact regions vs {row['draft_regions']} draft regions). Review Navigation and stitch continuous geometry before relying on NPC traversal.")
    return report


def _export_impl(w:World,m:Master,path,*,_canonical=False,_skip_scenery=False,_voice_archive=False,_skip_registry=False):
    if w.export_exclusions and not _canonical:
        from export_selection import selected,excluded,strip_exteriors
        v,warnings=selected(w,m);path=Path(path)
        with tempfile.TemporaryDirectory(prefix='.ftt-selection-',dir=path.parent) as tmp:
            staged=Path(tmp)/path.name
            report=_export_impl(v,m,staged,_skip_scenery=_skip_scenery,_voice_archive=_voice_archive)
            slots={int(k.split(':')[1]) for k in w.export_exclusions if k.startswith('location:') and k.count(':')==1}
            if slots:staged.write_bytes(strip_exteriors(staged.read_bytes(),report,slots,w))
            os.replace(staged,path)
        report.update(export_exclusions=list(w.export_exclusions),export_warnings=warnings)
        return report
    if not _canonical and not _voice_archive and __import__('ftt.narrative.dialogue_voice', fromlist=["*"]).has_audio(w):raise ValueError("Voiced dialogue requires full mod archive or native/MO2 publishing to include audio.")
    if (w.record_registry or __import__('location_environment').has_assignments(w)) and not (_canonical or _skip_registry):
        from ftt.projects.project_records import merge_into
        path=Path(path)
        if path.suffix.lower()!='.esp':raise ValueError('Project Record Studio changes require ESP export.')
        # Keep the destination untouched until the complete combined plugin validates.
        with tempfile.TemporaryDirectory(prefix='.ftt-records-',dir=path.parent) as stage:
            staged=Path(stage)/path.name
            report=_export_impl(w,m,staged,_skip_scenery=_skip_scenery,_voice_archive=_voice_archive,_skip_registry=True)
            blob=merge_into(staged.read_bytes(),w,m);staged.write_bytes(blob);os.replace(staged,path)
        report.update(bytes=len(blob),records=dict(Counter(r.typ for r in walk(blob))),groups_and_records=node_count(blob)-1,project_records=len(w.record_registry.get('patch',{}).get('edits',[])))
        return report
    if w.global_textures and not (_canonical or _voice_archive):raise ValueError('Global textures require full ZIP or MO2/native publishing.')
    if w.variant_assets and not (_canonical or _voice_archive):raise ValueError('Project variants require full ZIP or MO2/native publishing.')
    if w.pbr_materials and not (_canonical or _voice_archive):raise ValueError('PBR projects require Export mod archive (ZIP) or full native or MO2 publishing.')
    if (w.project_characters or w.shared_bodies) and not _canonical:raise ValueError('Character projects require Export mod archive (ZIP) to include meshes and textures.')
    from narrative import populated,merge_into as merge_narrative
    from original_scenery import edits as scenery_edits,merge_into as merge_scenery
    if (populated(w) or (scenery_edits(w) and not _skip_scenery)) and not _canonical:
        from copy import copy
        path=Path(path)
        if path.suffix.lower()!='.esp':raise ValueError('NPC, quest and original scenery projects require ESP export')
        w.validate();base=copy(w);base.narrative={};base.navi_export=False;base._export_script_original_ids=__import__('ftt.gameplay.script_references', fromlist=["*"]).original_ids(w);base._export_dialogue_dependencies=__import__('ftt.narrative.dialogue_conditions', fromlist=["*"]).required_refs(w);base._export_npc_items=__import__('ftt.actors.npc_inventory', fromlist=["*"]).required_ids(w);base._export_npc_factions=__import__('ftt.actors.npc_factions', fromlist=["*"]).required_ids(w);base._export_npc_classes=__import__('ftt.actors.npc_stats', fromlist=["*"]).required_ids(w);base._export_npc_styles=__import__('ftt.actors.npc_behavior', fromlist=["*"]).required_ids(w);base._export_npc_cells={p["cell"] for d in w.narrative.get("npcs",{}).values() if (p:=d.get("placement")) and p["world"]==-1} | __import__('ftt.actors.npc_schedule', fromlist=["*"]).original_ids(w)
        base._resident_patrols=w.narrative.get('resident_patrols',{})
        base._export_persistent_npc_cells=__import__("original_locations").persistent_npc_cells(w)
        with tempfile.TemporaryDirectory(prefix='.nvfmt-story-',dir=path.parent) as stage:
            staged=Path(stage)/path.name;report=_export_impl(base,m,staged,_skip_scenery=True,_voice_archive=_voice_archive,_skip_registry=True);blob=staged.read_bytes()
            if populated(w):blob=merge_narrative(blob,w,m)
            if scenery_edits(w) and not _skip_scenery:
                blob=merge_scenery(blob,w,m)
                from ftt.navigation.automatic_navigation import original_home_doors
                blob,issues=original_home_doors(blob,w)
                if issues:report.setdefault('navigation_door_warnings',[]).extend(issues)
            if w.navi_export:
                from ftt.navigation.native_nav_publish import finalize
                blob=finalize(blob,m,report)
            elif report.get('navigation_preflight'):
                from ftt.navigation.nav_finalize import audit_plugin
                report['navigation_preflight']=audit_plugin(blob)
            staged.write_bytes(blob);os.replace(staged,path)
        report.update(bytes=len(blob),records=dict(Counter(r.typ for r in walk(blob))),groups_and_records=node_count(blob)-1)
        from ftt.actors.npc_schedule import warnings as schedule_warnings
        report["npc_schedule_warnings"]=[f"{d['name']}: {msg}" for d in w.narrative.get("npcs",{}).values() if d.get("schedule") for msg in schedule_warnings(d,w,m)]
        return report
    if not _canonical:
        from world_allocation import needs_relocation
        if needs_relocation(w):
            from multiworld_export import export_project
            return export_project(w,m,path)
    w.validate_local() if _canonical else w.validate(); path=Path(path); ext=path.suffix.lower()
    from dlc import dependencies, translate_plugin, master_names
    NAMES=master_names(m)
    source_paths={Path(p).resolve() for p,_ in getattr(m,'location_sources',[])} | {Path(p).resolve() for p in getattr(m,'sources',{0:m.path}).values()}
    if path.resolve() in source_paths or path.name.casefold() in {p.name.casefold() for p in source_paths}:raise ValueError('Refusing to overwrite or shadow an indexed source plugin: '+path.name)
    from world_records import attach, merge
    m=attach(w,m)
    from water import validate_water,cell_key
    water_ids=validate_water(w)
    if any(t not in m.entries or m.entries[t].typ!='WATR' for t in water_ids):raise ValueError('Selected water type is not a loaded WATR record')
    slots,pinned=dependencies(w,m,with_prefix=True)
    if ext not in ('.esp','.esm'): raise ValueError('Choose .esp or .esm')
    from world_gates import gates,has_gates,gate_ids,gate_view
    if has_gates(w) and ext!='.esp': raise ValueError('A route overrides original-game records; export as ESP, not ESM.')
    if any(e.edid.lower()==w.edid.lower() for e in m.entries.values()): raise ValueError('World Editor ID already exists in FalloutNV.esm')
    ver=m.version; wid=0x01000800; pcid=0x01000801
    def r(t,i,parts,flags=0): return record(t,i,parts,flags,ver)
    tex=w.texture or m.terrain_texture or 0
    if w.paint and not tex:raise ValueError('Choose a base landscape texture before exporting paint.')
    if any(t not in m.entries or m.entries[t].typ!='LTEX' for t in validate_paint(w)):raise ValueError('Painted texture is not a vanilla LTEX')
    if tex and (tex not in m.entries or m.entries[tex].typ!='LTEX'): raise ValueError('Selected texture is not a vanilla LTEX')
    mf=m.mojave.fields(); wp=[('EDID',z(w.edid)),('FULL',z(w.name)),('PNAM',P('<H',0))]
    for k in ('CNAM','NAM2','NAM3'):
        if k in mf: wp.append((k,mf[k]))
    wp += [('NAM4',P('<f',-14000)),('DNAM',P('<ff',512,-14000)),('MNAM',P('<iihhhh',w.size*4096,w.height_cells*4096,0,w.height_cells-1,w.size-1,0)),('ONAM',P('<fff',1,0,0))]
    if 'INAM' in mf: wp.append(('INAM',mf['INAM']))
    wp += [('DATA',b'\x33'),('NAM0',P('<ff',0,0)),('NAM9',P('<ff',w.size*4096,w.height_cells*4096))]
    for k in ('ZNAM','NNAM','XNAM'):
        if k in mf: wp.append((k,mf[k]))
    wr=r('WRLD',wid,wp); blocks=defaultdict(lambda:defaultdict(list)); obj_by=defaultdict(list); persistent=[]; top=[]; route_parts=[]; vanilla_world=[]; source_groups={}
    from ftt.travel.door_network import teleport_fields
    door_fields=teleport_fields(w,m)
    for obj in w.objects:
        base=int(obj['base']); e=m.entries.get(base)
        from ftt.actors.actor_placement import placeable,reference_type
        if not e or not placeable(e): raise ValueError('Invalid object base ID')
        x,y=float(obj['x']),float(obj['y']); scale=float(obj.get('scale',1)); angle=float(obj.get('angle',0)); off=float(obj.get('offset',0)); ax=float(obj.get('angle_x',0)); ay=float(obj.get('angle_y',0))
        if not all(map(math.isfinite,(x,y,scale,angle,off,ax,ay))) or not(0<=x<w.size*4096 and 0<=y<w.height_cells*4096 and .01<=scale<=10): raise ValueError('Invalid object transform')
        slot=int(obj['slot']);
        if not 0<=slot<MAX_EXTERIOR_OBJECTS: raise ValueError('Invalid object slot')
        parts=[('NAME',fid(base)),('XSCL',P('<f',scale))]
        xtel=door_fields.get((-1,slot))
        if xtel:
            if e.typ!='DOOR':raise ValueError('Only doors can have teleport links')
            parts.append(('XTEL',xtel))
        parts.append(('DATA',P('<6f',x,y,w.height(x,y)+off,math.radians(ax),math.radians(ay),math.radians(angle))))
        (persistent if xtel else obj_by[int(x//4096),int(y//4096)]).append(r(reference_type(e.typ),exterior_reference_id(slot),parts,PERSIST if xtel else 0))
    for slot,q,gate_arrival in gates(w):
        gw=gate_view(w,q,gate_arrival); exterior=q.get('kind')=='mojave'; cid=int(q['cell']); base=int(q['door']); source=getattr(m,'mojave_persistent',None) if exterior else m.interiors.get(cid); e=m.entries.get(base)
        if not source or source.id!=cid or not e or e.typ!='DOOR': raise ValueError('Route requires a valid original-game location and DOOR base')
        x,y,zz,a=map(float,(q['x'],q['y'],q['z'],q['angle'])); a=math.radians(a)
        if not all(map(math.isfinite,(x,y,zz,a))): raise ValueError('Invalid door coordinates')
        from ftt.travel.arrival import anchor,landing,vanilla_landing
        a_id,b_id=gate_ids(slot); nx,ny,off,facing,_=anchor(gw); nz=w.height(nx,ny)+off; na=math.radians(facing); lx,ly,lz,la=landing(gw); suffix=f"_{slot:03}" if slot else ""
        def door(i,name,pos,rot,dest,arr,arot):
            return r('REFR',i,[('EDID',z(name)),('NAME',fid(base)),('XTEL',P('<I6fI',dest,*arr,0,0,arot,0)),('DATA',P('<6f',*pos,0,0,rot))],PERSIST)
        # Arrival positions are offset along the facing axis; verify against the chosen door mesh in game.
        a_ref=door(a_id,w.edid+'_Entrance'+suffix,(x,y,zz),a,b_id,(lx,ly,lz),math.radians(la))
        back=vanilla_landing(q);b_ref=door(b_id,w.edid+'_Exit'+suffix,(nx,ny,nz),na,a_id,back[:3],back[5])
        persistent.append(b_ref)
        bucket=source_groups.setdefault(cid,(source,exterior,defaultdict(dict)))
        bucket[2][8][a_id]=a_ref
        if not exterior:
            from vanilla_interior import moved_records
            for kind,raw in moved_records(m,q):bucket[2][kind][next(walk(raw)).id]=raw
    for cid,(source,exterior,children) in source_groups.items():
        override=record('CELL',cid,source.data(),source.flags&~COMP,source.version)
        records=[override,group(6,cid,*(group(kind,cid,*refs.values()) for kind,refs in sorted(children.items())))]
        if exterior:
            original=m.mojave
            vanilla_world=[record('WRLD',original.id,original.data(),original.flags&~COMP,original.version),group(1,original.id,*records)]
        else:route_parts.append((U('<I',source.path[1][1])[0],U('<I',source.path[2][1])[0],records))
    if w.interiors or route_parts:
        from interiors import build
        top.append(build(w,m,r,persistent,route_parts,door_fields))
    # Keep the COC marker in the named exterior CELL's own reference group,
    # rather than the separate world persistent cell, for cell-local lookup.
    # Resolve the canonical marker base from the installed master.
    from ftt.travel.arrival import landing
    marker_base=m.coc_marker(); marker_x,marker_y,marker_z,marker_angle=landing(w); marker_cell=(int(marker_x//4096),int(marker_y//4096))
    marker_id=0x01000804
    obj_by[marker_cell].append(r('REFR',marker_id,[('EDID',z(w.edid+'_ArrivalMarker')),('NAME',fid(marker_base)),('DATA',P('<6f',marker_x,marker_y,marker_z,0.,0.,math.radians(marker_angle)))]))
    from ftt.navigation.navigation import export_meshes, nav_id, parts as nav_parts
    navs=export_meshes(w)
    persistent_cell=r('CELL',pcid,[('DATA',b'\x00')],PERSIST)
    for y in range(w.height_cells):
        for x in range(w.size):
            cid=terrain_cell_id(x,y); lid=cid+1
            water=w.water.get(cell_key(x,y)); cp=[('EDID',z(f'{w.edid}_Arrival' if (x,y)==marker_cell else f'{w.edid}_C{x:02}_{y:02}')),('DATA',b'\x02' if water else b'\x00'),('XCLC',P('<iiI',x,y,0))]
            if water:
                cp.append(('XCLW',P('<f',water['height'])))
                if water['type']:cp.append(('XCWT',fid(water['type'])))
            cell=r('CELL',cid,cp)
            land=r('LAND',lid,land_parts(w,x,y,tex,m.land_flags or fid(7)))
            nav=[r('NAVM',nav_id(x,y),nav_parts(w,x,y,navs[x,y],getattr(m,'nav_version',12)))] if (x,y) in navs else []
            child=group(6,cid,group(9,cid,land,*nav,*obj_by[x,y])); blocks[x//32,y//32][x//8,y//8].extend([cell,child])
    world_children=[persistent_cell]
    if persistent: world_children.append(group(6,pcid,group(8,pcid,*persistent)))
    for (bx,by),subs in sorted(blocks.items()):
        world_children.append(group(4,P('<hh',by,bx),*(group(5,P('<hh',sy,sx),*cells) for (sx,sy),cells in sorted(subs.items()))))
    top.append(group(0,'WRLD',*vanilla_world,wr,group(1,wid,*world_children))); body=b''.join(top)
    header=r('TES4',0,[('HEDR',P('<fII',m.header_version,node_count(body),max(0x4000,max((rec.id&0xffffff)+1 for rec in walk(body) if rec.id>>24==1)))),('CNAM',z('FTT ModTool')),('SNAM',z('Experimental new world: '+w.edid)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1 if ext=='.esm' else 0)
    blob=header+body; report=validate_plugin(blob,w,m)
    if _canonical:
        report['_pinned_master_prefix']=pinned
        return blob,slots,report
    from interiors import cell_id
    door_cells={cell_id(c):c for c in w.interiors if c.get('navigation_export') and c.get('navigation_door_links')}
    exterior_doors=bool(w.navigation.get('export') and w.navigation.get('door_links'))
    if exterior_doors or door_cells:
        from ftt.navigation.nav_doors import annotate,verify
        blob,report['navigation_door_warnings']=annotate(blob,{wid} if exterior_doors else set(),door_cells)
        report['bytes']=len(blob)
    blob=translate_plugin(blob,slots,custom_ids={int(n) for n in w.custom_records}|__import__('ftt.actors.actor_placement', fromlist=["*"]).ids(w),names=NAMES)
    blob=merge(blob,w,slots)
    if exterior_doors or door_cells:
        verify(blob)
    from ftt.navigation.interior_nav_export import enabled as interior_nav_enabled
    if navs or interior_nav_enabled(w):
        from ftt.navigation.nav_finalize import audit_plugin
        report['navigation_preflight']=audit_plugin(blob)
    if w.custom_records:
        report.update(bytes=len(blob),records=dict(Counter(r.typ for r in walk(blob))),groups_and_records=node_count(blob)-1,custom_objects=len(w.custom_records),masters=[NAMES[s] for s in slots])
    if len(slots)>1:
        report.update(bytes=len(blob),masters=[NAMES[s] for s in slots]); report['arrival_marker']['form_id']=f'{(len(slots)<<24)|0x804:08X}'
    if w.navi_export:
        from ftt.navigation.native_nav_publish import finalize
        blob=finalize(blob,m,report)
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_bytes(blob); os.replace(tmp,path)
    return report


def build_mod_files(w:World,m:Master,plugin):
    """Build a complete mod in a caller-owned staging directory, for ZIP or a deployment backend."""
    from copy import copy
    from world_allocation import ensure
    ensure(w)
    source=w;warnings=[]
    if w.export_exclusions:
        from export_selection import selected
        w,warnings=selected(w,m)
    from ftt.gameplay.alternate_start import repair,startup_quest
    w=repair(w)
    startup=startup_quest(w)
    w.validate();plugin=Path(plugin)
    from portable_release import plugin_name_ok
    plugin_name_ok(plugin.name)
    from ftt.projects.project_characters import active_drafts
    active=active_drafts(w)
    if len(active)!=len(w.project_characters):
        w=copy(w);w.project_characters=active
    base=copy(w);base.project_characters={};base.shared_bodies={}
    report=export(base,m,plugin,_voice_archive=True);assets={}
    if startup:report["new_game_startup"]=startup
    from ftt.actors.npc_placement import placement_warnings
    if placement_notes:=placement_warnings(w,m):report["npc_placement_warnings"]=placement_notes
    if w.project_characters:
        from ftt.projects.project_characters import merge_into
        blob,assets=merge_into(plugin.read_bytes(),w,m);plugin.write_bytes(blob)
        report.update(bytes=len(blob),records=dict(Counter(r.typ for r in walk(blob))),groups_and_records=node_count(blob)-1,characters=len(w.project_characters),character_assets=len(assets))
    from ftt.characters.shared_bodies import merge_assets
    merge_assets(w,assets)
    if w.shared_bodies:report.update(shared_bodies=len(w.shared_bodies),shared_body_assets=sum(len(d['assets']) for d in w.shared_bodies.values()),shared_outfit_assets=sum(len(d.get('outfit_assets',{})) for d in w.shared_bodies.values()))
    from ftt.narrative.dialogue_voice import assets as voice_assets
    audio,voice_warnings=voice_assets(w,m,plugin.read_bytes(),plugin.name)
    assets.update(audio)
    from ftt.materials.pbr_materials import merge_assets as merge_pbr
    from asset_variants import merge_assets as merge_variants
    merge_variants(w,assets)
    merge_pbr(w,assets)
    from ftt.materials.global_textures import merge_assets as merge_globals
    merge_globals(w,assets)
    if w.global_textures:report['global_textures']=len(w.global_textures)
    if w.texture_packs:report['texture_pack_dependencies']=list(w.texture_packs)
    if w.variant_assets:report["variant_assets"]=len(w.variant_assets)
    if w.pbr_materials:report["pbr_materials"]=len(w.pbr_materials)
    if audio or voice_warnings:report.update(voice_assets=sum(p.endswith('.wav') for p in audio),lip_assets=sum(p.endswith('.lip') for p in audio),voice_warnings=voice_warnings)
    if source.export_exclusions:
        from export_selection import excluded,strip_exteriors
        slots={int(k.split(':')[1]) for k in source.export_exclusions if k.startswith('location:') and k.count(':')==1}
        if slots:plugin.write_bytes(strip_exteriors(plugin.read_bytes(),report,slots,source))
        report.update(export_exclusions=list(source.export_exclusions),export_warnings=warnings)
    if w.navi_export:
        from ftt.navigation.nav_finalize import audit_plugin
        report['navigation_preflight']=audit_plugin(plugin.read_bytes())
    from ftt.characters.character_exclusion import audit,direct_exclusions
    report["excluded_character_overrides"]=audit(source,plugin.read_bytes(),assets) if direct_exclusions(source) else []
    return report,assets


def export_archive(w:World,m:Master,path):
    """Create an installable mod archive with the plugin at the virtual Data root."""
    path=Path(path)
    if path.suffix.lower()!='.zip': raise ValueError('Choose a .zip archive')
    if not w.export_exclusions:w.validate()
    from multiworld import project_has_gates,project_edid
    plugin_name=project_edid(w)+('.esp' if project_has_gates(w) or w.other_worlds or w.project_characters or w.record_registry or __import__("location_environment").has_assignments(w) or __import__("narrative").populated(w) or __import__("original_scenery").edits(w) else '.esm')
    if plugin_name.lower() in {'falloutnv.esm','deadmoney.esm','honesthearts.esm','oldworldblues.esm','lonesomeroad.esm','gunrunnersarsenal.esm','caravanpack.esm','classicpack.esm','mercenarypack.esm','tribalpack.esm'}:
        raise ValueError('Choose an Editor ID that does not match an official game master')
    # Reject Windows device names before staging any plugin on any platform.
    from portable_release import plugin_name_ok, manifest, verify_archive
    plugin_name_ok(plugin_name)
    with tempfile.TemporaryDirectory(prefix='.nvfmt-',dir=path.parent) as stage:
        plugin=Path(stage)/plugin_name
        report,assets=build_mod_files(w,m,plugin)
        from mo2_resources import digest
        package_manifest=manifest(plugin,assets)
        archive=Path(stage)/'package.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zf:
            zf.write(plugin,arcname=plugin_name)
            for asset,raw in assets.items():zf.writestr(asset,raw)
        verify_archive(archive,package_manifest)
        package_manifest['archive_sha256']=digest(archive)
        os.replace(archive,path)
    return {**report,'plugin':plugin_name,'archive_bytes':path.stat().st_size,'package_manifest':package_manifest}

def validate_plugin(blob,w,m):
    recs=list(walk(blob)); ids=[r.id for r in recs if r.id]; counts=Counter(r.typ for r in recs)
    if len(ids)!=len(set(ids)): raise ValueError('Duplicate FormID')
    from world_gates import gates,gate_ids,gate_view,has_gates
    routes=list(gates(w))
    if counts['WRLD']!=1+any(q.get('kind')=='mojave' for _,q,_ in routes) or counts['LAND']!=w.size*w.height_cells or counts['CELL']!=w.size*w.height_cells+1+len({q['cell'] for _,q,_ in routes})+len(w.interiors): raise ValueError('Unexpected record totals')
    header=recs[0].fields(); expected=U('<I',header['HEDR'],4)[0]
    if expected!=node_count(blob)-1: raise ValueError('HEDR count mismatch')
    known=set(ids)|set(m.entries); by_id={r.id:r for r in recs}
    for rec in recs:
        d=rec.fields()
        if rec.typ=='CELL' and rec.id>>24==1 and 'XCLC' in d:
            from water import cell_key
            x,y=U('<ii',d['XCLC']);water=w.water.get(cell_key(x,y))
            if bool(d['DATA'][0]&2)!=bool(water):raise ValueError('Water flag round trip failed')
            if water and (d.get('XCLW')!=P('<f',water['height']) or d.get('XCWT')!=(fid(water['type']) if water['type'] else None)):raise ValueError('Water cell round trip failed')
            if not water and ('XCLW' in d or 'XCWT' in d):raise ValueError('Unexpected water data')
        if rec.typ=='LAND':
            if [k for k,_ in rec.path] != [0,1,4,5,6,9]: raise ValueError('LAND has wrong group nesting')
            cellid=U('<I',rec.path[-1][1])[0]; x,y=U('<ii',by_id[cellid].fields()['XCLC']);
            if cellid!=terrain_cell_id(x,y):raise ValueError('LAND parent cell identity mismatch')
            expected_layers=layer_parts(w,x,y,w.texture or m.terrain_texture or 0)
            actual_layers=[(k,v) for k,v in fields(rec.data()) if k in ('BTXT','ATXT','VTXT','VTEX')]
            if actual_layers!=expected_layers:raise ValueError('LAND texture layer round trip failed')
            if decode_height(d['VHGT'])!=[row[x*32:x*32+33] for row in w.heights[y*32:y*32+33]]: raise ValueError('VHGT round trip failed')
        if rec.typ in ('REFR','ACHR','ACRE'):
            if U('<I',d['NAME'])[0] not in known: raise ValueError('Unresolved base')
            if 'XTEL' in d and U('<I',d['XTEL'])[0] not in ids: raise ValueError('Unresolved teleport')
    for slot,q,gate_arrival in routes:
        from ftt.travel.arrival import anchor,landing,vanilla_landing
        gw=gate_view(w,q,gate_arrival);refs={r.id:r for r in recs};a,b=(refs.get(i) for i in gate_ids(slot))
        if not a or not b or any(r.typ!='REFR' or not r.flags&PERSIST for r in (a,b)):raise ValueError('Missing persistent gate references')
        cid=int(q['cell']);source=m.mojave_persistent if q.get('kind')=='mojave' else m.interiors[cid]
        if a.path!=source.path+((6,fid(cid)),(8,fid(cid))) or b.path!=((0,b'WRLD'),(1,fid(0x01000800)),(6,fid(0x01000801)),(8,fid(0x01000801))):raise ValueError('Gate reference group mismatch')
        if refs[cid].data()!=source.data():raise ValueError('Original CELL override changed')
        if q.get('kind')=='mojave' and refs[m.mojave.id].data()!=m.mojave.data():raise ValueError('Original WRLD override changed')
        for src,dest in ((a,b),(b,a)):
            if src.fields().get('NAME')!=fid(int(q['door'])) or U('<I',src.fields()['XTEL'])[0]!=dest.id:raise ValueError('Gate connection not reciprocal')
        x,y,off,angle,_=anchor(gw);lx,ly,lz,la=landing(gw)
        if b.fields()['DATA']!=P('<6f',x,y,w.height(x,y)+off,0,0,math.radians(angle)) or a.fields()['XTEL']!=P('<I6fI',b.id,lx,ly,lz,0,0,math.radians(la),0):raise ValueError('Gate landing transform mismatch')
        if b.fields()['XTEL']!=P('<I6fI',a.id,*vanilla_landing(q),0):raise ValueError('Vanilla return landing transform mismatch')
        from vanilla_interior import moved_records
        for kind,raw in moved_records(m,q):
            expected_ref=next(walk(raw));actual=refs.get(expected_ref.id)
            if not actual or actual.path!=source.path+((6,fid(cid)),(kind,fid(cid))) or actual.data()!=expected_ref.data() or actual.flags!=expected_ref.flags:raise ValueError('Original reference move validation failed')
    interior_nav_reports=[]
    if w.interiors:
        from interiors import verify_export
        interior_nav_reports=verify_export(w,m,recs)
    if w.door_links:
        from ftt.travel.door_network import verify as verify_doors
        verify_doors(w,m,recs)
    if w.navigation.get('export'):
        from ftt.navigation.navigation import verify_records
        verify_records(w,recs)
    markers=[r for r in recs if r.typ=='REFR' and r.id==0x01000804]
    if len(markers)!=1: raise ValueError('Missing arrival marker')
    marker=markers[0]; md=marker.fields()
    from ftt.travel.arrival import landing
    ax,ay,az,aa=landing(w); ac=terrain_cell_id(int(ax//4096),int(ay//4096))
    if U('<I',md['NAME'])[0]!=m.coc_marker() or [k for k,_ in marker.path]!=[0,1,4,5,6,9] or any(label!=fid(ac) for _,label in marker.path[-2:]): raise ValueError('Arrival marker is not linked to the named arrival cell')
    mx,my,mz,rx,ry,rz=U('<6f',md['DATA'])
    if any(abs(a-b)>0.02 for a,b in zip((mx,my,mz,rz),(ax,ay,az,math.radians(aa)))): raise ValueError('Invalid arrival marker position')
    return {**({'interior_navigation':interior_nav_reports} if interior_nav_reports else {}),'arrival_marker':{'form_id':f'{marker.id:08X}','base_id':f'{m.coc_marker():08X}','position':[mx,my,mz]},'records':dict(counts),'groups_and_records':expected,'bytes':len(blob),'arrival':w.edid+'_Arrival','route':has_gates(w),'gate_count':len(routes),'validation':'Internal structural checks passed; not an engine or xEdit validation.'}
