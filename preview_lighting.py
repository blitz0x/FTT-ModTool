"""Per-viewport, preview-only diffuse lighting. No game or project mutation."""
import math

PRESETS=('Default','Studio','Soft','Directional','Flat','Game')
DIRECTIONS={'Front':(0.,1.,.65),'Front left':(1.,1.,.65),'Front right':(-1.,1.,.65),'Left':(1.,0.,.65),'Right':(-1.,0.,.65),'Back':(0.,-1.,.65),'Above':(0.,0.,1.)}
BRIGHTNESSES=('50%','75%','100%','125%','150%','175%','200%')
DEFAULT=('Studio','100%','Front left')


def validated(value):
    if not isinstance(value,(tuple,list)) or len(value)!=3:return DEFAULT
    p,b,d=value
    return (p if p in PRESETS else DEFAULT[0],b if b in BRIGHTNESSES else DEFAULT[1],d if isinstance(d,str) and d in DIRECTIONS else DEFAULT[2])


def lighting_shade(normal,settings):
    """Approximate fill + directional key; retain signed surface direction."""
    p,b,d=settings
    intensity=int(b[:-1])/100
    if p=='Flat':return intensity
    x,y,z=normal;length=math.sqrt(x*x+y*y+z*z)
    if p=='Default':
        return intensity*(.48+.52*abs((x*.35-y*.45+z*.82)/max(1e-9,length)))
    a,k={'Studio':(.72,.28),'Soft':(.85,.15),'Directional':(.25,.75),'Game':(.63,.37)}[p]
    dx,dy,dz=DIRECTIONS[d];dl=math.sqrt(dx*dx+dy*dy+dz*dz)
    dot=(x*dx+y*dy+z*dz)/max(1e-9,length*dl)
    return max(0.,intensity*(a+k*max(0.,dot)))


def vertex_normals(mesh):
    cached=getattr(mesh,'_preview_normals',None)
    if cached is not None:return cached
    norm=[[0.,0.,0.] for _ in mesh.vertices]
    for a,b,c in mesh.faces:
        p,q,r=(mesh.vertices[i] for i in (a,b,c));ux,uy,uz=(q[j]-p[j] for j in range(3));vx,vy,vz=(r[j]-p[j] for j in range(3));nx,ny,nz=uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
        for i in (a,b,c):
            row=norm[i];row[0]+=nx;row[1]+=ny;row[2]+=nz
    mesh._preview_normals=norm
    return norm
