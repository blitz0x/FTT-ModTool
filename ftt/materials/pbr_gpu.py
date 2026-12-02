"""GLSL PBR preview in the application's existing compatibility context.
No new driver dependencies; CPU renderer remains the portable pack renderer.
"""
import ctypes as C
import numpy as np
from PIL import Image
from native_gl import U,I,F,P,bind
from light_shader import SceneShader
from ftt.materials.pbr_creator import SHAPES,LIGHTING,view_angles

VERTEX='''#version 120
void main(){gl_Position=gl_Vertex;}
'''
FRAGMENT='''#version 120
uniform sampler2D albedo,orm,normalMap,heightMap;
uniform float size,angle,rotation,tiling,exposure,roughScale,reflectance,metalGain,depth,yaw,pitch,zoom,panX,panY;
uniform int shape,lighting,glassStudy,hasHeight;
vec3 unit(vec3 a){return a/max(length(a),1e-6);}
float sat(float a){return clamp(a,0.,1.);}
float panel(vec3 r,vec3 d,float w,float h,float power,float rr){
 d=unit(d);vec3 s=unit(cross(vec3(0,1,0),d));vec3 up=cross(d,s);
 float blur=.018+rr*.55;
 return sat((w+blur-abs(dot(r,s)))/(2.*blur))*sat((h+blur-abs(dot(r,up)))/(2.*blur))*sat(dot(r,d)*8.)*power/(1.+rr*3.);
}
vec3 environment(vec3 r,float rough){
 float a=radians(angle-35.),c=cos(a),s=sin(a),rr=rough*rough;
 r=vec3(r.x*c+r.z*s,r.y,-r.x*s+r.z*c);
 if(lighting==1)return vec3(.08,.075,.065)+sat(r.y*.65+.45)*vec3(.42,.64,.92)+panel(r,vec3(-.45,.75,.48),.075,.075,8.,rr)*vec3(1,.86,.64);
 if(lighting==2)return vec3(.12,.095,.075)+panel(r,vec3(-.65,.35,.7),.31,.46,3.7,rr)*vec3(.73,.86,1)+panel(r,vec3(.7,.65,.15),.35,.16,2.2,rr)*vec3(1,.72,.42);
 if(lighting==3)return vec3(.21+.16*sat(r.y)+panel(r,vec3(-.5,.65,.6),.45,.45,2.1,rr));
 return vec3(.075,.085,.105)+vec3(sat(r.y*.8+.16)*.22+sat(-r.y-.30)*.13)+panel(r,vec3(-.68,.30,.65),.30,.62,3.7,rr)*vec3(1,.92,.82)+panel(r,vec3(.80,.14,.42),.085,.48,2.6,rr)*vec3(.74,.86,1)+vec3(panel(r,vec3(.15,.92,-.35),.48,.14,1.9,rr)+panel(r,vec3(.20,-.72,.60),.38,.17,.32,rr));
}
vec3 film(vec3 x){x=max(x,0.);return clamp(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0.,1.);}
vec3 liftedBase(vec3 base,float metal,float gain){
 float peak=max(max(base.r,base.g),max(base.b,1e-6));
 return mix(base,base*max(1.,min(clamp(gain,1.,40.),1./peak)),metal);
}
float checker(vec2 p,float width){float a=clamp(sin(p.x*6.)*sin(p.y*6.)/width,-10.,10.);return 1./(1.+exp(-2.*a));}
mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1,0,0,0,c,s,0,-s,c);}
mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0,-s,0,1,0,s,0,c);}
float sdf(vec3 p){if(shape==4)return length(vec2(length(p.xz)-.66,p.y))-.25;if(shape==2){vec2 q=vec2(length(p.xz)-.62,abs(p.y)-.78);return length(max(q,0.))+min(max(q.x,q.y),0.)-.08;}vec3 q=abs(p)-.57;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-.12;}
void main(){
 float x=((gl_FragCoord.x-size*.5)/(size*.39)-panX)/zoom,y=((gl_FragCoord.y-size*.54)/(size*.39)-panY)/zoom;
 mat3 r=ry(radians(yaw))*rx(radians(pitch));
 vec3 n=vec3(0,0,1),t=vec3(1,0,0),b=vec3(0,1,0);vec2 uv=vec2(x,y)*.5+.5;bool hit=false;
 if(shape==0){hit=x*x+y*y<=1.;n=vec3(x,y,sqrt(max(0.,1.-x*x-y*y)));vec3 local=n*r;t=r*unit(vec3(local.z,0,-local.x));b=cross(n,t);uv=vec2(atan(local.x,local.z)/6.2831853+.5,asin(clamp(local.y,-1.,1.))/3.14159265+.5);}
 else if(shape==1){vec3 o=vec3(x,y,3.)*r,d=vec3(0,0,-1)*r;float dist=-o.z/(abs(d.z)>1e-6?d.z:1e-6);vec3 p=o+dist*d;hit=abs(d.z)>1e-6&&dist>=0.&&abs(p.x)<=1.&&abs(p.y)<=.8;n=r*vec3(0,0,d.z<0.?1.:-1.);t=r*vec3(1,0,0);b=cross(n,t);uv=p.xy*.5+.5;}
 else{
  vec3 o=vec3(x,y,3.)*r,d=vec3(0,0,-1)*r,p=o;float dist=0.,sd=0.;
  for(int i=0;i<64;i++){if(shape!=4&&i>=36)break;p=o+dist*d;sd=sdf(p);dist+=clamp(sd,0.,1.);}
  hit=sd<.001&&dist<4.5;p=o+dist*d;
  if(shape==2||shape==4){float rho=max(length(p.xz),1e-6),radial=shape==2?max(rho-.62,0.):rho-.66,vertical=shape==2?sign(p.y)*max(abs(p.y)-.78,0.):p.y;vec3 local=unit(vec3(p.x/rho*radial,vertical,p.z/rho*radial));n=r*local;t=r*unit(vec3(p.z,0,-p.x));uv=vec2(atan(p.x,p.z)/6.2831853+.5,shape==2?p.y/1.72+.5:atan(p.y,rho-.66)/6.2831853+.5);if(shape==2&&abs(local.y)>.85){uv=p.xz/1.4+.5;vec3 tt=r*vec3(1,0,0);t=unit(tt-n*dot(tt,n));}}
  else{vec3 local=unit(sign(p)*max(abs(p)-.57,0.));n=r*local;vec3 a=abs(local);int axis=(a.x>=a.y&&a.x>=a.z)?0:(a.y>=a.z?1:2);uv=vec2(axis==0?p.z:p.x,axis==1?p.z:p.y)/1.38+.5;vec3 tt=r*(axis==0?vec3(0,0,1):vec3(1,0,0));t=unit(tt-n*dot(tt,n));}
  b=cross(n,t);
 }
 bool glass=glassStudy!=0&&shape==0;
 if(!hit){float shade=.035+.055*sat(1.-(x*x+y*y)*.35);float shadow=exp(-((x/.84)*(x/.84)+((y+1.04)/.115)*((y+1.04)/.115))*1.7)*.60;vec3 bg=shade*(1.-shadow)*vec3(.88,.97,1.12);if(glass)bg=film(vec3(.10)+checker(vec2(x,y),.08)*vec3(.50,.52,.55));gl_FragColor=vec4(pow(clamp(bg,0.,1.),vec3(1./2.2)),1);return;}
 vec3 gn=n;uv=vec2(uv.x+rotation/360.,1.-uv.y)*tiling;
 if(hasHeight!=0)uv+=(texture2D(heightMap,uv).r-.5)*vec2(x,-y)*depth;
 vec3 base=pow(texture2D(albedo,uv).rgb,vec3(2.2)),o=texture2D(orm,uv).rgb,nn=texture2D(normalMap,uv).rgb*2.-1.;
 n=unit(n*nn.z+t*nn.x-b*nn.y);float nv=sat(n.z),rough=clamp(o.g*roughScale,0.,1.),metal=o.b;
 vec3 litBase=liftedBase(base,metal,metalGain),f0=mix(vec3(.16*reflectance*reflectance),litBase,metal),fresnel=f0;vec3 reflected=n*2.*nv-vec3(0,0,1),env=environment(reflected,rough);
 vec3 spec=env*f0;float nl=sat(dot(n,unit(vec3(-sin(radians(angle))*.7,.65,.8))));vec3 diffuse=litBase*(1.-metal)*(1.-f0)*pow(.35*o.r+.85*nl,2.2);vec3 result=diffuse+spec;
 if(glass){fresnel=f0+(1.-f0)*pow(1.-nv,5.);float eta=1./1.5,z=gn.z;vec3 inside=-eta*vec3(0,0,1)+(eta*z-sqrt(max(0.,1.-eta*eta*(1.-z*z))))*gn;float len=max(-2.*dot(gn,inside),0.);vec3 exitn=gn+inside*len;float cs=sat(dot(inside,exitn));vec3 outRay=inside*1.5+(sqrt(max(0.,1.-2.25*(1.-cs*cs)))-1.5*cs)*exitn;vec3 transmitted=(vec3(.10)+checker(exitn.xy+outRay.xy*1.8,.08+rough*2.)*vec3(.50,.52,.55))*exp(-len*(1.-base)*.65);result=transmitted*(1.-fresnel)+env*fresnel;}
 gl_FragColor=vec4(pow(glass?film(result*exposure):clamp(result*exposure,0.,1.),vec3(1./2.2)),1);
}
'''

UNIFORMS='albedo orm normalMap heightMap size angle rotation tiling exposure roughScale reflectance metalGain depth shape lighting glassStudy hasHeight yaw pitch zoom panX panY'.split()
DEFAULTS={'albedo':(.62,.62,.62),'orm':(1,.65,0),'normal':(.5,.5,1),'height':(.5,.5,.5)}

class PBRPreview:
    def __init__(self,renderer):
        self.r=renderer;self.shader=None;self.fbo=U();self.tex=(U*5)();self.size=0;self.maps=None;self.uploads=0
        ctx=renderer.context
        def ext(name,ret,*args):
            addr=ctx.getproc(('gl'+name).encode())
            if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('Missing OpenGL function '+name)
            return ctx.fn(ret,*args)(addr)
        for name,ret,args in [('ActiveTexture',None,(U,)),('GenFramebuffers',None,(I,P)),('DeleteFramebuffers',None,(I,P)),('FramebufferTexture2D',None,(U,U,U,U,I)),('CheckFramebufferStatus',U,(U,)),('DeleteProgram',None,(U,))]:setattr(self,name,ext(name,ret,*args))
        for name,ret,args in [('GetIntegerv',None,(U,P)),('PushAttrib',None,(U,)),('PopAttrib',None,()),('Begin',None,(U,)),('End',None,()),('Vertex2f',None,(F,F)),('ColorMask',None,(C.c_ubyte,)*4)]:setattr(self,name,bind(ctx.gl,'gl'+name,ret,*args))
        try:
            self.shader=SceneShader(renderer,VERTEX,FRAGMENT,UNIFORMS);self.GenFramebuffers(1,C.byref(self.fbo));renderer.GenTextures(5,self.tex)
        except Exception:self.close();raise
    def get(self,k):
        a=I();self.GetIntegerv(k,C.byref(a));return a.value
    def close(self):
        if self.r.closed:return
        if self.shader:self.DeleteProgram(self.shader.program);self.shader=None
        if self.fbo.value:self.DeleteFramebuffers(1,C.byref(self.fbo));self.fbo=U()
        if any(self.tex):self.r.DeleteTextures(5,self.tex);self.tex=(U*5)()
        self.maps=None
    def render(self,maps,scalars=None,size=384,shape='Sphere',angle=35.,rotation=0.,tiling=1.,lighting='Studio',exposure=1.,glass_study=False,yaw=0.,pitch=0.,zoom=1.,pan_x=0.,pan_y=0.):
        r=self.r;s=self.shader;scalars=scalars or {};size=int(size)
        if not 1<=size<=1024:raise ValueError('Preview size out of range')
        oldfb=self.get(0x8CA6);oldread=self.get(0x8CAA);oldprog=self.get(0x8B8D);oldactive=self.get(0x84E0);oldtextures=[]
        oldpack=self.get(0x0D05);oldunpack=self.get(0x0CF5)
        self.PushAttrib(0x000FFFFF)
        try:
            for i in range(4):self.ActiveTexture(0x84C0+i);oldtextures.append(self.get(0x8069))
            r.BindFramebuffer(0x8D40,self.fbo.value);self.ActiveTexture(0x84C0);r.BindTexture(0x0DE1,self.tex[4]);r.PixelStorei(0x0D05,1);r.PixelStorei(0x0CF5,1)
            if self.size!=size:
                r.TexImage2D(0x0DE1,0,0x8058,size,size,0,0x1908,0x1401,None)
                for p in (0x2800,0x2801):r.TexParameteri(0x0DE1,p,0x2601)
                self.FramebufferTexture2D(0x8D40,0x8CE0,0x0DE1,self.tex[4],0)
                if self.CheckFramebufferStatus(0x8D40)!=0x8CD5:raise RuntimeError('PBR framebuffer incomplete')
                self.size=size
            for i,(key,default) in enumerate(DEFAULTS.items()):
                self.ActiveTexture(0x84C0+i);r.BindTexture(0x0DE1,self.tex[i])
                if maps is not self.maps:
                    a=np.ascontiguousarray(maps.get(key,np.array([[default]],dtype=np.float32)),dtype=np.float32);h,w=a.shape[:2]
                    r.TexImage2D(0x0DE1,0,0x8815,w,h,0,0x1907,0x1406,P(a.ctypes.data))
                    for p,v in ((0x2800,0x2601),(0x2801,0x2601),(0x2802,0x2901),(0x2803,0x2901)):r.TexParameteri(0x0DE1,p,v)
                    self.uploads+=1
            self.maps=maps
            r.Viewport(0,0,size,size);r.ReadBuffer(0x8CE0)
            for cap in (0x0B71,0x0C11,0x0BE2,0x0B44,0x0BC0,0x3000,0x8DB9,0x0B50,0x0B90):r.Disable(cap)
            r.PolygonMode(0x0408,0x1B02);self.ColorMask(1,1,1,1);s.use(s.program)
            for k,v in dict(albedo=0,orm=1,normalMap=2,heightMap=3,shape=SHAPES.index(shape),lighting=LIGHTING.index(lighting),glassStudy=int(glass_study),hasHeight=int('height' in maps)).items():s.int(s.locations[k],v)
            yaw,pitch=view_angles(shape,yaw,pitch)
            for k,v in dict(size=size,angle=angle,rotation=rotation,tiling=tiling,exposure=exposure,yaw=yaw,pitch=pitch,zoom=zoom,panX=pan_x,panY=pan_y,roughScale=scalars.get('roughness_scale',1),reflectance=scalars.get('reflectance',.5),metalGain=scalars.get('metal_gain',12),depth=scalars.get('parallax_depth',.03)).items():s.float(s.locations[k],float(v))
            self.Begin(0x0005)
            for x,y in ((-1,-1),(1,-1),(-1,1),(1,1)):self.Vertex2f(x,y)
            self.End();out=C.create_string_buffer(size*size*3);r.ReadPixels(0,0,size,size,0x1907,0x1401,out)
            error=r.GetError()
            if error:raise RuntimeError(f'PBR OpenGL error 0x{error:04x}')
            return Image.frombytes('RGB',(size,size),out.raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        finally:
            s.use(oldprog);r.BindFramebuffer(0x8CA9,oldfb);r.BindFramebuffer(0x8CA8,oldread);self.PopAttrib();r.PixelStorei(0x0D05,oldpack);r.PixelStorei(0x0CF5,oldunpack)
            for i,v in enumerate(oldtextures):self.ActiveTexture(0x84C0+i);r.BindTexture(0x0DE1,v)
            self.ActiveTexture(oldactive)
