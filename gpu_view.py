"""OpenGL world and thumbnail rendering while retaining the existing editor camera."""
import math, time, tkinter as tk
from bisect import bisect_left,bisect_right
from meshes import Mesh
from viewport import Camera, terrain_sample_step
from landscape import vertex_color,preview_weights
from terrain_visual import material_meshes

def terrain_mesh(world,cam,color,bounds,cache=None,paint_colors=None,*,interactive=False,weights_cache=None,layout_cache=None,sampling_state=None):
    corners=[]
    for sx,sy in ((0,0),(cam.width,0),(0,cam.height),(cam.width,cam.height)):
        o,d=cam.ray(sx,sy)
        for z in bounds:
            t=(z-o[2])/d[2];corners.append((o[0]+t*d[0],o[1]+t*d[1]))
    limit=world.n-1
    x0=max(0,math.floor(min(p[0] for p in corners)/128)-2);x1=min(limit,math.ceil(max(p[0] for p in corners)/128)+2)
    y0=max(0,math.floor(min(p[1] for p in corners)/128)-2);y1=min(world.ny-1,math.ceil(max(p[1] for p in corners)/128)+2)
    step=terrain_sample_step(cam,world,max(x1-x0,y1-y0),128,sampling_state)
    def samples(a,b,limit=limit):
        if b<a:return []
        a=max(0,a//step*step);b=min(limit,(b+step-1)//step*step)
        return sorted(set(range(a,b+1,step))|{b})
    # Retain the existing padded region as long as it still covers the view
    # at the requested resolution. Avoid rebuilding at every tile boundary.
    if cache is not None:
        for key,m in reversed(list(cache.items())):
            ax,bx,ay,by,st=key
            if st==step and ax<=x0<=x1<=bx and ay<=y0<=y1<=by:return m
    # Quantize the visible region to reduce rebuilds during orbit/pan.
    tile=16*step
    x0=max(0,(x0//tile)*tile-tile);y0=max(0,(y0//tile)*tile-tile)
    x1=min(limit,((x1+tile-1)//tile)*tile+tile);y1=min(world.ny-1,((y1+tile-1)//tile)*tile+tile)
    key=(x0,x1,y0,y1,step)
    if cache is not None and key in cache:return cache[key]
    layout=layout_cache.get(key) if layout_cache is not None else None
    if layout is None:
        xs,ys=samples(x0,x1),samples(y0,y1,world.ny-1);n=len(xs);f=[]
        for j in range(len(ys)-1):
            for i in range(n-1):
                a=j*n+i;f.extend(((a,a+1,a+n+1),(a,a+n+1,a+n)))
        weights=weights_cache.get(key) if weights_cache is not None else None
        if weights is None:
            if not world.paint:weights=[{}]*(len(xs)*len(ys))
            else:weights=[preview_weights(world,i,j,step) for j in ys for i in xs]
            if weights_cache is not None:
                if len(weights_cache)>=4:weights_cache.pop(next(iter(weights_cache)))
                weights_cache[key]=weights
        layout={'xs':xs,'ys':ys,'faces':f,'weights':weights,'ids':{int(t) for p in weights for t in p},'arrays':{}}
        if layout_cache is not None:
            if len(layout_cache)>=4:layout_cache.pop(next(iter(layout_cache)))
            layout_cache[key]=layout
    xs,ys,f,weights=(layout[k] for k in ('xs','ys','faces','weights'));h=world.heights
    from paged_terrain import PagedTerrain
    get=h.get if isinstance(h,PagedTerrain) else lambda i,j:h[j][i]
    old=layout.get('vertices');dirty=layout.pop('dirty',None)
    if old is None:v=[(i*128,j*128,get(i,j)*8) for j in ys for i in xs]
    elif dirty is None:v=old
    else:
        v=old.copy();a,b,c,d=dirty
        for jy in range(bisect_left(ys,b),bisect_right(ys,d)):
            j=ys[jy]
            for ix in range(bisect_left(xs,a),bisect_right(xs,c)):
                i=xs[ix];v[jy*len(xs)+ix]=(i*128,j*128,get(i,j)*8)
    layout['vertices']=v
    m=Mesh(v,f);m.paint_weights=weights;m.material_ids=layout['ids'];m._terrain_layout=layout;m._terrain_arrays=layout['arrays']
    # The editor's elevation palette has an equivalent vectorized path; other
    # callers retain the general callback and dependency-free fallback.
    from terrain_render_fast import terrain_colors
    m.colors=terrain_colors(m,color,paint_colors or {})
    if m.colors is None:m.colors=[tuple(int(c[k:k+2],16)/255 for k in (1,3,5)) for c in (vertex_color(world,int(x/128),int(y/128),color(z/8),paint_colors or {},weights=w) for (x,y,z),w in zip(v,weights))]
    if cache is not None:
        if len(cache)>=4:cache.pop(next(iter(cache)))
        cache[key]=m
    return m

def draw_world(view,canvas,world,selected,color,wire):
    r=view.renderer;cam=view.camera
    t0=time.perf_counter()
    m=terrain_mesh(world,cam,color,view.bounds,view.terrain_cache,getattr(view,'paint_colors',{}),interactive=getattr(view,'sculpting',False),weights_cache=getattr(view,'terrain_weights_cache',None),layout_cache=view.terrain_layout_cache,sampling_state=view.terrain_sampling);view.gpu_terrain=m
    scene=[(m,None,0)];view.objects=[];proxies=[]
    models={}
    for i,o in view.frame_rows:
        z=world.height(o['x'],o['y'])+o['offset'];p=cam.project(o['x'],o['y'],z)
        if o['base'] not in models:models[o['base']]=view.mesh_for(o['base'])
        mesh=models[o['base']]
        if mesh:
            b=mesh.bounds;radius=max(abs(t) for pair in b for t in pair)*o['scale']*cam.scale*max(1,cam.exaggeration)*2
            if p[0]+radius<0 or p[1]+radius<0 or p[0]-radius>cam.width or p[1]-radius>cam.height:continue
            if radius>=3 or i in view.active_selection:scene.append((mesh,(o['x'],o['y'],z,o['angle'],o['scale'],o.get('angle_x',0),o.get('angle_y',0)),i+1));continue
        if -20<=p[0]<=cam.width+20 and -20<=p[1]<=cam.height+20:proxies.append((i,p))
    # Generated doors have their own saved route transforms, not editable object indices.
    # Use a separate stable picking ID range for route-owned objects.
    from world_gates import generated_exterior_objects
    for o in generated_exterior_objects(world):
        if o['base'] not in models:models[o['base']]=view.mesh_for(o['base'])
        mesh=models[o['base']]
        if not mesh:continue
        z=world.height(o['x'],o['y'])+o['offset'];p=cam.project(o['x'],o['y'],z)
        radius=max(abs(t) for pair in mesh.bounds for t in pair)*o['scale']*cam.scale*max(1,cam.exaggeration)*2
        if p[0]+radius<0 or p[1]+radius<0 or p[0]-radius>cam.width or p[1]-radius>cam.height:continue
        scene.append((mesh,(o['x'],o['y'],z,o['angle'],o['scale'],0,0),o['slot']+1))
    base=getattr(view,'land_base',0) or world.texture
    if not hasattr(m,'material_ids'):
        m.material_ids={int(t) for x,y,z in m.vertices for t in world.paint.get(str(int(y/128)*world.n+int(x/128)),{})}
    material_ids=([base]+sorted(m.material_ids-{base})) if base else []
    materials={};missing=[]
    if material_ids and r.textured and getattr(view,'land_textured',True) and not wire:
        for tex in material_ids:
            path,raw,msg=getattr(view,'land_for',lambda t:(None,None,'Unavailable'))(tex)
            if raw and r.texture(path,raw,landscape=True):materials[tex]=(path,raw)
            else:missing.append(msg or f'DDS unsupported: {path}')
    view.land_status=(f'{len(materials)}/{len(material_ids)} landscape textures ready'+(' • '+missing[0] if missing else '')) if material_ids and r.textured and getattr(view,'land_textured',True) and not wire else 'Landscape material colors'
    # The original opaque terrain remains the picking geometry. Paint passes are visual only.
    passes=material_meshes(m,world,base,materials,getattr(view,'paint_colors',{})) if materials else [m]
    t1=time.perf_counter();r.begin(cam,wire)
    # Terrain meshes are immutable per update. Discard obsolete GPU arrays now
    # that the renderer context is current, rather than accumulating each dab.
    active=[m,*passes];active_ids={id(x) for x in active}
    for old in getattr(view,'gpu_terrain_drawn',[]):
        if id(old) not in active_ids:r.forget_mesh(old)
    view.gpu_terrain_drawn=active
    from lighting import sources,configure_exterior
    items=sources(getattr(view,'light_master',None),[o for _,o in view.frame_rows],lambda o:world.height(o['x'],o['y'])+o['offset'],getattr(view,'ghost',None))
    view.light_status=configure_exterior(r,cam,items,night=getattr(view,'light_ambient',1.)<1.,enabled=getattr(view,'light_enabled',False),wire=wire)
    if view.light_status=='Lighting preview unavailable':raise RuntimeError('Lighting shader unavailable: '+str(getattr(r,'light_error','unknown error')))
    for mesh in passes:
        if mesh.faces:r.draw(mesh,terrain=True)
    for mesh,t,i in scene[1:]:
        if mesh.faces:r.draw(mesh,t,selected=i-1 in view.active_selection or i-1==getattr(view,'generated_selection',None))
    # Actor meshes participate in the same depth buffer as terrain/scenery.
    # They are deliberately not assigned scenery picking IDs.
    npc_rows=getattr(view,'npc_models',lambda w,c:[])(world,cam)
    for key,mesh,t,b in npc_rows:r.draw(mesh,t)
    water_faces=0
    if world.water and getattr(view,'show_water',True) and not wire:
        from water import water_mesh
        key=tuple((k,v['height']) for k,v in sorted(world.water.items()))
        if getattr(view,'water_key',None)!=key:view.water_geometry=water_mesh(world);view.water_key=key
        water=view.water_geometry
        if water.faces:r.draw(water,terrain=True);water_faces=len(water.faces)
    if getattr(view,"ghost",None):
        from placement import ghost_gl
        o=view.ghost;ghost_gl(r,view.mesh_for(o["base"]),o,world.height(o["x"],o["y"])+o["offset"])
    t2=time.perf_counter()
    if not view.direct:
        data=r.image(cam.width,cam.height);t3=time.perf_counter()
        if getattr(view,'gpu_image',None) is None:view.gpu_image=tk.PhotoImage(master=canvas,data=data,format='PPM')
        else:view.gpu_image.configure(data=data,format='PPM')
        canvas.create_image(0,0,anchor='nw',image=view.gpu_image,tags='gpu_scene')
    else:t3=t2
    view.gpu_scene=scene
    t4=time.perf_counter();view.gpu_stats=(1000*(t1-t0),1000*(t2-t1),1000*(t3-t2),0 if view.direct else 1000*(t4-t3),water_faces+sum(len(m.faces) for _,m,_,_ in npc_rows)+sum(len(m.faces) for m in passes)+sum(len(m.faces) for m,_,_ in scene[1:]))
    for i,(x,y,_) in proxies:
        rr=7;canvas.create_polygon(x,y-rr*2,x+rr,y-rr,x,y,x-rr,y-rr,fill='#ffd78b' if i in view.active_selection else '#c3cbd4',outline='#202831',tags=f'obj:{i}');view.objects.append((i,x,y-rr,rr*1.5))

def pick(view,x,y):
    cam=view.camera;r=view.renderer
    if not 0<=x<cam.width or not 0<=y<cam.height:return None
    # Render a depth-tested color-ID pass only when the user clicks.
    r.begin(cam,pick=True)
    for mesh,t,i in view.gpu_scene:
        if mesh.faces:r.draw(mesh,t,pick=i)
    i=r.pixel(int(x),int(y),cam.height);return i-1 if i else None

def model_image(renderer,mesh,cam):
    renderer.begin(cam);renderer.draw(mesh);return renderer.image(cam.width,cam.height)

def thumbnail(renderer,mesh,w=144,h=112):
    b=mesh.bounds;cam=Camera(exaggeration=1,width=w,height=h);cam.x,cam.y,cam.z=((a+c)/2 for a,c in b);cam.extent=max(1,*(c-a for a,c in b));cam.zoom=1.65
    return model_image(renderer,mesh,cam)
