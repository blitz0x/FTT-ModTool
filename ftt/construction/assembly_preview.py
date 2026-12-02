"""Live rigid-assembly preview, using the exact placement transform."""
from reference_scene import group_objects
from placement import ghost_gl
from mesh_view import projected_faces, world_vertices

MAX_MODELS=128
MAX_FACES=24000
SOFTWARE_FACES=6000


def preview_rows(editor,anchor):
    if not anchor or not getattr(editor,'reference_group',None):return [],None
    try:items=group_objects(editor,anchor,'interior')
    except ValueError as e:return [],str(e)
    rows=[];budget=MAX_FACES
    for i,o in enumerate(items):
        mesh=editor.app.scene_mesh_for(o['base']) if i<MAX_MODELS else None
        if mesh and len(mesh.faces)<=budget:
            rows.append((o,mesh));budget-=len(mesh.faces)
        else:rows.append((o,None))
    return rows,None


def draw_gl(renderer,rows):
    for o,mesh in rows:
        if mesh:ghost_gl(renderer,mesh,o,o['offset'])


def draw_overlay(canvas,camera,rows,error,software=False):
    if error:
        canvas.create_text(12,62,anchor='nw',text=error,fill='#f28c87',tags='reference_group');return
    if not rows:return
    budget=SOFTWARE_FACES;faces=[];proxies=[]
    for o,mesh in rows:
        if mesh and not software:continue
        if mesh and len(mesh.faces)<=budget:
            fs=projected_faces(mesh,world_vertices(mesh,o,o['offset']),camera,budget)
            faces.extend(fs);budget-=len(fs)
        else:proxies.append(o)
    for _,tri,_ in sorted(faces,key=lambda f:f[0],reverse=True):
        canvas.create_polygon(*[v for p in tri for v in p[:2]],fill='#82c5f4',stipple='gray50',outline='',tags='reference_group')
    for o in proxies[:512]:
        x,y=camera.project(o['x'],o['y'],o['offset'])[:2]
        canvas.create_rectangle(x-5,y-5,x+5,y+5,outline='#82c5f4',dash=(3,2),tags='reference_group')
    label=f'{len(rows)} objects · click to place'
    if proxies:label+=f' · {len(proxies)} marker previews (loading or render budget)'
    canvas.create_text(12,62,anchor='nw',text=label,fill='#82c5f4',tags='reference_group')
