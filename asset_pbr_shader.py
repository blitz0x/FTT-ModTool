"""Material Preview shader for real asset geometry; isolated from world and NPC shaders."""
import ctypes as C
from native_gl import U
from light_shader import SceneShader
from ftt.materials.pbr_gpu import FRAGMENT as PRIMITIVE
from ftt.materials.pbr_materials import SCALARS
VERTEX='''#version 120
uniform vec3 pointPosition; varying vec3 lightEye;
varying vec3 eyePos,vertexNormal;varying vec4 storedTangent;varying vec4 baseColor;varying vec2 uv;
void main(){lightEye=(gl_ModelViewMatrix*vec4(pointPosition,1.)).xyz;eyePos=(gl_ModelViewMatrix*gl_Vertex).xyz;vertexNormal=gl_NormalMatrix*gl_Normal;storedTangent=vec4(gl_NormalMatrix*gl_MultiTexCoord1.xyz,gl_MultiTexCoord1.w);baseColor=gl_Color;uv=gl_MultiTexCoord0.xy;gl_Position=ftransform();}'''
# Same environment and film curve as Material Studio. Derive tangent frame from real UVs.
ENV=PRIMITIVE[PRIMITIVE.index('vec3 unit('):PRIMITIVE.index('float checker(')]
ENV=ENV.replace('if(lighting==1)', '''if(lighting==4)return vec3(.035,.025,.045)+sat(r.y*.65+.45)*vec3(.35,.22,.18)+panel(r,vec3(-.75,.18,.5),.12,.08,5.,rr)*vec3(1,.45,.17);
 if(lighting==5)return vec3(.012,.018,.035)+sat(r.y*.65+.45)*vec3(.045,.085,.19)+panel(r,vec3(-.35,.75,.48),.08,.08,1.6,rr)*vec3(.55,.72,1.);
 if(lighting==1)''')
FRAGMENT='''#version 120
uniform sampler2D albedo,orm,normalMap,heightMap,paintMap;
uniform int textured,hasMaterial,hasORM,hasNormal,hasHeight,lighting,paintRole,diagnostic,flatNormal,geometricNormal,normalTwo,useStored;
uniform float exposure,pointPower,pointExtent;
varying vec3 lightEye;
uniform float angle,roughScale,reflectance,metalGain,depth;
varying vec3 eyePos,vertexNormal;varying vec4 storedTangent;varying vec4 baseColor;varying vec2 uv;
'''+ENV+'''
float paintValue(vec2 q){return dot(texture2D(paintMap,q).rgb,vec3(.299,.587,.114));}
void main(){
 vec4 source=textured!=0?texture2D(albedo,uv):vec4(1.);
 if(diagnostic==8&&textured!=0){vec2 c=floor(fract(uv)*16.);vec3 col=mod(c.x+c.y,2.)<.5?vec3(.16):vec3(.85);if(c.x<1.)col=vec3(.9,.22,.15);if(c.y<1.)col=vec3(.15,.7,.9);gl_FragColor=vec4(col,1.);return;}
 if(hasMaterial==0&&diagnostic<9){gl_FragColor=vec4(diagnostic==7?vec3(.3):source.rgb*baseColor.rgb,source.a*baseColor.a);return;}
 vec3 dx=dFdx(eyePos),dy=dFdy(eyePos);vec2 du=dFdx(uv),dv=dFdy(uv);
 vec3 faceN=unit(cross(dx,dy));vec3 n=geometricNormal!=0||length(vertexNormal)<.0001?faceN:unit(vertexNormal);
 vec3 t=vec3(1,0,0),b=vec3(0,1,0);float det=du.x*dv.y-dv.x*du.y;
 bool valid=abs(det)>1e-12&&length(n)>.5;
 if(valid){vec3 rawT=(dx*dv.y-dy*du.y)/det,rawB=(dy*du.x-dx*dv.x)/det;t=unit(rawT-n*dot(n,rawT));b=unit(cross(n,t))*sign(dot(cross(n,t),-rawB));valid=length(t)>.5&&length(b)>.5;}
 if(useStored!=0&&geometricNormal==0&&abs(storedTangent.w)>.5&&length(storedTangent.xyz)>.001){t=unit(storedTangent.xyz-n*dot(n,storedTangent.xyz));b=unit(cross(n,t))*sign(storedTangent.w);valid=length(t)>.5&&length(b)>.5;}
 if(diagnostic==9){gl_FragColor=vec4(n*.5+.5,1.);return;}
 if(diagnostic==10){gl_FragColor=vec4(valid? t*.5+.5:vec3(1,0,1),1.);return;}
 vec2 q=uv;vec3 v=vec3(0,0,1);
 if((hasHeight!=0||paintRole==4)&&valid&&flatNormal==0&&diagnostic!=11)q+=((paintRole==4?paintValue(q):texture2D(heightMap,q).r)-.5)*vec2(dot(v,t),dot(v,b))*depth;
 source=textured!=0?texture2D(albedo,q):vec4(1.);vec3 base=pow(source.rgb,vec3(2.2)),o=hasORM!=0?texture2D(orm,q).rgb:vec3(1,.65,0);
 if(paintRole==1)o.r=paintValue(q);else if(paintRole==2)o.g=paintValue(q);else if(paintRole==3)o.b=paintValue(q);
 if(hasNormal!=0&&valid&&flatNormal==0&&diagnostic!=11){vec3 nn=texture2D(normalMap,q).rgb*2.-1.;if(normalTwo!=0)nn.z=sqrt(max(0.,1.-dot(nn.xy,nn.xy)));nn.y=-nn.y;n=unit(n*max(.01,nn.z)+t*nn.x+b*nn.y);}
 if(diagnostic==11){base=vec3(.65);o=vec3(1.,.08,1.);}
 float nv=sat(dot(n,v)),rough=clamp(o.g*(diagnostic==11?1.:roughScale),0.,1.),metal=o.b;
 vec3 litBase=liftedBase(base,metal,diagnostic==11?12.:metalGain),f0=mix(vec3(.16*reflectance*reflectance),litBase,metal);
 vec3 env=environment(n*2.*nv-v,rough);vec3 spec=env*f0;
 float nl=sat(dot(n,unit(vec3(-sin(radians(angle))*.7,.65,.8))));vec3 ambient=lighting==5?vec3(.11,.16,.26):lighting==4?vec3(.25,.19,.20):vec3(.35);
 vec3 direct=lighting==5?vec3(.15,.23,.37):lighting==4?vec3(.85,.48,.22):vec3(.85);
 vec3 diffuse=litBase*(1.-metal)*(1.-f0)*pow(ambient*o.r+direct*nl,vec3(2.2));
 // Model-relative point source with distance attenuation and a GGX highlight.
 if(pointPower>0.){
   vec3 delta=lightEye-eyePos,l=unit(delta),h=unit(l+v);
   float ndl=sat(dot(n,l)),ndh=sat(dot(n,h)),vdh=sat(dot(v,h));
   float a=max(.045,rough);a*=a;float a2=a*a;
   float d=a2/(3.141593*pow(max(.0001,ndh*ndh*(a2-1.)+1.),2.));
   float k=pow(rough+1.,2.)/8.;
   float g=(nv/max(.001,nv*(1.-k)+k))*(ndl/max(.001,ndl*(1.-k)+k));
   vec3 f=f0+(1.-f0)*pow(1.-vdh,5.);
   float attenuation=pointPower/max(.035,dot(delta,delta)/(pointExtent*pointExtent));
   spec+=f*d*g/max(.001,4.*nv*ndl)*ndl*attenuation;
   diffuse+=litBase*(1.-metal)*(1.-f)*ndl*attenuation/3.141593;
 }
 vec3 result=pow(clamp((diffuse+spec)*exposure,0.,1.),vec3(1./2.2));
 if(diagnostic==1)result=pow(clamp(environment(n*2.*nv-v,0.)*exposure,0.,1.),vec3(1./2.2));
 else if(diagnostic==2)result=pow(clamp(spec*exposure,0.,1.),vec3(1./2.2));
 else if(diagnostic==3)result=vec3(rough);
 else if(diagnostic==4)result=vec3(metal);
 else if(diagnostic==5)result=vec3(o.r);
 else if(diagnostic==6)result=n*.5+.5;
 else if(diagnostic==7)result=hasORM!=0?vec3(.22,.85,.48):vec3(.9,.56,.18);
 gl_FragColor=vec4(result,source.a*baseColor.a);
}'''
class AssetPBRShader(SceneShader):
    def __init__(self,r):
        super().__init__(r,VERTEX,FRAGMENT,'albedo orm normalMap heightMap paintMap paintRole textured hasMaterial hasORM hasNormal hasHeight lighting angle roughScale reflectance metalGain depth diagnostic exposure pointPosition pointPower pointExtent flatNormal geometricNormal normalTwo useStored'.split())
        addr=r.context.getproc(b'glActiveTexture')
        if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('Multitexture unavailable')
        self.active=r.context.fn(None,U)(addr)
    def setup(self,options=None):
        self.use(self.program);k=self.locations
        for i,name in enumerate(('albedo','orm','normalMap','heightMap','paintMap')):self.int(k[name],i)
        options=options or {};self.int(k['useStored'],int(not options.get('generated_tangents',False)));self.int(k['flatNormal'],int(options.get('flat_normal',False)));self.int(k['geometricNormal'],int(options.get('geometric_normal',False)));self.int(k['lighting'],options.get('lighting',1));self.float(k['angle'],options.get('angle',35.));self.int(k['diagnostic'],options.get('diagnostic',0));self.float(k['exposure'],options.get('exposure',1.));self.vec3(k['pointPosition'],*options.get('point_position',(0.,0.,0.)));self.float(k['pointPower'],options.get('point_power',0.));self.float(k['pointExtent'],max(1.,options.get('point_extent',1.)))
    def part(self,r,path,tex,entry,paint=None):
        maps,scalars=entry or ({},{})
        from ftt.materials.mesh_uv_diagnostics import is_two_channel_normal
        self.int(self.locations['normalTwo'],is_two_channel_normal(maps.get('normal')))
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
