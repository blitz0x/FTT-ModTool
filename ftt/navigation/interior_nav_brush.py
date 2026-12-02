"""Direct viewport navigation painting: detached stroke, depth-aware picking.
Paint the foremost navigation surface, not furniture collision geometry.
"""
import math
import struct
from collections import defaultdict
from ftt.navigation.interior_navigation import signature, unpack_draft
from ftt.navigation.nav_paint_stroke import clipped_samples


class TrianglePicker:
    def __init__(self, triangles, camera, cut_z=None):
        self.bins=defaultdict(list);self.triangles=[];self.width=camera.width;self.height=camera.height
        for i,tri in enumerate(triangles):
            if cut_z is not None:
                from vanilla_interior import clip_triangles
                pieces=clip_triangles(tri,[(0,1,2)],cut_z) if max(p[2] for p in tri)>cut_z else (tri,)
            else:pieces=(tri,)
            for piece in pieces:
                a,b,c=[camera.project(*p) for p in piece]
                denom=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
                if abs(denom)<1e-9:continue
                lo=[max(0,math.floor(min(p[k] for p in (a,b,c)))) for k in (0,1)]
                hi=[min(limit,math.ceil(max(p[k] for p in (a,b,c)))) for k,limit in enumerate((self.width,self.height))]
                if any(x>y for x,y in zip(lo,hi)):continue
                row=(i,a,b,c,denom)
                for x in range(lo[0]//32,hi[0]//32+1):
                    for y in range(lo[1]//32,hi[1]//32+1):self.bins[x,y].append(row)
    def pick(self,x,y):
        best=None
        for i,a,b,c,denom in self.bins.get((int(x)//32,int(y)//32),()):
            u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/denom
            v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/denom;w=1-u-v
            if min(u,v,w)<-1e-7:continue
            hit=(u*a[2]+v*b[2]+w*c[2],i)
            if best is None or hit<best:best=hit
        return None if best is None else best[1]


def connectivity(raw):
    """Exact float32 full-edge adjacency, matching native exporter semantics.
    Invalid edges are not treated as usable connections. No runtime reachability claim.
    """
    edges=defaultdict(list);links={};invalid=set();seen={}
    for i,f in enumerate(unpack_draft(raw)['faces']):
        if not f[3]:continue
        a,b,c=pts=tuple(struct.unpack('<3f',struct.pack('<3f',*p)) for p in f[:3]);links[i]=[]
        key=tuple(sorted(pts))
        if key in seen:invalid.update((i,seen[key]))
        seen[key]=i
        if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<=0:invalid.add(i)
        for a,b in zip(pts,pts[1:]+pts[:1]):edges[tuple(sorted((a,b)))].append((i,a,b))
    for rows in edges.values():
        if len(rows)==2:
            (i,a,b),(j,c,d)=rows
            if a==d and b==c and i!=j:links[i].append(j);links[j].append(i)
            else:invalid.update((i,j))
        elif len(rows)>2:invalid.update(r[0] for r in rows)
    labels={};sizes=[]
    for i in links:
        if i in labels:continue
        label=len(sizes);labels[i]=label;stack=[i];count=0
        while stack:
            n=stack.pop();count+=1
            for j in links[n]:
                if j not in labels:labels[j]=label;stack.append(j)
        sizes.append(count)
    main=max(range(len(sizes)),key=sizes.__getitem__) if sizes else None
    return labels,sizes,main,invalid


def camera_key(view):
    c=view.camera
    return (c.x,c.y,c.z,c.yaw,c.pitch,c.zoom,c.width,c.height,c.extent,c.exaggeration,view.cut_z())


def begin(view,event):
    c=view.cell();raw=(c or {}).get('navigation');app=view.app
    if not view.show_navmesh.get():view.info.set('Enable the navmesh floor overlay before painting.');return
    if not raw or raw['source']!=signature(c):view.info.set('Generate or regenerate navigation before painting.');return
    win=getattr(app,'interior_navigation_window',None)
    if app.history_pending is not None or (win and (win.job or win.paint_stroke)):
        view.info.set('Finish the other navigation edit first.');return
    from ftt.navigation.interior_nav_overlay import LIFT
    triangles=[tuple((p[0],p[1],p[2]+LIFT) for p in f[:3]) for f in unpack_draft(raw)['faces']]
    view._nav_brush=dict(raw=raw,world=app.world,slot=view.cell_slot,world_slot=app.world.world_slot,states=list(raw['states']),value=str(view.nav_brush_state.get()),last=(event.x,event.y),token=object(),revision=0,revision_at_start=app.workspace_revision,key=camera_key(view),picker=TrianglePicker(triangles,view.camera,view.cut_z()),changed=set())
    view.drag=('navpaint',);segment(view,event)


def valid(view):
    p=view._nav_brush;c=view.cell();app=view.app
    return bool(p and c and app.world is p['world'] and app.world.world_slot==p['world_slot'] and view.cell_slot==p['slot'] and c.get('navigation') is p['raw'] and app.history_pending is None and app.workspace_revision==p['revision_at_start'] and camera_key(view)==p['key'] and view.tool.get()=='NavPaint' and view.show_navmesh.get())


def segment(view,event):
    if not valid(view):cancel(view);return
    p=view._nav_brush;picker=p['picker'];dirty=False
    for x,y in clipped_samples(p['last'],(event.x,event.y),picker.width,picker.height):
        i=picker.pick(x,y)
        if i is not None and p['states'][i]!=p['value']:
            p['states'][i]=p['value'];p['changed'].add(i);dirty=True
    p['last']=(event.x,event.y)
    if dirty:
        p['revision']+=1;view.info.set(f"Painting {len(p['changed'])} triangles — release to save; Esc cancels.");view.schedule()


def cancel(view):
    if not getattr(view,'_nav_brush',None):return
    view._nav_brush=None
    if view.drag and view.drag[0]=='navpaint':view.drag=None
    view.schedule()


def end(view,event):
    if event is not None:segment(view,event)
    p=view._nav_brush;ok=valid(view);cancel(view)
    if not ok or not p['changed']:return
    c=view.cell();app=view.app
    app.snapshot_fields('Paint interior navigation in 3D',('interiors',))
    c['navigation']=dict(p['raw'],states=''.join(p['states']))
    app.finish_edit();app.dirty=True;app.queue_project_autosave()
    win=getattr(app,'interior_navigation_window',None)
    if win and win.world is app.world and win.slot==view.cell_slot:win.refresh()
    view.info.set(f"Painted {len(p['changed'])} triangles. Ctrl+Z to undo.");view.schedule()


def landing_warning(cache,pose):
    """Check authored arrival against the actual draft, including blocked faces.
    This is stricter than the exporter's nearby-triangle fallback; not a collision test.
    """
    from ftt.navigation.interior_nav_doors import Endpoint,locate
    raw=cache['raw'];labels,sizes,main,invalid=cache['diagnostics'];pos=tuple(pose[:3])
    memo=cache.setdefault('landing_warnings',{})
    if pos not in memo:
        data=cache.get('landing_draft')
        if data is None:data=cache['landing_draft']=unpack_draft(raw)
        result=locate(Endpoint((),'',pos),data,labels)
        if result.region is None:warning=result.status
        elif result.triangle in invalid:warning='Invalid landing triangle'
        elif result.region!=main:warning='Landing outside largest region'
        else:warning=None
        memo[pos]=warning
    return memo[pos]
