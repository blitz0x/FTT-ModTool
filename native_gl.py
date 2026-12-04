"""Small dependency-free OpenGL compatibility renderer. Windows WGL / Linux EGL.
Rasterization, texture sampling and depth testing happen in OpenGL; Tk presents readback.
"""
import ctypes as C, sys, math, struct
from array import array
from collections import OrderedDict
from diagnostics import log
from hitch_monitor import timed
U=C.c_uint; I=C.c_int; F=C.c_float; D=C.c_double; P=C.c_void_p
CAP=4096
# Character-only GPU upload ceiling; full source DDS remains available for export.
CHARACTER_TEXTURE_CAP=4096
TEXTURE_CACHE_BYTES=512*1024*1024

from dds_preview import compressed_levels

def rgb_dds_rgba(raw,w,h,bits,pitch,rm,gm,bm,am):
    """Decode common DDS channel layouts in Pillow's native code, not per pixel in Python.

    Preserve mask semantics and row padding; unusual masks/no Pillow use the
    original exact fallback. No GL calls or additional texture-cache entries.
    """
    rgb=(rm,gm,bm);rgb_order=(0xff,0xff00,0xff0000);bgr_order=rgb_order[::-1]
    if rgb in (rgb_order,bgr_order):
        order='RGB' if rgb==rgb_order else 'BGR'
        rawmode=None;mode='RGB'
        if bits==24 and am==0:rawmode=order
        elif bits==32 and am==0:rawmode=order+'X'
        elif bits==32 and am==0xff000000:rawmode=order+'A';mode='RGBA'
        if rawmode:
            try:
                from PIL import Image
                return Image.frombytes(mode,(w,h),raw[128:128+pitch*h],'raw',rawmode,pitch,1).convert('RGBA').tobytes()
            except (ImportError,ValueError,OSError):pass
    bpp=bits//8
    def channel(v,mask,default):
        if not mask:return default
        shift=(mask&-mask).bit_length()-1;return ((v&mask)>>shift)*255//(mask>>shift)
    rgba=bytearray(w*h*4)
    for y in range(h):
        for x in range(w):
            i=128+y*pitch+x*bpp;v=int.from_bytes(raw[i:i+bpp],'little');j=(y*w+x)*4;rgba[j:j+4]=bytes((channel(v,rm,0),channel(v,gm,0),channel(v,bm,0),channel(v,am,255)))
    return bytes(rgba)


def bind(lib,name,result,*args):
    f=getattr(lib,name);f.restype=result;f.argtypes=args;return f

class Context:
    def __init__(self):
        log.info('Creating OpenGL context on %s',sys.platform)
        if sys.platform=='win32':self.windows()
        elif sys.platform.startswith('linux'):self.linux()
        else:raise RuntimeError('OpenGL backend unavailable on this platform')
    def windows(self):
        from ctypes import wintypes as W
        self.gl=C.WinDLL('opengl32');u=C.WinDLL('user32');g=C.WinDLL('gdi32');self.u=u;self.g=g
        # A private, hidden drawable; no changes to the Tk window pixel format.
        create=bind(u,'CreateWindowExW',P,U,C.c_wchar_p,C.c_wchar_p,U,I,I,I,I,P,P,P,P)
        self.hwnd=create(0,'STATIC','NVF OpenGL',0x80000000,0,0,CAP,CAP,None,None,None,None)
        if not self.hwnd:raise RuntimeError('Cannot create WGL drawable')
        self.dc=bind(u,'GetDC',P,P)(self.hwnd)
        class PFD(C.Structure):
            _fields_=[('size',C.c_ushort),('version',C.c_ushort),('flags',U),('pixel',C.c_ubyte),('color',C.c_ubyte),('red',C.c_ubyte),('redshift',C.c_ubyte),('green',C.c_ubyte),('greenshift',C.c_ubyte),('blue',C.c_ubyte),('blueshift',C.c_ubyte),('alpha',C.c_ubyte),('alphashift',C.c_ubyte),('accum',C.c_ubyte),('ar',C.c_ubyte),('ag',C.c_ubyte),('ab',C.c_ubyte),('aa',C.c_ubyte),('depth',C.c_ubyte),('stencil',C.c_ubyte),('aux',C.c_ubyte),('layer',C.c_ubyte),('reserved',C.c_ubyte),('lm',U),('vm',U),('dm',U)]
        p=PFD();p.size=C.sizeof(p);p.version=1;p.flags=0x25;p.color=32;p.depth=24;p.alpha=8
        fmt=bind(g,'ChoosePixelFormat',I,P,P)(self.dc,C.byref(p))
        if not fmt or not bind(g,'SetPixelFormat',I,P,I,P)(self.dc,fmt,C.byref(p)):raise RuntimeError('Cannot set WGL pixel format')
        log.info('WGL offscreen pixel format selected: %s',fmt)
        self.rc=bind(self.gl,'wglCreateContext',P,P)(self.dc)
        if not self.rc or not bind(self.gl,'wglMakeCurrent',I,P,P)(self.dc,self.rc):raise RuntimeError('Cannot create OpenGL context')
        log.info('WGL offscreen context current')
        self.getproc=bind(self.gl,'wglGetProcAddress',P,C.c_char_p);self.fn=C.WINFUNCTYPE
    def linux(self):
        e=C.CDLL('libEGL.so.1');self.egl=e;self.gl=C.CDLL('libGL.so.1');self.fn=C.CFUNCTYPE
        self.getproc=bind(e,'eglGetProcAddress',P,C.c_char_p)
        addr=self.getproc(b'eglGetPlatformDisplayEXT')
        self.display=self.fn(P,U,P,P)(addr)(0x31DD,None,None) if addr else bind(e,'eglGetDisplay',P,P)(None)
        a=I();b=I()
        if not bind(e,'eglInitialize',U,P,P,P)(self.display,C.byref(a),C.byref(b)):raise RuntimeError('Cannot initialize EGL')
        if not bind(e,'eglBindAPI',U,U)(0x30A2):raise RuntimeError('Cannot bind OpenGL')
        attrs=(I*15)(0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3025,24,0x3038,0,0);cfg=P();n=I()
        if not bind(e,'eglChooseConfig',U,P,P,P,I,P)(self.display,attrs,C.byref(cfg),1,C.byref(n)) or not n.value:raise RuntimeError('No EGL config')
        self.surface=bind(e,'eglCreatePbufferSurface',P,P,P,P)(self.display,cfg,(I*5)(0x3057,CAP,0x3056,CAP,0x3038));self.rc=bind(e,'eglCreateContext',P,P,P,P,P)(self.display,cfg,None,(I*1)(0x3038))
        if not self.surface or not self.rc or not bind(e,'eglMakeCurrent',U,P,P,P,P)(self.display,self.surface,self.surface,self.rc):raise RuntimeError('Cannot create EGL context')
    def close(self):
        if sys.platform=='win32':
            bind(self.gl,'wglMakeCurrent',I,P,P)(None,None);bind(self.gl,'wglDeleteContext',I,P)(self.rc);bind(self.u,'ReleaseDC',I,P,P)(self.hwnd,self.dc);bind(self.u,'DestroyWindow',I,P)(self.hwnd)
        else:
            e=self.egl;d=self.display;bind(e,'eglMakeCurrent',U,P,P,P,P)(d,None,None,None);bind(e,'eglDestroyContext',U,P,P)(d,self.rc);bind(e,'eglDestroySurface',U,P,P)(d,self.surface);bind(e,'eglTerminate',U,P)(d)

class LiveTexture:
    """Transient RGBA preview. Dirty bounds accumulate until a successful upload."""
    def __init__(self,image):self.image=image;self.dirty=(0,0,*image.size)
    def update(self,image,box=None):
        if image.size!=self.image.size:raise ValueError('Live texture size changed')
        self.image=image;box=box or (0,0,*image.size)
        a=self.dirty;self.dirty=(min(a[0],box[0]),min(a[1],box[1]),max(a[2],box[2]),max(a[3],box[3])) if a else box

class Renderer:
    def __init__(self):
        self.context=Context();g=self.context.gl
        sigs={'ClipPlane':(None,U,P),'GetString':(C.c_char_p,U),'GetError':(U,), 'Viewport':(None,I,I,I,I),'Scissor':(None,I,I,I,I),'ClearColor':(None,F,F,F,F),'Clear':(None,U),'Enable':(None,U),'Disable':(None,U),'DepthFunc':(None,U),'BlendFunc':(None,U,U),'DepthMask':(None,C.c_ubyte),'MatrixMode':(None,U),'LoadIdentity':(None,), 'Ortho':(None,D,D,D,D,D,D),'Frustum':(None,D,D,D,D,D,D),'LoadMatrixd':(None,P),'PushMatrix':(None,), 'PopMatrix':(None,), 'Translated':(None,D,D,D),'Rotated':(None,D,D,D,D),'Scaled':(None,D,D,D),'EnableClientState':(None,U),'DisableClientState':(None,U),'VertexPointer':(None,I,U,I,P),'NormalPointer':(None,U,I,P),'ColorPointer':(None,I,U,I,P),'TexCoordPointer':(None,I,U,I,P),'DrawElements':(None,U,I,U,P),'Color3f':(None,F,F,F),'Color4f':(None,F,F,F,F),'PolygonMode':(None,U,U),'ReadPixels':(None,I,I,I,I,U,U,P),'PixelStorei':(None,U,I),'GenTextures':(None,I,P),'DeleteTextures':(None,I,P),'BindTexture':(None,U,U),'TexParameteri':(None,U,U,I),'TexParameterf':(None,U,U,F),'GetFloatv':(None,U,P),'TexImage2D':(None,U,I,I,I,I,I,U,U,P),'TexSubImage2D':(None,U,I,I,I,I,I,U,U,P),'AlphaFunc':(None,U,F),'TexEnvi':(None,U,U,I),'ReadBuffer':(None,U)}
        for name,(ret,*args) in sigs.items():setattr(self,name,bind(g,'gl'+name,ret,*args))
        self.driver=(self.GetString(0x1F01) or b'Unknown').decode(errors='replace');self.vendor=(self.GetString(0x1F00) or b'Unknown').decode(errors='replace');self.version=(self.GetString(0x1F02) or b'Unknown').decode(errors='replace');self.software=any(x in (self.vendor+' '+self.driver).lower() for x in ('llvmpipe','softpipe','swrast','gdi generic','swiftshader','software rasterizer','software renderer','microsoft basic render'));self.backend='CPU OpenGL' if self.software else ('NVIDIA OpenGL' if 'nvidia' in (self.vendor+' '+self.driver).lower() else 'OpenGL (driver reported)');self.textures=OrderedDict();self.texture_sizes={};self.geometry=OrderedDict();self.error='';self.textured=True;self.light_shader=None;self.light_error=None;self.lit_scene=False;self.character_shader=None;self.character_shader_error=None;self.closed=False;self.last_draw_textures={};self.texture_uploads=0;self.texture_evictions=0
        self.land_anisotropy=1.0
        extensions=(self.GetString(0x1F03) or b'').split()
        if b'GL_EXT_texture_filter_anisotropic' in extensions or b'GL_ARB_texture_filter_anisotropic' in extensions:
            maximum=F(1);self.GetFloatv(0x84FF,C.byref(maximum))
            if not self.GetError():self.land_anisotropy=max(1.,min(16.,maximum.value))
        addr=self.context.getproc(b'glCompressedTexImage2D');self.compressed=self.context.fn(None,U,I,U,I,I,I,I,P)(addr) if addr and addr not in (1,2,3,C.c_void_p(-1).value) else None
        # Use a private framebuffer so hidden-window pixel ownership is irrelevant.
        def ext(name,ret,*args):
            addr=self.context.getproc(name.encode())
            if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('Framebuffer extension unavailable: '+name)
            return self.context.fn(ret,*args)(addr)
        try:self.GenerateMipmap=ext('glGenerateMipmap',None,U)
        except RuntimeError:self.GenerateMipmap=None
        # GPU-resident buffer objects where available; client arrays remain a fallback.
        self.vbo=False;self.buffers={}
        try:
            self.GenBuffers=ext('glGenBuffers',None,I,P);self.BindBuffer=ext('glBindBuffer',None,U,U);self.BufferData=ext('glBufferData',None,U,C.c_ssize_t,P,U);self.DeleteBuffers=ext('glDeleteBuffers',None,I,P);self.vbo=True
        except RuntimeError:pass
        self.framebuffer=U();self.colorbuffer=U();self.depthbuffer=U()
        genfb=ext('glGenFramebuffers',None,I,P);bindfb=ext('glBindFramebuffer',None,U,U);attach=ext('glFramebufferTexture2D',None,U,U,U,U,I)
        self.BindFramebuffer=bindfb;genfb(1,C.byref(self.framebuffer));bindfb(0x8D40,self.framebuffer.value)
        self.GenTextures(1,C.byref(self.colorbuffer));self.BindTexture(0x0DE1,self.colorbuffer.value);self.TexImage2D(0x0DE1,0,0x8058,CAP,CAP,0,0x1908,0x1401,None);attach(0x8D40,0x8CE0,0x0DE1,self.colorbuffer.value,0)
        self.GenTextures(1,C.byref(self.depthbuffer));self.BindTexture(0x0DE1,self.depthbuffer.value);self.TexImage2D(0x0DE1,0,0x81A6,CAP,CAP,0,0x1902,0x1405,None);attach(0x8D40,0x8D00,0x0DE1,self.depthbuffer.value,0)
        if ext('glCheckFramebufferStatus',U,U)(0x8D40)!=0x8CD5:raise RuntimeError('Incomplete OpenGL framebuffer')
        self.ReadBuffer(0x8CE0)
        self.PixelStorei(0x0D05,1);self.PixelStorei(0x0CF5,1);self.Enable(0x0B71);self.DepthFunc(0x0203);self.Disable(0x0BD0);self.Disable(0x0B44)
    def close(self):
        if not self.closed:self.closed=True;self.context.close()
    def forget_mesh(self,mesh):
        if self.closed or mesh is None:return
        for key,entry in list(self.geometry.items()):
            if entry[0] is mesh:self.geometry.pop(key);self.release_buffers(key)
    def release_buffers(self,key):
        ids=self.buffers.pop(key,None)
        if ids:self.DeleteBuffers(len(ids),(U*len(ids))(*ids))
    def upload_buffers(self,key,arrays):
        ids=(U*4)();self.GenBuffers(4,ids)
        for i,a in enumerate(arrays):
            target=0x8893 if i==3 else 0x8892;self.BindBuffer(target,ids[i]);self.BufferData(target,len(a)*a.itemsize,P(a.buffer_info()[0]),0x88E4)
        self.BindBuffer(0x8892,0);self.BindBuffer(0x8893,0)
        if self.GetError():
            self.DeleteBuffers(4,ids);return None
        self.buffers[key]=tuple(ids);return self.buffers[key]
    def forget_live_texture(self,key):
        k=('live',key);name=self.textures.pop(k,0);self.texture_sizes.pop(k,None)
        if name and not self.closed:self.DeleteTextures(1,C.byref(U(name)))
    def texture_live(self,key,live):
        k=('live',key);name=self.textures.get(k,0);w,h=live.image.size
        if not 0<w<=CHARACTER_TEXTURE_CAP or not 0<h<=CHARACTER_TEXTURE_CAP:return 0
        if name and live.dirty is None:self.textures.move_to_end(k);return name
        try:
            if not name:
                handle=U();self.GenTextures(1,C.byref(handle));name=handle.value;self.BindTexture(0x0DE1,name)
                self.TexImage2D(0x0DE1,0,0x8058,w,h,0,0x1908,0x1401,live.image.tobytes())
                for p,v in ((0x2801,0x2601),(0x2800,0x2601),(0x2802,0x2901),(0x2803,0x2901)):self.TexParameteri(0x0DE1,p,v)
                self.texture_uploads+=1
            else:
                x,y,x1,y1=live.dirty;self.BindTexture(0x0DE1,name)
                self.TexSubImage2D(0x0DE1,0,x,y,x1-x,y1-y,0x1908,0x1401,live.image.crop(live.dirty).tobytes())
            if self.GetError():raise ValueError('OpenGL rejected live texture')
            self.textures[k]=name;self.textures.move_to_end(k);self.texture_sizes[k]=w*h*4;live.dirty=None
            self.trim_textures();return name
        except Exception:
            if name:self.DeleteTextures(1,C.byref(U(name)))
            self.textures.pop(k,None);self.texture_sizes.pop(k,None);return 0
    def trim_textures(self):
        while len(self.textures)>256 or (len(self.textures)>1 and sum(self.texture_sizes.values())>TEXTURE_CACHE_BYTES):
            k,n=self.textures.popitem(last=False);self.texture_sizes.pop(k,None)
            if n:self.DeleteTextures(1,C.byref(U(n)));self.texture_evictions+=1
    @timed("Texture upload / cache lookup")
    def texture(self,key,raw,landscape=False,preview=False):
        if not raw:return 0
        cachekey=(key,len(raw),hash(raw),landscape,preview)
        if cachekey in self.textures:self.textures.move_to_end(cachekey);return self.textures[cachekey]
        name=U();w=h=0;gpu_bytes=0;authored_mips=False;self.GenTextures(1,C.byref(name));self.BindTexture(0x0DE1,name.value)
        try:
            if raw[:4]!=b'DDS ' or len(raw)<128 or struct.unpack_from('<I',raw,4)[0]!=124:raise ValueError('Invalid DDS')
            h,w=struct.unpack_from('<II',raw,12);fourcc=raw[84:88];fmt={b'DXT1':0x83F1,b'DXT3':0x83F2,b'DXT5':0x83F3}.get(fourcc)
            if not 0<w<=8192 or not 0<h<=8192:raise ValueError('DDS size unsupported')
            levels=compressed_levels(raw) if fmt else []
            use_compressed=fmt and self.compressed and (not preview or any(max(a,b)<=CHARACTER_TEXTURE_CAP for a,b,_,_ in levels))
            if use_compressed:
                if not levels:raise ValueError('Truncated DDS')
                if preview:
                    # Prefer authored mip data; never decompress/recompress 8K source files.
                    start=next((i for i,(a,b,_,_) in enumerate(levels) if max(a,b)<=CHARACTER_TEXTURE_CAP),0)
                    levels=levels[start:]
                else:levels=levels[:1]
                w,h=levels[0][:2]
                authored_mips=preview and levels[-1][:2]==(1,1)
                for i,(a,b,offset,count) in enumerate(levels if authored_mips else levels[:1]):
                    self.compressed(0x0DE1,i,fmt,a,b,0,count,raw[offset:offset+count]);gpu_bytes+=count
            elif not preview and not any(fourcc) and struct.unpack_from('<I',raw,88)[0] in (24,32):
                bits,rm,gm,bm,am=struct.unpack_from('<5I',raw,88);bpp=bits//8;pitch=struct.unpack_from('<I',raw,20)[0];pitch=max(w*bpp,pitch if struct.unpack_from('<I',raw,8)[0]&8 else 0)
                if len(raw)<128+pitch*h or w*h>16777216:raise ValueError('Invalid RGB DDS')
                rgba=rgb_dds_rgba(raw,w,h,bits,pitch,rm,gm,bm,am)
                self.TexImage2D(0x0DE1,0,0x1908,w,h,0,0x1908,0x1401,rgba)
            else:
                # Optional Pillow covers uncommon uncompressed/BC formats.
                import io
                from PIL import Image
                with Image.open(io.BytesIO(raw)) as im:
                    if preview and max(im.size)>CHARACTER_TEXTURE_CAP:im.thumbnail((CHARACTER_TEXTURE_CAP,CHARACTER_TEXTURE_CAP))
                    w,h=im.size;data=im.convert('RGBA').tobytes()
                self.TexImage2D(0x0DE1,0,0x1908,w,h,0,0x1908,0x1401,data)
            if self.GetError():raise ValueError('OpenGL rejected DDS')
            for p,v in ((0x2801,0x2601),(0x2800,0x2601),(0x2802,0x2901),(0x2803,0x2901)):self.TexParameteri(0x0DE1,p,v)
            gpu_bytes=gpu_bytes or w*h*4
            if authored_mips:self.TexParameteri(0x0DE1,0x2801,0x2703)
            elif (landscape or preview) and self.GenerateMipmap:
                self.GenerateMipmap(0x0DE1)
                if not self.GetError():
                    self.TexParameteri(0x0DE1,0x2801,0x2703);gpu_bytes=math.ceil(gpu_bytes*4/3)
            if landscape and self.land_anisotropy>1:
                self.TexParameterf(0x0DE1,0x84FE,self.land_anisotropy)
                self.GetError()  # unsupported driver state must not poison subsequent uploads
            result=name.value;self.texture_uploads+=1
        except Exception:self.DeleteTextures(1,C.byref(name));result=0
        self.textures[cachekey]=result;self.texture_sizes[cachekey]=gpu_bytes if result else 0
        self.trim_textures()
        return result
    def begin(self,cam,wire=False,pick=False):
        self.lit_scene=False
        self.preview_camera=cam
        self.Disable(0x3000) # interior cutaway never leaks into another viewport
        if self.light_shader:self.light_shader.use(0)
        if self.character_shader:self.character_shader.finish(self)
        w,h=cam.width,cam.height
        if not 1<=w<=CAP or not 1<=h<=CAP:raise ValueError(f'Viewport exceeds {CAP} px in one dimension')
        self.Viewport(0,0,w,h);self.Enable(0x0C11);self.Scissor(0,0,w,h);self.ClearColor(*( (0.,0.,0.,1.) if pick else getattr(cam,'background',(.063,.082,.106,1.))));self.Clear(0x4100);self.Disable(0x0C11);self.PolygonMode(0x0408,0x1B01 if wire and not pick else 0x1B02)
        c,s,sp,cp=cam.axes();k=cam.scale;ex=cam.exaggeration;depth=max(1e5,cam.extent*8)
        self.MatrixMode(0x1701);self.LoadIdentity()
        if getattr(cam,'perspective',False):
            half=cam.near*math.tan(math.radians(cam.fov/2));right=half*w/h;self.Frustum(-right,right,-half,half,cam.near,cam.far)
        else:self.Ortho(-w/(2*k),w/(2*k),-h/(2*k),h/(2*k),-depth,depth)
        self.MatrixMode(0x1700)
        if getattr(cam,'spin_basis',None) is not None:
            right,up,toward=cam.spin_basis;rows=[(v[0],v[1],v[2]*ex) for v in (right,up,toward)]
            center=(cam.x,cam.y,cam.z)
            self.LoadMatrixd((D*16)(*(v for i in range(3) for v in (*[row[i] for row in rows],0)),*[-sum(a*b for a,b in zip(row,center)) for row in rows],1))
        else:self.LoadMatrixd((D*16)(c,-s*sp,s*cp,0,s,c*sp,-c*cp,0,0,ex*cp,ex*sp,0,-c*cam.x-s*cam.y,s*sp*cam.x-c*sp*cam.y-ex*cp*cam.z,-s*cp*cam.x+c*cp*cam.y-ex*sp*cam.z,1))
    def clip_ceiling(self,z=None):
        if z is None:self.Disable(0x3000)
        else:self.ClipPlane(0x3000,(D*4)(0,0,-1,z));self.Enable(0x3000)
    def scene_lighting(self,cam,items,ambient):
        if self.light_error:return False
        try:
            if self.light_shader is None:
                from light_shader import SceneShader
                self.light_shader=SceneShader(self)
            self.light_shader.setup(cam,items,ambient);self.lit_scene=True;return True
        except Exception as e:
            self.light_error=str(e);self.lit_scene=False
            if self.light_shader:self.light_shader.use(0)
            return False
    @staticmethod
    def lighting(mesh,preview=None):
        # Mesh geometry is immutable after construction; all paint passes
        # share the original terrain normals, including sparse layer edges.
        if getattr(mesh,'unlit',False):return [1.]*len(mesh.vertices)
        source=getattr(mesh,'lighting_source',mesh)
        if preview is not None:
            from preview_lighting import lighting_shade,vertex_normals
            if preview[0]=='Flat':return [lighting_shade((0,0,0),preview)]*len(mesh.vertices)
            return [lighting_shade(n,preview) for n in vertex_normals(source)]
        cached=getattr(source,'_lighting_shades',None)
        if cached is not None:return cached
        if hasattr(source,'_terrain_layout'):
            from terrain_render_fast import terrain_shades
            fast=terrain_shades(source)
            if fast is not None:source._lighting_shades=fast;return fast
        norm=[[0.,0.,0.] for _ in source.vertices]
        for a,b,c in source.faces:
            p,q,r=(source.vertices[i] for i in (a,b,c));ux,uy,uz=(q[j]-p[j] for j in range(3));vx,vy,vz=(r[j]-p[j] for j in range(3));nx,ny,nz=uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx
            for i in (a,b,c):
                row=norm[i];row[0]+=nx;row[1]+=ny;row[2]+=nz
        source._lighting_shades=[.48+.52*abs((x*.35-y*.45+z*.82)/max(1e-9,math.sqrt(x*x+y*y+z*z))) for x,y,z in norm]
        return source._lighting_shades
    def draw(self,mesh,transform=None,selected=False,pick=None,terrain=False,ghost=False):
        # Cache indexed client arrays, not per-triangle Tk canvas polygons.
        preview=getattr(self.preview_camera,'preview_light',None) if transform is None and not terrain and pick is None and not ghost else None
        exposure=2 if preview is not None and int(preview[1][:-1])>100 else 1
        key=(id(mesh),preview) if preview is not None else id(mesh);cached=self.geometry.get(key)
        if cached is None or cached[0] is not mesh:
            shades=self.lighting(mesh,preview)
            fast=None
            if terrain and hasattr(mesh,'_terrain_arrays'):
                from terrain_render_fast import client_arrays
                fast=client_arrays(mesh,shades,exposure)
            if fast is not None:pos,uv,cols,indices=fast
            else:
                pos=array('f',(x for v in mesh.vertices for x in v));uv=array('f',(x for v in (mesh.uvs or [(0.,0.)]*len(mesh.vertices)) for x in v))
                cols=array('f',(v for shade,rgb,a in zip(shades,getattr(mesh,'colors',[(.9,.9,.9)]*len(shades)),getattr(mesh,'alphas',[1.]*len(shades))) for v in (*[shade*c/exposure for c in rgb],a)));indices=array('I',(i for face in mesh.faces for i in face))
            cached=(mesh,pos,uv,cols,indices);self.geometry[key]=cached
            while len(self.geometry)>192 or (len(self.geometry)>1 and sum(len(x[1])+len(x[4]) for x in self.geometry.values())>12000000):self.release_buffers(self.geometry.popitem(last=False)[0])
        else:self.geometry.move_to_end(key)
        _,pos,uv,col,idx=cached
        ids=self.buffers.get(key)
        if self.vbo and ids is None:ids=self.upload_buffers(key,(pos,uv,col,idx))
        def ptr(a):
            if ids:
                self.BindBuffer(0x8892,ids[0 if a is pos else 1 if a is uv else 2]);return P(0)
            return P(a.buffer_info()[0])
        if self.vbo:self.BindBuffer(0x8893,ids[3] if ids else 0)
        self.PushMatrix()
        if transform:
            x,y,z,angle,scale,*tilt=transform;self.Translated(x,y,z);self.Rotated(-angle,0,0,1)
            if tilt:self.Rotated(-tilt[1],0,1,0);self.Rotated(-tilt[0],1,0,0)
            self.Scaled(scale,scale,scale)
        self.EnableClientState(0x8074);self.VertexPointer(3,0x1406,0,ptr(pos));self.DisableClientState(0x8076);self.DisableClientState(0x8078);self.Disable(0x0DE1);self.Disable(0x0BC0)
        if pick is not None:self.Color3f((pick&255)/255,((pick>>8)&255)/255,((pick>>16)&255)/255)
        else:
            if ghost:self.Color4f(.8,.95,1.,.48)
            else:self.EnableClientState(0x8076);self.ColorPointer(4,0x1406,0,ptr(col))
            self.EnableClientState(0x8078);self.TexCoordPointer(2,0x1406,0,ptr(uv))
        overlay=terrain and getattr(mesh,'overlay',False) and pick is None
        if overlay or ghost:self.Enable(0x0BE2);self.BlendFunc(0x0302,0x0303);self.DepthMask(0)
        shader=self.light_shader if self.lit_scene and pick is None and not ghost and not getattr(mesh,'unlit',False) else None
        if shader:shader.use(shader.program)
        material=None
        if preview and preview[0]=='Game' and not shader and not self.character_shader_error and not getattr(mesh,'unlit',False):
            try:
                if self.character_shader is None:
                    from ftt.characters.character_material_shader import CharacterMaterialShader
                    self.character_shader=CharacterMaterialShader(self)
                material=self.character_shader;material.setup_preview(self.preview_camera,preview,exposure)
            except Exception as e:
                self.character_shader_error=str(e);material=None
                if self.character_shader:self.character_shader.finish(self)
        asset_material=None
        if (getattr(mesh,'asset_pbr',None) or getattr(mesh,'reflection_preview',None)) and pick is None and transform is None and not terrain and not ghost and not shader:
            try:
                if getattr(self,'asset_pbr_shader',None) is None:
                    from asset_pbr_shader import AssetPBRShader
                    self.asset_pbr_shader=AssetPBRShader(self)
                asset_material=self.asset_pbr_shader;asset_material.setup(getattr(mesh,'reflection_preview',None));mesh.asset_pbr_error=None
            except Exception as e:
                mesh.asset_pbr_error=str(e);asset_material=None
            if asset_material and material:material=None
        normal_array=None;frame_array=None;client_active=None
        if asset_material:
            # gl_Normal is interpolated by the material shader, like the game's vertex normals.
            from ftt.materials.mesh_uv_diagnostics import preview_normals
            normal_array=getattr(mesh,'_asset_normal_array',None)
            if normal_array is None:
                normal_array=array('f',preview_normals(mesh).ravel());mesh._asset_normal_array=normal_array
            if self.vbo:self.BindBuffer(0x8892,0)
            self.EnableClientState(0x8075);self.NormalPointer(0x1406,0,P(normal_array.buffer_info()[0]))
            addr=self.context.getproc(b'glClientActiveTexture')
            if addr and addr not in (1,2,3,C.c_void_p(-1).value):
                client_active=self.context.fn(None,U)(addr)
                from ftt.materials.mesh_uv_diagnostics import stored_frames
                frame_array=getattr(mesh,'_asset_frame_array',None)
                if frame_array is None:
                    frame_array=array('f',stored_frames(mesh).ravel());mesh._asset_frame_array=frame_array
                client_active(0x84C1);self.EnableClientState(0x8078);self.TexCoordPointer(4,0x1406,0,P(frame_array.buffer_info()[0]));client_active(0x84C0)
            else:asset_material.int(asset_material.locations['useStored'],0)
        ranges=mesh.parts or [(0,len(mesh.faces),None)]
        blend=getattr(mesh,'blend_ranges',{}) if transform is None and pick is None and not terrain and not ghost and not shader else {}
        if blend:
            cam=self.preview_camera;c,s,sp,cp=cam.axes()
            vx,vy,vz=getattr(cam,'spin_basis',(None,None,(s*cp,-c*cp,sp)))[2]
            depths=[-x*vx-y*vy-z*cam.exaggeration*vz for x,y,z in mesh.vertices]
            def depth(face):return sum(depths[i] for i in face)
            def part_depth(part):
                start,count,_=part
                return sum(depth(face) for face in mesh.faces[start:start+count])/max(1,count)
            ranges=[p for p in ranges if p[0] not in blend]+sorted((p for p in ranges if p[0] in blend),key=part_depth,reverse=True)
        plain_col=None;self.last_draw_textures={}
        for start,count,path in ranges:
            blended=start in blend
            if blended:self.Enable(0x0BE2);self.BlendFunc(0x0302,0x0303);self.DepthMask(0)
            normal=0
            normal_path=getattr(mesh,'normal_paths',{}).get(start)
            if material and self.textured and normal_path:
                normal=self.texture(normal_path,mesh.normal_textures.get(normal_path),preview=True)
            live=getattr(mesh,'live_textures',{}).get(path)
            tex=(self.texture_live(path,live) if live is not None else self.texture(path,mesh.textures.get(path),landscape=terrain,preview=preview is not None)) if self.textured else 0
            if path:self.last_draw_textures[path]=bool(tex)
            # A large diffuse upload can evict the normal map from the bounded cache.
            if normal and normal not in self.textures.values():normal=0
            if exposure>1 and not material:
                # Brighten the textured result after modulation, without scaling alpha.
                # Untextured parts instead use their full vertex colors.
                if tex:self.ColorPointer(4,0x1406,0,ptr(col))
                else:
                    if plain_col is None:plain_col=array('f',(v if i%4==3 else min(1.,v*exposure) for i,v in enumerate(col)))
                    if self.vbo:self.BindBuffer(0x8892,0)
                    self.ColorPointer(4,0x1406,0,P(plain_col.buffer_info()[0]))
            if tex:
                self.Enable(0x0DE1);self.BindTexture(0x0DE1,tex)
                if not terrain:
                    mode=getattr(mesh,'alpha_modes',{}).get(start,(0x0204,.2 if ghost else .45))
                    if blended and not blend[start]:mode=None
                    if mode is None:self.Disable(0x0BC0)
                    else:self.Enable(0x0BC0);self.AlphaFunc(*mode)
                if pick is not None:
                    self.EnableClientState(0x8078);self.TexCoordPointer(2,0x1406,0,ptr(uv));self.TexEnvi(0x2300,0x2200,0x8570);self.TexEnvi(0x2300,0x8571,0x1E01);self.TexEnvi(0x2300,0x8580,0x8577);self.TexEnvi(0x2300,0x8572,0x1E01);self.TexEnvi(0x2300,0x8588,0x1702)
                elif terrain:
                    # Diffuse RGB modulates lighting; paint weights, not DDS alpha, control blending.
                    self.TexEnvi(0x2300,0x2200,0x8570);self.TexEnvi(0x2300,0x8571,0x2100);self.TexEnvi(0x2300,0x8580,0x1702);self.TexEnvi(0x2300,0x8581,0x8577);self.TexEnvi(0x2300,0x8572,0x1E01);self.TexEnvi(0x2300,0x8588,0x8577)
                elif exposure>1:
                    env=self.TexEnvi;env(0x2300,0x2200,0x8570);env(0x2300,0x8571,0x2100);env(0x2300,0x8580,0x1702);env(0x2300,0x8581,0x8577);env(0x2300,0x8590,0x0300);env(0x2300,0x8591,0x0300);env(0x2300,0x8573,2)
                    env(0x2300,0x8572,0x2100);env(0x2300,0x8588,0x1702);env(0x2300,0x8589,0x8577);env(0x2300,0x8598,0x0302);env(0x2300,0x8599,0x0302);env(0x2300,0x0D1C,1)
                else:self.TexEnvi(0x2300,0x2200,0x2100)
            else:self.Disable(0x0DE1);self.Disable(0x0BC0)
            if shader:shader.part(tex,terrain)
            if material:material.material(self,tex,normal if tex else 0,start in getattr(mesh,'material_skin_ranges',()))
            if asset_material:asset_material.part(self,path or '',tex,getattr(mesh,'asset_pbr',{}).get(start),getattr(mesh,'asset_pbr_live',{}).get(start))
            if blended and count<=50000:
                # Transparent hair is drawn after opaque skin, with depth test on
                # and depth writes off. Sort triangles within each bounded range.
                sorted_idx=array('I',(i for face in sorted(mesh.faces[start:start+count],key=depth,reverse=True) for i in face))
                if self.vbo:self.BindBuffer(0x8893,0)
                self.DrawElements(4,len(sorted_idx),0x1405,P(sorted_idx.buffer_info()[0]))
                if self.vbo:self.BindBuffer(0x8893,ids[3] if ids else 0)
            else:self.DrawElements(4,count*3,0x1405,P((0 if ids else idx.buffer_info()[0])+start*12))
            if blended:self.Disable(0x0BE2);self.DepthMask(1)
        if shader:shader.use(0)
        if material:material.finish(self)
        if asset_material:
            if client_active:client_active(0x84C1);self.DisableClientState(0x8078);client_active(0x84C0)
            asset_material.finish(self);self.DisableClientState(0x8075)
        if overlay or ghost:self.Disable(0x0BE2);self.DepthMask(1)
        if exposure>1:self.TexEnvi(0x2300,0x8573,1)
        self.Disable(0x0DE1);self.Disable(0x0BC0);self.TexEnvi(0x2300,0x2200,0x2100);self.PopMatrix()
        if self.vbo:self.BindBuffer(0x8892,0);self.BindBuffer(0x8893,0)
    @timed("OpenGL sync / readback")
    def image(self,w,h):
        buf=C.create_string_buffer(w*h*3);self.ReadPixels(0,0,w,h,0x1907,0x1401,buf);raw=buf.raw;stride=w*3
        return f'P6\n{w} {h}\n255\n'.encode()+b''.join(raw[i:i+stride] for i in range((h-1)*stride,-1,-stride))
    def depth_pixel(self,x,y,h):
        value=F();self.ReadPixels(x,h-1-y,1,1,0x1902,0x1406,C.byref(value));return float(value.value)
    def pixel(self,x,y,h):
        buf=C.create_string_buffer(3);self.ReadPixels(x,h-1-y,1,1,0x1907,0x1401,buf);a,b,c=buf.raw;return a|(b<<8)|(c<<16)
