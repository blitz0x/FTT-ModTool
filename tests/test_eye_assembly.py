import unittest,struct
from dataclasses import replace
from meshes import Mesh,parse_nif,Reader,IDENTITY
from ftt.characters.character_preview import Piece,aligned_pieces,load_pieces,combine
from test_gpu import textured_nif
from test_meshes import P


def skin_fixture():
    raw=textured_nif();r=Reader(raw);r.skip(raw.index(b'\n')+1);r.get('IBIII');[r.skip(r.get('B')) for _ in range(3)]
    types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(4)];sizes=[r.get('I') for _ in range(4)];r.skip(12);blocks=[r.take(n) for n in sizes];shape=bytearray(blocks[0]);struct.pack_into('<i',shape,len(shape)-4,4);blocks[0]=bytes(shape)
    types.extend([b'NiSkinInstance',b'NiSkinData']);blocks.extend([P('iiiI',5,-1,-1,0),P('9f3ffIB',*IDENTITY,0,0,-90,1,0,0)])
    return raw[:raw.index(b'\n')+1]+P('IBIII',0x14020007,1,11,len(blocks),34)+b'\0\0\0'+P('H',len(types))+b''.join(P('I',len(t))+t for t in types)+P('6H6I',*range(6),*map(len,blocks))+P('III',0,0,0)+b''.join(blocks)+P('Ii',1,0)

class EyeAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.head=Mesh([(-5,-4,80),(5,-4,80),(-5,4,100),(5,4,100),(-2,-4,93),(2,-4,93)],[(0,1,4),(2,3,5),(0,2,4),(1,3,5)])
        self.eye=Mesh([(-.8,-.8,-.8),(.8,-.8,-.8),(0,.8,.8)],[(0,1,2)],[(0,0),(1,0),(.5,1)],[(0,1,'textures/eyes.dds')])
    def test_preview_gaze_is_rigid_and_non_destructive(self):
        from ftt.characters.character_preview import preview_eye_gaze
        import math
        source=self.eye.vertices[:];out=preview_eye_gaze(source,self.head,30)
        self.assertNotEqual(out,source);self.assertEqual(source,self.eye.vertices)
        self.assertAlmostEqual(math.dist(out[0],out[1]),math.dist(source[0],source[1]))
        self.assertIs(preview_eye_gaze(source,self.head,0),source)
        paired=[(-4,0,90),(4,0,90),(0,1,91)];self.assertIs(preview_eye_gaze(paired,self.head,30),paired)
    def test_local_eyes_are_separate_without_mutation(self):
        pieces,notes=aligned_pieces([Piece('Head',self.head),Piece('Left eye',self.eye),Piece('Right eye',self.eye)],[])
        self.assertEqual(len(pieces),3);left,right=pieces[1:];self.assertTrue(left.preview_placement and right.preview_placement)
        self.assertLess(sum(left.mesh.bounds[0])/2,0);self.assertGreater(sum(right.mesh.bounds[0])/2,0);self.assertGreater(sum(left.mesh.bounds[1])/2,0);self.assertGreater(sum(right.mesh.bounds[1])/2,0)
        self.assertGreater(left.mesh.bounds[2][0],80);self.assertEqual(self.eye.bounds[2],(-.8,.8));self.assertEqual(left.mesh.uvs,self.eye.uvs);self.assertEqual(right.mesh.faces,self.eye.faces);self.assertEqual(len(notes),2)
    def test_rear_eye_relocated_even_at_correct_height(self):
        from ftt.characters.character_preview import CHARACTER_FRONT_YAW, CHARACTER_BACK_YAW
        from viewport import Camera
        wrong=replace(self.eye,vertices=[(x-2,y-3,z+93) for x,y,z in self.eye.vertices])
        pieces,notes=aligned_pieces([Piece('Head',self.head),Piece('Left eye',wrong)],[])
        self.assertTrue(pieces[1].preview_placement)
        self.assertGreater(sum(pieces[1].mesh.bounds[1])/2,0)
        self.assertLess(sum(wrong.bounds[1])/2,0)
        cam=Camera(yaw=CHARACTER_FRONT_YAW,pitch=0,extent=30)
        self.assertLess(cam.project(0,4,93)[2],cam.project(0,-4,93)[2])
        cam.yaw=CHARACTER_BACK_YAW
        self.assertGreater(cam.project(0,4,93)[2],cam.project(0,-4,93)[2])
    def test_bind_transform_read_only(self):
        raw=skin_fixture();normal=parse_nif(raw);preview=parse_nif(raw,True)
        self.assertEqual(normal.vertices,preview.vertices);self.assertFalse(normal.bind_vertices);self.assertEqual(preview.bind_vertices,[(x,y,z+90) for x,y,z in normal.vertices])
        m=replace(self.eye,bind_vertices=[(x-2,y+3,z+93) for x,y,z in self.eye.vertices]);pieces,notes=aligned_pieces([Piece('Head',self.head),Piece('Left eye',m)],[])
        self.assertEqual(pieces[1].mesh.vertices,m.bind_vertices);self.assertTrue(pieces[1].preview_placement);self.assertIn('bind coordinates',notes[0])
    def test_aligned_parts_unchanged_and_outliers_not_invented(self):
        eye=replace(self.eye,vertices=[(x-2,y+3,z+93) for x,y,z in self.eye.vertices]);bad=Mesh([(0,0,0),(999,0,0),(0,0,1)],[(0,1,2)])
        pieces,notes=aligned_pieces([Piece('Head',self.head),Piece('Left eye',eye),Piece('Right eye',bad),Piece('Mouth',bad)],[])
        self.assertEqual([p.label for p in pieces],['Head','Left eye']);self.assertIs(pieces[1].mesh,eye);self.assertFalse(pieces[1].preview_placement);self.assertEqual(len(notes),2)
    def test_eyelid_opening_detected(self):
        import math
        from ftt.characters.character_preview import eye_socket
        vs=list(self.head.vertices);fs=list(self.head.faces);offset=len(vs);n=12
        for rad in (.75,1.4):
            vs.extend((-2+rad*math.cos(2*math.pi*i/n),4,93+rad*.65*math.sin(2*math.pi*i/n)) for i in range(n))
        for i in range(n):
            a=offset+i;b=offset+(i+1)%n;fs.extend([(a,b,b+n),(a,b+n,a+n)])
        h=Mesh(vs,fs);socket=eye_socket(h,-1);self.assertIsNotNone(socket);self.assertAlmostEqual(socket[0],-2);self.assertAlmostEqual(socket[2],93)
        pieces,notes=aligned_pieces([Piece('Head',h),Piece('Left eye',self.eye)],[]);self.assertIn('eyelid opening',notes[0]);self.assertTrue(pieces[1].preview_placement)
    def test_race_same_path_both_eye_slots_and_texture(self):
        from test_character_preview import CharacterPreviewTests
        from ftt.characters.character_workshop import Resource
        f=CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups);c=f.c
        left=next(r for r in c.resources if r.label.startswith('Left eye mesh'))
        c.resources.append(replace(left,label='Right eye mesh (shared race)',slot=999));c.original_resources=tuple(c.resources)
        # Shared paired fixture is wide; actual assembly includes it just once, but separate slot loads are retained when geometry is local and small.
        from unittest.mock import patch
        from meshes import MeshLibrary
        real=MeshLibrary.load
        def load(lib,path,**kw):
            if path==left.path:return self.eye
            if path.endswith('head.nif'):return self.head
            return real(lib,path,**kw)
        with patch.object(MeshLibrary,'load',load):pieces,notes=load_pieces(c)
        eyes=[p for p in pieces if p.label.endswith('eye')];self.assertEqual(len(eyes),2)
        self.assertTrue(all(p.resource.row.typ=='EYES' and p.original for p in eyes))
        c.replace(eyes[0].resource,f.raw);m,_,_=combine(c,eyes,True);self.assertIn(f.raw,m.textures.values())

class RimFitTests(unittest.TestCase):
    def make_head(self):
        import math
        vs=[(-5,-4,80),(5,-4,80),(-5,4,100),(5,4,100)];fs=[]
        for side in (-1,1):
            offset=len(vs);n=16
            for r in (.8,1.4):
                vs.extend((side*2+r*math.cos(2*math.pi*i/n),4,93+r*.65*math.sin(2*math.pi*i/n)) for i in range(n))
            for i in range(n):
                a=offset+i;b=offset+(i+1)%n;fs.extend([(a,b,b+n),(a,b+n,a+n)])
        return Mesh(vs,fs)
    def eye(self,center):
        # A triangulated front and back surface, deliberately recessed.
        import math
        x,y,z=center;n=32
        vertices=[(x,y+1.1,z),(x,y-1.1,z)]+[(x+1.1*math.cos(2*math.pi*i/n),y,z+1.1*math.sin(2*math.pi*i/n)) for i in range(n)]
        faces=[(pole,2+i,2+(i+1)%n) for pole in (0,1) for i in range(n)]
        return Mesh(vertices,faces)
    def test_depth_moves_forward_and_is_idempotent(self):
        from ftt.characters.character_preview import fit_eye_to_rim,eye_rim,eye_surface_depth
        import math
        head=self.make_head();eye=self.eye((-2,3.0,93));source=eye.vertices[:]
        out,delta=fit_eye_to_rim(eye.vertices,eye.faces,head,-1)
        self.assertIsNotNone(delta);self.assertGreater(delta[1],0)
        self.assertEqual(source,eye.vertices)
        self.assertAlmostEqual(math.dist(out[0],out[4]),math.dist(source[0],source[4]))
        for x,y,z in eye_rim(head,-1):self.assertLess(abs(eye_surface_depth(out,eye.faces,x,z)-y),.5)
        again,delta2=fit_eye_to_rim(out,eye.faces,head,-1);self.assertAlmostEqual(delta2[1],0,places=6)
    def test_actual_deformed_head_refit(self):
        from ftt.characters.character_preview import fit_eye_to_rim
        head=self.make_head();eye=self.eye((-2,3,93));out,_=fit_eye_to_rim(eye.vertices,eye.faces,head,-1)
        new_head=replace(head,vertices=[(x,y+.4,z) for x,y,z in head.vertices]);new,delta=fit_eye_to_rim(out,eye.faces,new_head,-1)
        self.assertAlmostEqual(delta[1],.4,places=6)
    def test_reject_unrelated_geometry(self):
        from ftt.characters.character_preview import fit_eye_to_rim
        h=self.make_head();eye=self.eye((2,3,93));out,delta=fit_eye_to_rim(eye.vertices,eye.faces,h,-1);self.assertIs(out,eye.vertices);self.assertIsNone(delta)
