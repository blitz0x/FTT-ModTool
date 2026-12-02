"""Offscreen asset turntable, with no UI overlays or project writes."""
import io, math, os, tempfile
from copy import copy
from pathlib import Path
from PIL import Image
from mesh_view import PREVIEW_BACKGROUNDS

AXES = ('X', 'Y', 'Z')


def camera_basis(cam):
    """Right, up and toward-camera unit axes in model coordinates."""
    c,s,sp,cp=cam.axes()
    return getattr(cam,'spin_basis',((c,s,0),(-s*sp,c*sp,cp),(s*cp,-c*cp,sp)))


def rotated(v,axis,angle):
    """Rotate a vector about a fixed model axis; avoids Euler pole flips."""
    x,y,z=v;c,s=math.cos(angle),math.sin(angle)
    if axis=='X':return (x,c*y-s*z,s*y+c*z)
    if axis=='Y':return (c*x+s*z,y,-s*x+c*z)
    if axis=='Z':return (c*x-s*y,s*x+c*y,z)
    raise ValueError('Unknown spin axis.')


def view_angles(name,front=0.):
    offsets={'Front':0.,'Right':90.,'Back':180.,'Left':270.,'Top':0.,'Bottom':0.,'Perspective':-35.}
    return ((front+offsets[name])%360, {'Top':90.,'Bottom':-90.,'Perspective':38.}.get(name,0.))


def frame_delay(seconds,count):
    if not math.isfinite(seconds) or not .5<=seconds<=30:raise ValueError('Seconds per turn must be between 0.5 and 30.')
    return max(10,round(seconds*100/count)*10)


class Turntable:
    def __init__(self,view,side=512,count=48,axis='Z',reverse=False):
        if not view.mesh or not view.renderer:raise ValueError('A textured OpenGL preview is required to export a GIF.')
        if not 64<=side<=1024 or not 4<=count<=120:raise ValueError('Invalid turntable dimensions.')
        if axis not in AXES:raise ValueError('Choose X, Y or Z as the spin axis.')
        self.renderer=view.renderer;self.mesh=view.mesh;self.cam=copy(view.camera);self.count=count;self.axis=axis;self.reverse=reverse
        self.basis=camera_basis(self.cam)
        self.cam.width=self.cam.height=side
        self.cam.x,self.cam.y,self.cam.z=((a+b)/2 for a,b in self.mesh.bounds)
        self.cam.extent=max(1,math.sqrt(sum((b-a)**2 for a,b in self.mesh.bounds)));self.cam.zoom=1.25
        self.cam.background=PREVIEW_BACKGROUNDS[view.background_mode][2]
        self.cam.preview_light=view.preview_light;self.cam.preview_materials=view.preview_materials
    def frame(self,i):
        angle=math.tau*i/self.count*(-1 if self.reverse else 1)
        self.cam.spin_basis=tuple(rotated(v,self.axis,angle) for v in self.basis)
        r=self.renderer;old=r.textured
        try:
            r.textured=True;r.begin(self.cam);r.draw(self.mesh)
            if getattr(self.mesh,'asset_pbr',None) and getattr(self.mesh,'asset_pbr_error',None):raise RuntimeError('PBR shader unavailable: '+self.mesh.asset_pbr_error)
            with Image.open(io.BytesIO(r.image(self.cam.width,self.cam.height))) as im:return im.convert('RGB')
        finally:r.textured=old

def save_gif(path,frames,duration=80):
    if not frames:raise ValueError('No frames captured.')
    path=Path(path);fd,tmp=tempfile.mkstemp(prefix='.ftt-spin-',suffix='.gif',dir=path.parent);os.close(fd)
    try:
        # A shared palette reduces flicker between frames.
        thumb=Image.new('RGB',(128*8,128*math.ceil(len(frames)/8)))
        for i,frame in enumerate(frames):thumb.paste(frame.resize((128,128)),((i%8)*128,(i//8)*128))
        palette=thumb.quantize(colors=256,method=Image.Quantize.MEDIANCUT)
        images=[im.quantize(palette=palette,dither=Image.Dither.FLOYDSTEINBERG) for im in frames]
        images[0].save(tmp,format='GIF',save_all=True,append_images=images[1:],duration=duration,loop=0,disposal=2,optimize=False)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
