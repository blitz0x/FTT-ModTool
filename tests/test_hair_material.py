import io,struct,unittest
from types import SimpleNamespace
from PIL import Image
from meshes import parse_nif, Reader
from ftt.characters.character_preview import Piece,combine
from ftt.characters.hair_material import alpha_range,mask_texture
from test_gpu import textured_nif
from test_armor_preview import alpha_nif


def dds(alpha):
    f=io.BytesIO();Image.new('RGBA',(8,8),(230,0,0,alpha)).save(f,format='DDS');return f.getvalue()


def with_vertex_alpha():
    raw=textured_nif();r=Reader(raw);r.skip(raw.index(b'\n')+1);ver,endian,user,num,bs=r.get('IBIII');r.skip(3)
    types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(num)];sizes=[r.get('I') for _ in range(num)];assert r.get('III')==(0,0,0)
    blocks=[r.take(n) for n in sizes];roots=r.take(len(raw)-r.p)
    # Geometry header 9 bytes + 36 vertex bytes + 2 flags + 1 normals flag + 16 bounds.
    off=64;assert blocks[1][off]==0
    blocks[1]=blocks[1][:off]+b'\1'+struct.pack('<12f',1,1,1,0,1,1,1,.5,1,1,1,1)+blocks[1][off+1:]
    prop=bytearray(blocks[2]);struct.pack_into('<I',prop,18,0x40008);blocks[2]=bytes(prop)
    return raw[:raw.index(b'\n')+1]+struct.pack('<IBIII',ver,endian,user,num,bs)+b'\0\0\0'+struct.pack('<H',len(types))+b''.join(struct.pack('<I',len(t))+t for t in types)+struct.pack('<4H4I',*ids,*map(len,blocks))+struct.pack('<III',0,0,0)+b''.join(blocks)+roots

class HairMaterialTests(unittest.TestCase):
    def combined(self,raw,alpha,kind='Hair'):
        m=parse_nif(raw,True);m.textures['textures/rock.dds']=dds(alpha)
        return combine(SimpleNamespace(shape_values={}),[Piece(kind,m)])[0]
    def test_fallback_only_for_hair_with_alpha(self):
        hair=self.combined(textured_nif(),128);self.assertEqual(hair.blend_ranges,{0:True});self.assertEqual(hair.alpha_modes,{0:(0x204,1/255)})
        self.assertEqual(self.combined(textured_nif(),255).blend_ranges,{})
        self.assertEqual(self.combined(textured_nif(),128,'Head').blend_ranges,{})
        self.assertIn('DDS alpha (128, 128)',hair.hair_material_report[0])
    def test_preserve_authored_alpha(self):
        m=self.combined(alpha_nif(0x200|(4<<10),128),20);self.assertEqual(m.alpha_modes,{0:(0x204,128/255)});self.assertEqual(m.blend_ranges,{})
    def test_vertex_opacity_read_and_apply(self):
        raw=with_vertex_alpha();mesh=parse_nif(raw,True);self.assertEqual(mesh.vertex_alpha,[0,.5,1]);self.assertEqual(mesh.shader_flags,{0:0x40008})
        m=self.combined(raw,255);self.assertEqual(m.alphas,[0,.5,1]);self.assertEqual(m.blend_ranges,{0:True});self.assertEqual(self.combined(raw,255,'Head').alphas,[1,1,1])
    def test_alpha_mask(self):
        raw=dds(64);self.assertEqual(alpha_range(raw,'test-mask'),(64,64))
        with Image.open(io.BytesIO(mask_texture(raw))) as im:self.assertEqual(im.convert('RGB').getpixel((0,0)),(64,64,64))
    def test_inherited_alpha(self):
        from meshes import IDENTITY
        raw=textured_nif();r=Reader(raw);r.skip(raw.index(b'\n')+1);ver,endian,user,num,bs=r.get('IBIII');r.skip(3)
        types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(num)];sizes=[r.get('I') for _ in range(num)];assert r.get('III')==(0,0,0)
        blocks=[r.take(n) for n in sizes]
        types.extend([b'NiAlphaProperty',b'NiNode']);ids.extend([4,5]);blocks.append(struct.pack('<iiiHB',-1,0,-1,0x200|(4<<10),64))
        blocks.append(struct.pack('<iiiI3f9ffIiiii',-1,0,-1,14,0,0,0,*IDENTITY,1.,1,4,-1,1,0)+struct.pack('<I',0))
        data=raw[:raw.index(b'\n')+1]+struct.pack('<IBIII',ver,endian,user,len(blocks),bs)+b'\0\0\0'+struct.pack('<H',len(types))+b''.join(struct.pack('<I',len(t))+t for t in types)+struct.pack('<6H6I',*ids,*map(len,blocks))+struct.pack('<III',0,0,0)+b''.join(blocks)+struct.pack('<Ii',1,5)
        self.assertEqual(parse_nif(data,True).alpha_modes,{0:(0x204,64/255)})
    def test_dxt5_opacity(self):
        from test_gpu import dds as dxt1
        header=bytearray(dxt1()[:128]);header[84:88]=b'DXT5';struct.pack_into('<II',header,76,32,4)
        # Both alpha endpoints fixed, first half index 0 and second half index 1.
        data=bytes(header)+bytes((255,0))+sum((i>=8)<<(3*i) for i in range(16)).to_bytes(6,'little')+struct.pack('<HHI',0xf800,0xf800,0)
        self.assertEqual(alpha_range(data,'bc3'),(0,255))
    def test_opengl_transparent_card(self):
        from native_gl import Renderer
        from viewport import Camera
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0)
        def pixel(m):r.begin(cam);r.draw(m);return r.pixel(80,60,120)&255
        transparent=pixel(self.combined(textured_nif(),0));half=pixel(self.combined(textured_nif(),128));opaque=pixel(self.combined(textured_nif(),255))
        self.assertLess(transparent,half);self.assertLess(half,opaque);self.assertLess(transparent,25);self.assertGreater(opaque,90)
