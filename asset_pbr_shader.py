"""Material Preview shader for real asset geometry; isolated from world and NPC shaders."""
import ctypes as C
from native_gl import U
from light_shader import SceneShader
from ftt.materials.pbr_gpu import FRAGMENT as PRIMITIVE
from ftt.materials.pbr_materials import SCALARS
VERTEX='''#version 120
varying vec3 eyePos;varying vec4 baseColor;varying vec2 uv;
void main(){eyePos=(gl_ModelViewMatrix*gl_Vertex).xyz;baseColor=gl_Color;uv=gl_MultiTexCoord0.xy;gl_Position=ftransform();}'''
# Same environment and film curve as Material Studio. Derive tangent frame from real UVs.
ENV=PRIMITIVE[PRIMITIVE.index('vec3 unit('):PRIMITIVE.index('float checker(')]
FRAGMENT='''#version 120
uniform sampler2D albedo,orm,normalMap,heightMap,paintMap;
uniform int textured,hasMaterial,hasORM,hasNormal,hasHeight,lighting,paintRole;
uniform float angle,roughScale,reflectance,metalGain,depth;
varying vec3 eyePos;varying vec4 baseColor;varying vec2 uv;
'''+ENV+'''
float paintValue(vec2 q){return dot(texture2D(paintMap,q).rgb,vec3(.299,.587,.114));}
void main(){
 vec4 source=textured!=0?texture2D(albedo,uv):vec4(1.);
 if(hasMaterial==0){gl_FragColor=vec4(source.rgb*baseColor.rgb,source.a*baseColor.a);return;}
 vec3 dx=dFdx(eyePos),dy=dFdy(eyePos);vec2 du=dFdx(uv),dv=dFdy(uv);
 vec3 n=unit(cross(dx,dy)),t=vec3(1,0,0),b=vec3(0,1,0);float det=du.x*dv.y-dv.x*du.y;
 bool valid=abs(det)>1e-12&&length(n)>.5;
 if(valid){t=unit((dx*dv.y-dy*du.y)/det);b=unit((dy*du.x-dx*dv.x)/det);}
 vec2 q=uv;vec3 v=vec3(0,0,1);
 if((hasHeight!=0||paintRole==4)&&valid)q+=((paintRole==4?paintValue(q):texture2D(heightMap,q).r)-.5)*vec2(dot(v,t),dot(v,b))*depth;
 source=texture2D(albedo,q);vec3 base=pow(source.rgb,vec3(2.2)),o=hasORM!=0?texture2D(orm,q).rgb:vec3(1,.65,0);
 if(paintRole==1)o.r=paintValue(q);else if(paintRole==2)o.g=paintValue(q);else if(paintRole==3)o.b=paintValue(q);
 if(hasNormal!=0&&valid){vec3 nn=texture2D(normalMap,q).rgb*2.-1.;n=unit(n*max(.01,nn.z)+t*nn.x+b*nn.y);}
 float nv=sat(dot(n,v)),rough=clamp(o.g*roughScale,0.,1.),metal=o.b;
 vec3 litBase=liftedBase(base,metal,metalGain),f0=mix(vec3(.16*reflectance*reflectance),litBase,metal);
 vec3 env=environment(n*2.*nv-v,rough);vec3 spec=env*f0;
 float nl=sat(dot(n,unit(vec3(-sin(radians(angle))*.7,.65,.8))));vec3 diffuse=litBase*(1.-metal)*(1.-f0)*pow(.35*o.r+.85*nl,2.2);
 gl_FragColor=vec4(pow(clamp(diffuse+spec,0.,1.),vec3(1./2.2)),source.a*baseColor.a);
}'''
class AssetPBRShader(SceneShader):
    def __init__(self,r):
        super().__init__(r,VERTEX,FRAGMENT,'albedo orm normalMap heightMap paintMap paintRole textured hasMaterial hasORM hasNormal hasHeight lighting angle roughScale reflectance metalGain depth'.split())
        addr=r.context.getproc(b'glActiveTexture')
        if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('Multitexture unavailable')
        self.active=r.context.fn(None,U)(addr)
    def setup(self):
        self.use(self.program);k=self.locations
        for i,name in enumerate(('albedo','orm','normalMap','heightMap','paintMap')):self.int(k[name],i)
        self.int(k['lighting'],1);self.float(k['angle'],35.)
    def part(self,r,path,tex,entry,paint=None):
        maps,scalars=entry or ({},{})
        self.int(self.locations['textured'],bool(tex));self.int(self.locations['hasMaterial'],bool(tex and entry))
        for i,(role,flag) in enumerate((('orm','hasORM'),('normal','hasNormal'),('height','hasHeight')),1):
            self.active(0x84C0+i);handle=0
            if tex and role in maps:
                from native_gl import LiveTexture
                key='asset-pbr/'+path+'/'+role;value=maps[role]
                handle=r.texture_live(key,value) if isinstance(value,LiveTexture) else r.texture(key,value,preview=True)
            r.BindTexture(0x0DE1,handle);self.int(self.locations[flag],bool(handle))
        self.active(0x84C4);handle=r.texture_live(paint[1],paint[2]) if tex and paint else 0
        r.BindTexture(0x0DE1,handle);self.int(self.locations['paintRole'],paint[0] if handle else 0)
        self.active(0x84C0);r.BindTexture(0x0DE1,tex or 0)
        for uniform,field in (('roughScale','roughness_scale'),('reflectance','reflectance'),('metalGain','metal_gain'),('depth','parallax_depth')):self.float(self.locations[uniform],scalars.get(field,SCALARS[field][2]))
    def finish(self,r):
        for i in (1,2,3,4):self.active(0x84C0+i);r.BindTexture(0x0DE1,0)
        self.active(0x84C0);self.use(0)
