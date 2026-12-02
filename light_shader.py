"""Optional compatibility GLSL path. No changes to geometry buffers or pick passes."""
import ctypes as C
from native_gl import U,I,F,P
from lighting import MAX_LIGHTS

VERTEX='''#version 120
varying vec3 eyePos;
varying vec4 baseColor;
varying vec2 uv;
void main(){
 gl_ClipVertex=gl_ModelViewMatrix*gl_Vertex;
 eyePos=gl_ClipVertex.xyz;
 baseColor=gl_Color; uv=gl_MultiTexCoord0.xy;
 gl_Position=ftransform();
}'''
FRAGMENT='''#version 120
#define LIMIT %d
uniform int count;
uniform vec4 points[LIMIT];
uniform vec4 colors[LIMIT];
uniform float ambient;
uniform vec3 vertical;
uniform float exaggeration;
uniform sampler2D tex;
uniform int textured;
uniform int terrain;
varying vec3 eyePos;
varying vec4 baseColor;
varying vec2 uv;
void main(){
 vec4 surface=baseColor;
 if(textured!=0){vec4 t=texture2D(tex,uv);surface.rgb*=t.rgb;if(terrain==0)surface.a*=t.a;}
 vec3 light=vec3(ambient);
 vec3 n=cross(dFdx(eyePos),dFdy(eyePos));n/=max(length(n),0.00001);
 for(int i=0;i<LIMIT;i++){
  if(i>=count)break;
  vec3 d=points[i].xyz-eyePos;
  float vz=dot(d,vertical);
  float dist=sqrt(max(0.,dot(d,d)-vz*vz+vz*vz/(exaggeration*exaggeration)));
  float a=max(0.,1.-dist/max(points[i].w,1.));
  float facing=0.22+0.78*abs(dot(n,d/max(length(d),0.0001)));
  light+=colors[i].rgb*colors[i].a*a*a*facing*2.3;
 }
 gl_FragColor=vec4(clamp(surface.rgb*light,0.,1.),surface.a);
}'''%MAX_LIGHTS

class SceneShader:
    def __init__(self,renderer,vertex=VERTEX,fragment=FRAGMENT,uniforms=None):
        ctx=renderer.context
        def fn(name,ret,*args):
            addr=ctx.getproc(('gl'+name).encode())
            if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('GLSL unavailable: '+name)
            return ctx.fn(ret,*args)(addr)
        create=fn('CreateShader',U,U);source=fn('ShaderSource',None,U,I,P,P);compile_=fn('CompileShader',None,U);get=fn('GetShaderiv',None,U,U,P);info=fn('GetShaderInfoLog',None,U,I,P,P);delete=fn('DeleteShader',None,U)
        cp=fn('CreateProgram',U);attach=fn('AttachShader',None,U,U);link=fn('LinkProgram',None,U);getp=fn('GetProgramiv',None,U,U,P);infop=fn('GetProgramInfoLog',None,U,I,P,P);delp=fn('DeleteProgram',None,U)
        self.use=fn('UseProgram',None,U);loc=fn('GetUniformLocation',I,U,C.c_char_p);self.int=fn('Uniform1i',None,I,I);self.float=fn('Uniform1f',None,I,F);self.vec3=fn('Uniform3f',None,I,F,F,F);self.vec4=fn('Uniform4fv',None,I,I,P)
        shaders=[];self.program=0
        try:
            for typ,code in ((0x8B31,vertex),(0x8B30,fragment)):
                s=create(typ);shaders.append(s);raw=code.encode();a=C.c_char_p(raw);source(s,1,C.byref(a),None);compile_(s);ok=I();get(s,0x8B81,C.byref(ok))
                if not ok.value:
                    log=C.create_string_buffer(2048);info(s,len(log),None,log);raise RuntimeError(log.value.decode(errors='replace'))
            self.program=cp()
            for s in shaders:attach(self.program,s)
            link(self.program);ok=I();getp(self.program,0x8B82,C.byref(ok))
            if not ok.value:
                log=C.create_string_buffer(2048);infop(self.program,len(log),None,log);raise RuntimeError(log.value.decode(errors='replace'))
            self.locations={k:loc(self.program,k.encode()) for k in (uniforms or ('count','points[0]','colors[0]','ambient','vertical','exaggeration','tex','textured','terrain'))}
        except Exception:
            if self.program:delp(self.program)
            raise
        finally:
            for s in shaders:delete(s)
    def setup(self,cam,items,ambient):
        c,s,sp,cp=cam.axes();pos=[];col=[]
        for o,l,p in items:
            dx,dy,dz=p[0]-cam.x,p[1]-cam.y,(p[2]-cam.z)*cam.exaggeration
            pos.extend((dx*c+dy*s,-dx*s*sp+dy*c*sp+dz*cp,dx*s*cp-dy*c*cp+dz*sp,float(l.radius)))
            col.extend((*[v/255 for v in l.rgb],min(3.,l.fade)))
        k=self.locations;self.use(self.program)
        self.int(k['count'],len(items));self.float(k['ambient'],float(ambient));self.vec3(k['vertical'],0.,cp,sp);self.float(k['exaggeration'],float(cam.exaggeration));self.int(k['tex'],0)
        if items:
            self.vec4(k['points[0]'],len(items),(F*len(pos))(*pos));self.vec4(k['colors[0]'],len(items),(F*len(col))(*col))
        self.use(0)
    def part(self,textured,terrain):
        self.int(self.locations['textured'],int(bool(textured)));self.int(self.locations['terrain'],int(bool(terrain)))
