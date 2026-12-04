"""GECK-style diffuse material passes. Geometry stays cached between camera edits.
UVs are world-space so repeated textures do not restart at cell boundaries.
"""
from meshes import Mesh
from copy import copy
from landscape import swatch

TILE_UNITS=256  # measured against vanilla: NVForever docs/spec-notes/world.md

def material_meshes(mesh,world,base,materials,colors):
    """materials maps LTEX -> (resolved DDS path, raw bytes) for supported textures.
    Missing textures use material swatches. Alpha matches exported sequential LAND layers.
    """
    if not hasattr(mesh,'material_ids'):
        mesh.material_ids={int(t) for x,y,z in mesh.vertices for t in world.paint.get(str(int(y/128)*world.n+int(x/128)),{})}
    ids=sorted(mesh.material_ids-{base})
    # Per visible region and material readiness; brush edits invalidate the parent mesh.
    key=(base,tuple((t,materials.get(t,(None,None))[0],id(materials.get(t,(None,None))[1]),tuple(colors.get(t) or swatch(t))) for t in [base]+ids))
    if getattr(mesh,'material_key',None)==key:return mesh.material_passes
    layout=getattr(mesh,'_terrain_layout',None)
    if layout is not None and layout.get('material_key')==key:
        passes=[]
        for template in layout['material_templates']:
            m=copy(template);m.vertices=mesh.vertices;m.lighting_source=mesh;passes.append(m)
        mesh.material_key=key;mesh.material_passes=passes
        return passes
    weights=getattr(mesh,'paint_weights',None)
    if weights is None:weights=[world.paint.get(str(int(y/128)*world.n+int(x/128)),{}) for x,y,z in mesh.vertices]
    uv=[(x/TILE_UNITS,-y/TILE_UNITS) for x,y,z in mesh.vertices]
    passes=[]
    for t in [base]+ids:
        overlay=t!=base
        path,raw=materials.get(t,(None,None))
        m=Mesh(mesh.vertices,mesh.faces,uv)
        m.overlay=overlay
        m.lighting_source=mesh  # use full terrain normals even at sparse overlay edges
        if raw:
            m.parts=[(0,len(m.faces),path)];m.textures={path:raw};rgb=(.96,.96,.96)
        else:rgb=tuple(c/255 for c in (colors.get(t) or swatch(t)))
        m.colors=[rgb]*len(m.vertices)
        if overlay:
            k=str(t);m.alphas=[p.get(k,0)/max(1,255-sum(v for q,v in p.items() if int(q)>t and int(q)!=base)) for p in weights]
            # Zero-alpha triangles do not contribute to the result. Retain any
            # triangle touching a painted vertex for exact interpolated edges.
            m.faces=[f for f in mesh.faces if any(m.alphas[i]>0 for i in f)]
            if raw:m.parts=[(0,len(m.faces),path)]
        if layout is not None:m._terrain_arrays={}
        passes.append(m)
    if layout is not None:
        # Templates contain only immutable topology/material data; never retain a prior height mesh.
        templates=[]
        for m in passes:
            t=copy(m);t.vertices=[];t.lighting_source=None;templates.append(t)
        layout.update(material_key=key,material_templates=templates)
    mesh.material_key=key;mesh.material_passes=passes
    return passes


def texture_preview(renderer,path,raw,size=160):
    """Render one unlit DDS tile, independent of terrain lighting and paint."""
    from viewport import Camera
    if not renderer.texture(path,raw,landscape=True):raise ValueError('Unsupported DDS')
    # Top-down camera with a quad sized to cover the full viewport exactly.
    c=Camera(width=size,height=size,extent=1,pitch=90,yaw=0,exaggeration=1)
    c.zoom=size*1.42/max(1,size-48)
    m=Mesh([(-.5,-.5,0),(.5,-.5,0),(.5,.5,0),(-.5,.5,0)],[(0,1,2),(0,2,3)],[(0,1),(1,1),(1,0),(0,0)])
    m.colors=[(1.,1.,1.)]*4;m.unlit=True;m.parts=[(0,2,path)];m.textures={path:raw}
    previous=renderer.textured
    try:
        renderer.textured=True;renderer.begin(c);renderer.draw(m,terrain=True)
        return renderer.image(size,size)
    finally:renderer.textured=previous
