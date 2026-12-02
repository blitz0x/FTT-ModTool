"""Bounded model-based assembly thumbnail with explicit origin fallbacks."""
from mesh_view import world_vertices, projected_faces
from viewport import Camera

MAX_MODELS=24
MAX_FACES=3500
MAX_VERTICES=12000


def draw(canvas,prefab,review,mesh_for):
    mapping={(r['base'],r['source'].casefold(),r['edid'].casefold(),r['type']):r['resolved'] for r in review}
    geometry=[];points=[];bounds=[];budget=MAX_FACES;vertices=MAX_VERTICES
    for i,o in enumerate(prefab['objects']):
        base=mapping[(o['base'],o['source'].casefold(),o['edid'].casefold(),o['type'])]
        origin=(o['x'],o['y'],o['z']);bounds.append(origin)
        mesh=mesh_for(base) if base is not None and i<MAX_MODELS else None
        if mesh and len(mesh.faces)<=budget and len(mesh.vertices)<=vertices and mesh.vertices and mesh.faces:
            vs=world_vertices(mesh,o,o['z']);geometry.append((mesh,vs));bounds.extend(vs);budget-=len(mesh.faces);vertices-=len(vs)
        else:points.append((origin,base is None))
    w=max(1,canvas.winfo_width());h=max(1,canvas.winfo_height());camera=Camera(width=w,height=h,exaggeration=1,zoom=1.45)
    ranges=[(min(v[i] for v in bounds),max(v[i] for v in bounds)) for i in range(3)]
    camera.x,camera.y,camera.z=((a+b)/2 for a,b in ranges);camera.extent=max(32,*(b-a for a,b in ranges))
    faces=[]
    for mesh,vs in geometry:faces.extend(projected_faces(mesh,vs,camera,MAX_FACES))
    for _,tri,col in sorted(faces,key=lambda f:f[0],reverse=True):canvas.create_polygon(*[v for p in tri for v in p[:2]],fill=col,outline='')
    for origin,missing in points[:512]:
        x,y=camera.project(*origin)[:2];canvas.create_rectangle(x-3,y-3,x+3,y+3,outline='#ef7474' if missing else '#79b7d6')
    canvas.create_text(5,5,anchor='nw',text=f'{len(geometry)} models · {len(points)} origin markers',fill='#a4b2c0')
    return len(geometry),len(points)
