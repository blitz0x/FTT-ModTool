"""Read-only world actor assembly; bounded asynchronous cache, separate from scenery IDs."""
from collections import OrderedDict
from copy import copy, deepcopy
from itertools import product
import math

MIN_PIXELS=18
MAX_VISIBLE=8
MAX_CACHE=24
MAX_GEOMETRY=650000
MAX_TEXTURES=192*1024*1024


def shared_assets(world):
    # Only shared-path assets affect another actor; private bundles must never
    # leak across NPC identities. Keep encoded data references, not copies.
    result={}
    for d in world.shared_bodies.values():result.update(d.get('assets',{}));result.update(d.get('outfit_assets',{}))
    for d in world.project_characters.values():
        for kind,sig,raw in d.get('rows',[]):
            if kind=='shared':result[sig]=raw
            elif kind=='shared_mesh':result[sig[1]]=raw
    return result


def assemble(index,root,master,world,key,shared=None):
    from ftt.characters.character_workshop import Character
    from meshes import MeshLibrary,normalize
    from ftt.projects.project_npc_characters import key as identity, row_for, configure
    from ftt.projects.project_characters import restore,dec
    from ftt.characters.character_preview import load_pieces, combine, outfits, outfit_for
    from dlc import NAMES
    actor=world.narrative['npcs'][key]
    if actor.get('owner'):
        if actor['kind']=='CREA' and actor.get('model'):
            return MeshLibrary(root).load(actor['model'],character_preview=True)
        if actor['kind']!='NPC_':raise ValueError('Spawn marker')
        row=index.winners.get(tuple(actor['definition']))
        if not row:raise ValueError('Actor model unavailable')
        k=identity(key)
        c=Character(index,row,MeshLibrary(root))
    else:
        k=identity(key);c=configure(Character(index,row_for(index,world,k),MeshLibrary(root),project_template=True),world,master,k)
    c.facegen_preview=True;c.facegen_basis_preview='Race + NIF';c.facegen_color_preview=False
    d=world.project_characters.get(k)
    if d:restore(c,d)
    # Use the same primary body outfit selection as Character Workshop. Resolve
    # official DLC armor via owner identity, never the template's local index.
    candidates=outfits(c)
    from narrative import state
    for item in state(world)['npcs'][key].get('inventory') or []:
        n=item['item'];owner=NAMES[n>>24].lower()
        if not n>>24:continue
        row=index.winners.get((owner,n&0xffffff))
        if row and row.typ=='ARMO':
            outfit=outfit_for(c,row)
            if outfit:candidates.append(outfit)
    outfit=next((o for o in sorted(candidates,key=lambda o:(not bool(o.flags&4),o.label.casefold())) if o.flags&4),None)
    from ftt.characters.outfit_fit import isolated
    personal_body=isolated(c) or bool(c.outfit_corrections)
    overlay=shared if shared is not None else shared_assets(world)
    class PreviewLibrary(MeshLibrary):
        def read_asset(self,path):
            path=normalize(path)
            # Individual body/outfit shaping is baked from base geometry, not
            # layered on top of globally baked NIFs. Avoid double deformation.
            if path in overlay and (not personal_body or not path.endswith('.nif')):return dec(overlay[path])
            return super().read_asset(path)
    pieces,notes=load_pieces(c,outfit,True,library=PreviewLibrary(root))
    if not any(p.label=='Head' for p in pieces) or not any(p.label=='Upper body' or p.label.startswith('Inventory outfit:') for p in pieces):
        raise ValueError('Incomplete head or body assets')
    if outfit and not any(p.label.startswith('Inventory outfit:') for p in pieces):raise ValueError('Carried outfit mesh unavailable')
    mesh,_,more=combine(c,pieces,True)
    if not mesh or not mesh.vertices or not mesh.faces:raise ValueError('No assembled actor geometry')
    if not all(math.isfinite(x) for pair in mesh.bounds for x in pair):raise ValueError('Invalid actor bounds')
    # Character Workshop's front camera yaw is relative to the camera's -Y
    # view; game heading zero points +Y. Align that front to +Y.
    from ftt.characters.character_camera import mesh_front
    yaw=mesh_front(mesh)
    mesh.world_heading_offset=(yaw-180)%360
    # Keep the authored proportions/scale. Anchor the lowest model point to
    # the placement Z, not the midpoint of the character preview camera.
    low=mesh.bounds[2][0];mesh.vertices=[(x,y,z-low) for x,y,z in mesh.vertices];mesh.__dict__.pop('bounds',None)
    mesh.world_preview_notes=tuple(notes+more)
    return mesh


def transform(mesh,p,z):
    return (p['x'],p['y'],z,(p['angle']+getattr(mesh,'world_heading_offset',0))%360,1.,0.,0.)


def screen_bounds(mesh,t,cam,cut_z=None):
    from ftt.construction.construction import rotate_vertex
    x,y,z,angle,*_=t
    pts=[]
    for v in product(*mesh.bounds):
        a,b,c=rotate_vertex(v,z=angle);pts.append((x+a,y+b,z+c))
    if cut_z is not None:
        if min(p[2] for p in pts)>cut_z:return None
        pts=[(x,y,min(z,cut_z)) for x,y,z in pts]
    proj=[cam.project(*p) for p in pts]
    return (min(p[0] for p in proj),min(p[1] for p in proj),max(p[0] for p in proj),max(p[1] for p in proj),min(p[2] for p in proj))


def visible(p,z,cam):
    sx,sy,_=cam.project(p['x'],p['y'],z)
    margin=max(30,200*cam.scale*max(1,cam.exaggeration))
    return -margin<=sx<=cam.width+margin and -margin<=sy<=cam.height+margin


class PreviewCache:
    """Only UI thread touches cache/Tk. At most one queued assembly per editor."""
    def __init__(self,app,redraw):
        self.app=app;self.redraw=redraw;self.cache=OrderedDict();self.pending=None;self.timer=None;self.source=None;self.active_keys=();self.budget_skips=set()
    def close(self):
        if self.timer is not None:self.app.after_cancel(self.timer);self.timer=None
        if self.pending:self.pending[2].cancel();self.pending=None
        self.cache.clear()
    def begin_frame(self,keys):
        keys=tuple(keys)
        if keys!=self.active_keys:
            for key in self.budget_skips:self.cache.pop(key,None)
            self.budget_skips.clear();self.active_keys=keys
    def get(self,world,key,d,shared=None):
        from ftt.projects.project_npc_characters import design, key as identity
        a=self.app;m=a.game_master
        if m is None:return None,'Game assets not loaded'
        if d.get('kind') in ('LVLN','LVLC'):return None,'Leveled spawn'
        index_service=a.record_index_service
        # Startup already prewarms the index. Do not synchronously index on a frame.
        future=index_service.future
        source=(m,index_service.key)
        if source!=self.source:self.cache.clear();self.budget_skips.clear();self.source=source
        if future is None or (index_service.key and index_service.key[0][0].resolve()!=m.path.resolve()):
            a.prewarm_records();future=index_service.future
            self.source=(m,index_service.key)
        if future is None:return None,'Record index unavailable'
        if not future.done():
            self.wake();return None,'Indexing actors'
        if future.exception():return None,'Record index unavailable'
        sig=(design(d),world.project_characters.get(identity(key)),shared if shared is not None else shared_assets(world))
        cached=self.cache.get(key)
        if cached and cached[0]==sig:
            self.cache.move_to_end(key);return cached[1:]
        if self.pending is None:
            snap=copy(world);snap.narrative={'npcs':{key:deepcopy(d)}};snap.project_characters={identity(key):sig[1]} if sig[1] else {}
            root=getattr(m,'data_dir',m.path.parent)
            job=a.mesh_executor.submit(assemble,future.result(),root,m,snap,key,sig[2])
            self.pending=(key,sig,job,self.source);self.wake()
        return None,'Loading model'
    def wake(self):
        if self.timer is None:self.timer=self.app.after(100,self.poll)
    def poll(self):
        self.timer=None
        if self.pending:
            key,sig,job,source=self.pending
            if not job.done():self.wake();return
            self.pending=None
            if source==self.source and source==(self.app.game_master,self.app.record_index_service.key):
                try:mesh=job.result();msg=''
                except Exception as exc:mesh=None;msg=(str(exc).splitlines() or [type(exc).__name__])[0][:180]
                if mesh is not None and (len(mesh.vertices)+len(mesh.faces)>MAX_GEOMETRY or sum(len(b) for b in (*mesh.textures.values(),*mesh.normal_textures.values()))>MAX_TEXTURES):
                    mesh=None;msg='Actor exceeds preview memory budget'
                self.cache[key]=(sig,mesh,msg);self.cache.move_to_end(key)
                self.budget_skips.discard(key)
                def sizes():
                    ms=[v[1] for v in self.cache.values() if v[1] is not None]
                    return sum(len(m.vertices)+len(m.faces) for m in ms),sum(len(b) for m in ms for b in (*m.textures.values(),*m.normal_textures.values()))
                while len(self.cache)>MAX_CACHE or (len(self.cache)>1 and (lambda s:s[0]>MAX_GEOMETRY or s[1]>MAX_TEXTURES)(sizes())):
                    old=next((k for k in self.cache if k not in self.active_keys),None)
                    if old is not None:self.cache.pop(old);self.budget_skips.discard(old);continue
                    # Do not continually reload and evict the same visible actors.
                    # A priority/visibility change permits another attempt.
                    self.cache[key]=(sig,None,'Model cache budget • marker');self.budget_skips.add(key);break
        self.redraw()


def scene_rows(cache,world,loc,cam,selected=None,cut_z=None,actors=None):
    from ftt.actors.npc_placement import local_actors
    if cam.scale*128*max(1,cam.exaggeration)<MIN_PIXELS:cache.begin_frame(());return [],{}
    rows=[];messages={};candidates=[]
    for key,d,p in (local_actors(world,loc) if actors is None else actors):
        z=p['z']+(world.height(p['x'],p['y']) if loc[1]==-1 else 0)
        if (cut_z is not None and z>cut_z) or not visible(p,z,cam):continue
        sx,sy,_=cam.project(p['x'],p['y'],z)
        candidates.append((key!=selected,(sx-cam.width/2)**2+(sy-cam.height/2)**2,key,d,p,z))
    candidates=sorted(candidates)[:MAX_VISIBLE];cache.begin_frame(k for _,__,k,*_ in candidates)
    shared=shared_assets(world) if candidates else {}
    for _,__,key,d,p,z in candidates:
        mesh,msg=cache.get(world,key,d,shared)
        if mesh is None:messages[key]=msg;continue
        t=transform(mesh,p,z);bounds=screen_bounds(mesh,t,cam,cut_z)
        if bounds:rows.append((key,mesh,t,bounds))
    return rows,messages
