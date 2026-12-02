"""Interactive CPU material renderer and deterministic, tileable authoring tools.
Preview approximates a GGX shader; it is not NVForever shader parity.
"""
import io, math
import numpy as np
from PIL import Image
from ftt.materials.pbr_materials import encode
from ftt.materials.texture_import import encode_dds

PRESETS = {
    'Stone': ('#797773', .85, 0., .85, .65, .5),
    'Steel': ('#949aa0', .30, .95, 1., .12, .18),
    'Wood': ('#845a37', .65, 0., .9, .35, .35),
    'Leather': ('#50372b', .72, 0., .85, .20, .35),
    'Painted surface': ('#597e92', .42, 0., 1., .08, .15),
    'Chrome': ('#dedee0', .055, 1., 1., .0, .0),
    'Tinted glass (opaque)': ('#507d82', .07, 0., 1., .0, .0),
    'Frosted glass (opaque)': ('#b4c7cb', .38, 0., 1., .035, .18),
    'Brushed aluminum': ('#c5c9cb', .25, 1., 1., .045, .18),
    'Polished brass': ('#d4aa62', .15, 1., 1., .025, .12),
    'Glossy ceramic': ('#dde6e4', .12, 0., 1., .025, .05),
    'Black plastic': ('#292b30', .22, 0., 1., .035, .12),
    'Rubber': ('#303135', .90, 0., .95, .13, .20),
    'Wet stone': ('#555b60', .23, 0., .88, .32, .28),
    'Rusty iron': ('#925137', .88, .0, .83, .44, .55),
    'Painted enamel': ('#a52c27', .18, 0., 1., .045, .12),
}
LIGHTING = ('Studio', 'Outdoor', 'Indoor', 'Neutral')
SHAPES = ('Sphere', 'Plane', 'Cylinder', 'Beveled cube', 'Torus')
SHAPE_LABELS = {'UV Sphere':'Sphere', 'Plane':'Plane', 'Cylinder':'Cylinder', 'Beveled Cube':'Beveled cube', 'Torus':'Torus'}

def view_angles(shape, yaw=0., pitch=0.):
    base_y,base_x={'Cylinder':(0,18),'Beveled cube':(32,19),'Torus':(0,52)}.get(shape,(0,0))
    return yaw+base_y,pitch+base_x

def read_pixels(raw, size):
    with Image.open(io.BytesIO(raw)) as im:
        if max(im.size)>8192:raise ValueError('Image exceeds 8192 pixels.')
        return np.asarray(im.convert('RGB').resize((size,size),Image.Resampling.BILINEAR),dtype=np.float32)/255

def _noise(size, frequency, seed):
    """Periodic value noise; deterministic across preview and bake resolutions."""
    rng=np.random.default_rng(seed);g=rng.random((frequency,frequency),dtype=np.float32)
    t=np.arange(size,dtype=np.float32)*frequency/size;i=np.floor(t).astype(int);f=t-i;f=f*f*(3-2*f);j=(i+1)%frequency
    a=g[i[:,None],i[None,:]]*(1-f[None,:])+g[i[:,None],j[None,:]]*f[None,:]
    b=g[j[:,None],i[None,:]]*(1-f[None,:])+g[j[:,None],j[None,:]]*f[None,:]
    return (a*(1-f[:,None])+b*f[:,None])*2-1

def procedural(size, preset, color):
    from PIL import ImageColor
    y,x=np.mgrid[0:size,0:size].astype(np.float32)*(2*np.pi/size)
    coarse=_noise(size,5,7);mid=_noise(size,19,11);fine=_noise(size,67,19)
    grain=.50*coarse+.32*mid+.18*fine
    if preset=='Wood':
        phase=x*14+1.8*coarse+0.5*np.sin(y*3)+.4*mid
        p=.45*np.sin(phase)+.19*np.sin(phase*3)+.12*fine+.22*coarse;contrast=.38
    elif preset in ('Steel','Brushed aluminum'):
        p=.18*coarse+.08*mid+.32*np.sin(y*73+.8*coarse)+.22*np.sin(y*137+2*mid);contrast=.15
    elif preset in ('Chrome','Tinted glass (opaque)','Glossy ceramic'):
        p=np.zeros_like(x);contrast=0
    elif preset in ('Polished brass','Painted enamel','Painted surface','Black plastic','Frosted glass (opaque)'):
        p=.18*coarse+.25*mid+.35*fine;contrast=.045 if preset!='Frosted glass (opaque)' else .12
    elif preset in ('Leather','Rubber'):
        p=.12*coarse+.25*mid+.52*fine;contrast=.20
    elif preset=='Rusty iron':
        p=np.tanh(grain*2.6)*.7+.2*fine;contrast=.56
    else:p=grain;contrast=.45
    tint=np.array(ImageColor.getrgb(color),dtype=np.float32)/255
    return np.clip(tint[None,None,:]*(1+p[...,None]*contrast),0,1),np.clip(.5+p*.35,0,1)

def weathered_channels(base, rough=.78, metal=.25):
    """Conservative RGB heuristic, not semantic material recognition.
    Warm colors and saturated paint are treated as dielectric; neutral gray
    may be exposed metal, but ambiguous pixels stay mostly dielectric.
    """
    base=np.asarray(base,dtype=np.float32)
    r,g,b=np.moveaxis(base,-1,0)
    hi=base.max(axis=-1);lo=base.min(axis=-1)
    sat=(hi-lo)/np.maximum(hi,.01)
    def ramp(x,a,z):
        t=np.clip((x-a)/(z-a),0,1);return t*t*(3-2*t)
    warm=ramp(r-b,.025,.15)*ramp(r-g,.015,.09)
    paint=ramp(sat,.09,.36)
    neutral=(1-ramp(sat,.045,.20))*ramp(hi,.18,.42)
    # No confident metal classification from color alone. Neutral gray can be
    # stone or paint, so cap inferred metallic at the requested maximum.
    metal_map=np.clip(metal,0,1)*neutral*(1-warm)
    rough_map=np.clip(rough+.16*warm+.06*paint-.13*neutral,.48,1)
    return rough_map,metal_map

def weathered_orm(raw,size=512):
    base=read_pixels(raw,size);rough,metal=weathered_channels(base)
    # Color brightness is not AO. Preserve neutral occlusion in inferred maps.
    return encode(image(np.stack([np.ones_like(rough),rough,metal],-1)),'orm')

def make_maps(size, preset, color, rough, metal, ao, relief, variation, source=None, infer=False):
    if source is None:base,h=procedural(size,preset,color)
    else:
        base=source if isinstance(source,np.ndarray) else read_pixels(source,size);h=base @ np.array([.2126,.7152,.0722],dtype=np.float32)
    h=np.clip(.5+(h-.5)*relief,0,1)
    orm=np.stack([np.clip(ao-(1-h)*variation*.3,0,1),np.clip(rough+(h-.5)*variation,0,1),np.full_like(h,metal)],axis=-1)
    if infer and source is not None:
        r,m=weathered_channels(base,rough,metal);orm=np.stack([np.full_like(r,ao),r,m],-1)
    dx=(np.roll(h,-1,axis=1)-np.roll(h,1,axis=1))*size/128
    dy=(np.roll(h,-1,axis=0)-np.roll(h,1,axis=0))*size/128
    n=np.stack([-dx,dy,np.ones_like(h)],axis=-1);n/=np.linalg.norm(n,axis=-1,keepdims=True)
    return {'albedo':base,'orm':orm,'normal':n*.5+.5,'height':np.repeat(h[...,None],3,axis=-1)}

def image(a):return Image.fromarray(np.clip(a*255+.5,0,255).astype(np.uint8),'RGB')

def bake(size, args, source=None, infer=False):
    if size not in (256,512,1024,2048):raise ValueError('Choose a supported resolution.')
    maps=make_maps(size,*args,source=source,infer=infer)
    return encode_dds(image(maps.pop('albedo'))) if source is None else source, {k:encode(image(v),k) for k,v in maps.items()}

def prepare(albedo,maps,size=384):
    out={k:read_pixels(v,size) for k,v in maps.items()}
    if albedo:out['albedo']=read_pixels(albedo,size)
    return out

from functools import lru_cache

def _unit(v):return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-6)

@lru_cache(maxsize=4)
def geometry(size,shape,yaw=0.,pitch=0.,zoom=1.,pan_x=0.,pan_y=0.):
    y,x=np.mgrid[0:size,0:size].astype(np.float32)
    x=((x+.5-size/2)/(size*.39)-pan_x)/zoom;y=(-(y+.5-size*.46)/(size*.39)-pan_y)/zoom
    zeros=np.zeros_like(x);ones=np.ones_like(x)
    ay,ax=np.radians(view_angles(shape,yaw,pitch));cy,sy=np.cos(ay),np.sin(ay);cx,sx=np.cos(ax),np.sin(ax)
    rot=np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]],np.float32)@np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]],np.float32)
    if shape=='Sphere':
        mask=x*x+y*y<=1;z=np.sqrt(np.maximum(0,1-x*x-y*y));n=np.stack([x,y,z],-1);local=n@rot
        u=np.arctan2(local[...,0],local[...,2])/(2*np.pi)+.5;v=np.arcsin(np.clip(local[...,1],-1,1))/np.pi+.5
        t=_unit(np.stack([local[...,2],zeros,-local[...,0]],-1))@rot.T;b=np.cross(n,t)
    elif shape=='Plane':
        origin=np.stack([x,y,ones*3],-1)@rot;direction=np.array([0,0,-1],np.float32)@rot
        den=direction[2];dist=-origin[...,2]/(den if abs(den)>1e-6 else 1e-6);p=origin+dist[...,None]*direction
        mask=(abs(den)>1e-6)&(dist>=0)&(abs(p[...,0])<=1)&(abs(p[...,1])<=.8)
        n=np.broadcast_to(np.array([0,0,1 if den<0 else -1],np.float32)@rot.T,origin.shape);t=np.broadcast_to(rot[:,0],origin.shape);b=np.cross(n,t);u=p[...,0]*.5+.5;v=p[...,1]*.5+.5
    else:
        origin=np.stack([x,y,ones*3],-1)@rot;direction=np.array([0,0,-1],np.float32)@rot
        dist=zeros.copy()
        for _ in range(64 if shape=='Torus' else 36):
            p=origin+dist[...,None]*direction
            if shape=='Cylinder':
                rho=np.sqrt(p[...,0]**2+p[...,2]**2);qx=rho-.62;qy=abs(p[...,1])-.78
                sdf=np.sqrt(np.maximum(qx,0)**2+np.maximum(qy,0)**2)+np.minimum(np.maximum(qx,qy),0)-.08
            elif shape=='Torus':
                rho=np.sqrt(p[...,0]**2+p[...,2]**2);sdf=np.sqrt((rho-.66)**2+p[...,1]**2)-.25
            else:
                q=np.abs(p)-.57;sdf=np.linalg.norm(np.maximum(q,0),axis=-1)+np.minimum(np.max(q,axis=-1),0)-.12
            dist+=np.clip(sdf,0,1)
        mask=(sdf<.001)&(dist<4.5);p=origin+dist[...,None]*direction
        if shape in ('Cylinder','Torus'):
            rho=np.maximum(np.sqrt(p[...,0]**2+p[...,2]**2),1e-6)
            radial=np.maximum(rho-.62,0) if shape=='Cylinder' else rho-.66
            vertical=np.maximum(abs(p[...,1])-.78,0)*np.sign(p[...,1]) if shape=='Cylinder' else p[...,1]
            local=_unit(np.stack([p[...,0]/rho*radial,vertical,p[...,2]/rho*radial],-1));n=local@rot.T
            t=_unit(np.stack([p[...,2],zeros,-p[...,0]],-1))@rot.T;u=np.arctan2(p[...,0],p[...,2])/(2*np.pi)+.5
            if shape=='Cylinder':
                v=p[...,1]/1.72+.5;cap=abs(local[...,1])>.85;u=np.where(cap,p[...,0]/1.4+.5,u);v=np.where(cap,p[...,2]/1.4+.5,v);cap_t=np.broadcast_to(rot[:,0],n.shape);t=np.where(cap[...,None],_unit(cap_t-n*np.sum(cap_t*n,axis=-1,keepdims=True)),t)
            else:v=np.arctan2(p[...,1],rho-.66)/(2*np.pi)+.5
        else:
            local=_unit(np.sign(p)*np.maximum(np.abs(p)-.57,0));n=local@rot.T
            axis=np.argmax(np.abs(local),axis=-1);u=np.where(axis==0,p[...,2],p[...,0])/1.38+.5;v=np.where(axis==1,p[...,2],p[...,1])/1.38+.5
            t0=np.stack([(axis!=0).astype(np.float32),zeros,(axis==0).astype(np.float32)],-1)@rot.T;t=_unit(t0-n*np.sum(t0*n,axis=-1,keepdims=True))
        b=np.cross(n,t)
    return x,y,mask,n,t,b,u,v

def _environment(r,rough,lighting,angle):
    """Analytic HDR environment with roughness-dependent softbox blur.
    No external HDRI downloads; not a measured environment or engine shader.
    """
    a=np.radians(angle-35);c,s=np.cos(a),np.sin(a)
    x=r[...,0]*c+r[...,2]*s;y=r[...,1];z=-r[...,0]*s+r[...,2]*c
    rr=rough**2
    def panel(d,width,height,power):
        direction=np.array(d,np.float32);direction/=np.linalg.norm(direction)
        side=_unit(np.cross(np.array([0,1,0],np.float32),direction));up=np.cross(direction,side)
        f=x*direction[0]+y*direction[1]+z*direction[2];u=x*side[0]+y*side[1]+z*side[2];v=x*up[0]+y*up[1]+z*up[2]
        blur=.018+rr*.55
        # Soft rectangular sources remain distinct on mirrors and broaden with roughness.
        return np.clip((width+blur-abs(u))/(2*blur),0,1)*np.clip((height+blur-abs(v))/(2*blur),0,1)*np.clip(f*8,0,1)*power/(1+rr*3)
    if lighting=='Outdoor':
        sky=np.clip(y*.65+.45,0,1);env=np.array([.08,.075,.065])+sky[...,None]*np.array([.42,.64,.92]);sun=panel((-.45,.75,.48),.075,.075,8.0);return env+sun[...,None]*np.array([1,.86,.64])
    if lighting=='Indoor':
        env=np.broadcast_to(np.array([.12,.095,.075],np.float32),r.shape).copy();p=panel((-.65,.35,.7),.31,.46,3.7);q=panel((.7,.65,.15),.35,.16,2.2);return env+p[...,None]*np.array([.73,.86,1])+q[...,None]*np.array([1,.72,.42])
    if lighting=='Neutral':
        env=.21+.16*np.clip(y,0,1);p=panel((-.5,.65,.6),.45,.45,2.1);return np.repeat((env+p)[...,None],3,axis=-1)
    env=np.broadcast_to(np.array([.075,.085,.105],np.float32),r.shape).copy();env+=np.clip(y*.8+.16,0,1)[...,None]*.22;env+=np.clip(-y-.30,0,1)[...,None]*.13
    p=panel((-.68,.30,.65),.30,.62,3.7);q=panel((.80,.14,.42),.085,.48,2.6);w=panel((.15,.92,-.35),.48,.14,1.9);floor=panel((.20,-.72,.60),.38,.17,.32)
    return env+p[...,None]*np.array([1,.92,.82])+q[...,None]*np.array([.74,.86,1])+w[...,None]+floor[...,None]

def lifted_base(base, metal, gain):
    """NVForever's hue-preserving authored metal base lift (linear RGB)."""
    peak=np.maximum(np.max(base,axis=-1,keepdims=True),1e-6)
    lifted=base*np.maximum(1,np.minimum(np.clip(gain,1,40),1/peak))
    return base*(1-metal)+lifted*metal

def render(maps, scalars=None, size=320, shape='Sphere', angle=35., rotation=0., tiling=1., lighting='Studio', exposure=1., glass_study=False,yaw=0.,pitch=0.,zoom=1.,pan_x=0.,pan_y=0.):
    scalars=scalars or {};x,y,mask,n,t,b,u,v=geometry(size,shape,yaw,pitch,zoom,pan_x,pan_y);gn=n
    u=(u+rotation/360)*tiling;v=(1-v)*tiling
    def sample(key,default):
        a=maps.get(key)
        if a is None:return np.broadcast_to(np.array(default,dtype=np.float32),(size,size,3))
        # Wrapped bilinear sampling avoids blocky magnification in the live viewport.
        h,w=a.shape[:2];xx=u*w-.5;yy=v*h-.5;ix=np.floor(xx).astype(int);iy=np.floor(yy).astype(int);fx=(xx-ix)[...,None].astype(np.float32);fy=(yy-iy)[...,None].astype(np.float32)
        return (a[iy%h,ix%w]*(1-fx)+a[iy%h,(ix+1)%w]*fx)*(1-fy)+(a[(iy+1)%h,ix%w]*(1-fx)+a[(iy+1)%h,(ix+1)%w]*fx)*fy
    depth=scalars.get('parallax_depth',.03)
    if 'height' in maps and depth:
        h=sample('height',[.5]*3)[...,0]-.5;u=u+h*x*depth;v=v-h*y*depth
    base=sample('albedo',[.62,.62,.62])**2.2;orm=sample('orm',[1,.65,0]);normal=sample('normal',[.5,.5,1])*2-1
    n=_unit(n*normal[...,2:]+t*normal[...,:1]-b*normal[...,1:2]);nv=np.clip(n[...,2],0,1)
    rough=np.clip(orm[...,1]*scalars.get('roughness_scale',1),0,1);metal=orm[...,2:3]
    lit_base=lifted_base(base,metal,scalars.get('metal_gain',12))
    f0=.16*scalars.get('reflectance',.5)**2*(1-metal)+lit_base*metal
    # NVForever world highlights use F0, not a grazing-angle Schlick boost.
    fresnel=f0
    r=n*2*nv[...,None];r[...,2]-=1
    env=_environment(r,rough,lighting,angle)
    spec=env*f0
    # Approximate display-value light sum: AO affects ambient, not the direct key.
    a=math.radians(angle);l=_unit(np.array([-math.sin(a)*.7,.65,.8],np.float32));nl=np.clip(n@l,0,1)
    diffuse=lit_base*(1-metal)*(1-f0)*((.35*orm[...,:1]+.85*nl[...,None])**2.2)
    result=diffuse+spec
    if glass_study and shape=='Sphere':
        # Educational optical preview only; no transmission data is written to the game.
        fresnel=f0+(1-f0)*(1-nv[...,None])**5
        # Refract the viewing ray at the two interfaces of a unit sphere (IOR 1.5).
        z=gn[...,2];eta=1/1.5
        inside=-eta*np.array([0,0,1],np.float32)+(eta*z-np.sqrt(np.maximum(0,1-eta*eta*(1-z*z))))[...,None]*gn
        length=np.maximum(-2*np.sum(gn*inside,axis=-1),0);exitn=gn+inside*length[...,None]
        cos=np.clip(np.sum(inside*exitn,axis=-1),0,1);out=inside*1.5+(np.sqrt(np.maximum(0,1-2.25*(1-cos*cos)))-1.5*cos)[...,None]*exitn
        bx=exitn[...,0]+out[...,0]*1.8;by=exitn[...,1]+out[...,1]*1.8
        # Soft geometric backdrop behind the sphere, visibly bent by refraction.
        checker=.5+.5*np.tanh(np.sin(bx*6)*np.sin(by*6)/( .08+rough*2))
        transmitted=(.10+checker[...,None]*np.array([.50,.52,.55]))*np.exp(-length[...,None]*(1-base)*.65)
        result=transmitted*(1-fresnel)+env*fresnel
    result=np.maximum(result*exposure,0)
    # The default game display clips bright values; the optical study is illustrative only.
    if glass_study and shape=='Sphere':result=(result*(2.51*result+.03))/(result*(2.43*result+.59)+.14)
    result=np.clip(result,0,1)**(1/2.2)
    shade=.035+.055*np.clip(1-(x*x+y*y)*.35,0,1);shadow=np.exp(-((x/.84)**2+((y+1.04)/.115)**2)*1.7)*.60
    bg=(shade*(1-shadow))[...,None]*np.array([.88,.97,1.12]);
    if glass_study and shape=='Sphere':
        checker=.5+.5*np.tanh(np.sin(x*6)*np.sin(y*6)/.08);bg=.10+checker[...,None]*np.array([.50,.52,.55]);bg=np.clip((bg*(2.51*bg+.03))/(bg*(2.43*bg+.59)+.14),0,1)
    bg=np.clip(bg,0,1)**(1/2.2)
    return image(np.where(mask[...,None],result,bg))
