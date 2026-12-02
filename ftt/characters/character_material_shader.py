"""Game-approximate character materials; tangent detail, gloss and color response.
Not Bethesda's shader or FaceGen texture synthesis. No mesh or texture writes.
"""
from light_shader import SceneShader
from native_gl import U
from preview_lighting import DIRECTIONS
import ctypes as C

VERTEX='''#version 120
varying vec3 position;
varying vec4 baseColor;
varying vec2 uv;
void main(){
 position=gl_Vertex.xyz;
 baseColor=gl_Color;
 uv=gl_MultiTexCoord0.xy;
 gl_Position=ftransform();
}'''
FRAGMENT='''#version 120
uniform sampler2D tex;
uniform sampler2D normalTex;
uniform int textured;
uniform int hasNormal;
uniform vec3 lightDir;
uniform vec3 viewDir;
uniform float exposure;
uniform float saturation;
uniform float normalStrength;
uniform float specularStrength;
uniform float fill;
uniform int skin;
uniform float skinTone;
uniform float warmth;
uniform float skinSaturation;
varying vec3 position;
varying vec4 baseColor;
varying vec2 uv;
void main(){
 vec4 t=textured!=0?texture2D(tex,uv):vec4(1.);
 vec3 shade=mix(baseColor.rgb*exposure,vec3(exposure),fill);
 vec3 color=t.rgb*shade;
 if(skin!=0){
  float lum=dot(color,vec3(.299,.587,.114));
  color=mix(vec3(lum),color,skinSaturation);
  color*=skinTone*vec3(1.+warmth*.30,1.,1.-warmth*.30);
 }
 float gray=dot(color,vec3(.299,.587,.114));
 color=mix(vec3(gray),color,saturation);
 if(hasNormal!=0){
  vec3 dp1=dFdx(position), dp2=dFdy(position);
  vec2 du1=dFdx(uv), du2=dFdy(uv);
  float det=du1.x*du2.y-du2.x*du1.y;
  vec3 n=cross(dp1,dp2);
  if(abs(det)>1e-10 && length(n)>1e-8){
   n=normalize(n);
   vec3 tangent=normalize((dp1*du2.y-dp2*du1.y)/det);
   vec3 bitangent=normalize((dp2*du1.x-dp1*du2.x)/det);
   vec4 ns=texture2D(normalTex,uv);
   vec3 detail=ns.xyz*2.-1.;
   vec3 mapped=normalize(tangent*detail.x+bitangent*detail.y+n*max(.05,detail.z));
   vec3 l=normalize(lightDir);
   float delta=max(0.,dot(mapped,l))-max(0.,dot(n,l));
   color*=clamp(1.+delta*.48*normalStrength,.65,1.35);
   vec3 halfv=normalize(l+normalize(viewDir));
   float shine=pow(max(0.,dot(mapped,halfv)),20.)*ns.a*.12*specularStrength;
   color+=vec3(shine)*exposure;
  }
 }
 gl_FragColor=vec4(clamp(color,0.,1.),baseColor.a*t.a);
}'''

class CharacterMaterialShader(SceneShader):
    def __init__(self,r):
        super().__init__(r,VERTEX,FRAGMENT,('tex','normalTex','textured','hasNormal','lightDir','viewDir','exposure','saturation','normalStrength','specularStrength','fill','skin','skinTone','warmth','skinSaturation'))
        addr=r.context.getproc(b'glActiveTexture')
        if not addr or addr in (1,2,3,C.c_void_p(-1).value):raise RuntimeError('Multitexture unavailable')
        self.active=r.context.fn(None,U)(addr)
    def setup_preview(self,cam,preview,exposure):
        self.use(self.program);k=self.locations
        self.int(k['tex'],0);self.int(k['normalTex'],1);self.float(k['exposure'],exposure)
        self.vec3(k['lightDir'],*DIRECTIONS[preview[2]])
        from preview_materials import validated
        settings=validated(getattr(cam,'preview_materials',None))
        for uniform,field in (('saturation','saturation'),('normalStrength','normal'),('specularStrength','specular'),('fill','fill'),('skinTone','skin_tone'),('warmth','warmth'),('skinSaturation','skin_saturation')):
            self.float(k[uniform],getattr(settings,field)/100)
        c,s,sp,cp=cam.axes();self.vec3(k['viewDir'],*getattr(cam,'spin_basis',(None,None,(s*cp,-c*cp,sp)))[2])
    def material(self,r,tex,normal,skin=False):
        self.int(self.locations['skin'],int(bool(skin and tex)))
        self.int(self.locations['textured'],int(bool(tex)));self.int(self.locations['hasNormal'],int(bool(normal)))
        self.active(0x84C1);r.BindTexture(0x0DE1,normal or 0);self.active(0x84C0)
        if tex:r.BindTexture(0x0DE1,tex)
    def finish(self,r):
        self.active(0x84C1);r.BindTexture(0x0DE1,0);self.active(0x84C0);self.use(0)
