import math, unittest
from ftt.characters.body_studio import ShapeFrame, shape_frames, piece_vertices
from ftt.characters.character_preview import Piece
from meshes import Mesh


def neck_head():
    # 10-unit neck below 20-unit cranial face, facing +Y.
    v=[]
    for z in range(31):
        front=0 if z<8 else min(6,(z-8)*3) if z<24 else max(0,6-(z-24))
        for x in (-5,-1,0,1,5):
            v.extend([(x,-5,z),(x,front,z)])
    return v


class FaceCalibrationTests(unittest.TestCase):
    def test_neck_inclusive_reference(self):
        v=neck_head();f=ShapeFrame(v,True)
        self.assertEqual(f.calibration,'anterior chin profile')
        self.assertGreater(f.lo,8);self.assertLess(f.lo,11)
        for name in ('Eye height','Nose tip','Lip projection','Brow height'):
            t,_=f.zone(name);z=f.lo+f.height*t
            self.assertGreater(z,30*t)
            x=2.15 if 'Eye' in name or 'Brow' in name else 0
            self.assertGreater(f.region_weight((x,6,z),name),.5)
            self.assertEqual(f.region_weight((x,0,2),name),0)
        self.assertEqual(f.deform([(0,0,0),(0,0,3)],{'Face depth':200,'Jaw width':200}),[(0,0,0),(0,0,3)])

    def test_paired_eyelid_landmark_anchors_region(self):
        v=neck_head();faces=[]
        for x in (-2,2):
            start=len(v);n=12;z=21.5
            for r in (.65,1.15):
                v.extend((x+r*math.cos(2*math.pi*i/n),6,z+r*.5*math.sin(2*math.pi*i/n)) for i in range(n))
            for i in range(n):
                a=start+i;b=start+(i+1)%n;faces.extend([(a,b,b+n),(a,b+n,a+n)])
        head=Piece('Head',Mesh(v,faces));eye=Piece('Left eye',Mesh([(-2,6,21.5)],[]))
        frame=shape_frames([head,eye])[1]
        self.assertEqual(frame.calibration,'paired eyelid landmarks')
        self.assertAlmostEqual(frame.lo+frame.height*.57,21.5)
        self.assertGreater(piece_vertices(eye,{'Eye height':100},(None,frame))[0][2],21.5)
        masked=shape_frames([head,eye],masks=[['Face',.57,.1]])[1]
        self.assertEqual(masked.region_weight((-2,6,21.5),'Eye height'),0)
        manual=shape_frames([head,eye],regions={'Eye height':[.7,.04]})[1]
        self.assertEqual(manual.region_weight((-2,6,21.5),'Eye height'),0)
        self.assertEqual(head.mesh.vertices,v)

    def test_body_and_sparse_fallback(self):
        head=Piece('Head',Mesh(neck_head(),[]));body=Piece('Upper body',Mesh([(-10,-4,-70),(10,4,0)],[]))
        b,f=shape_frames([body,head]);self.assertEqual(b.lo,-70);self.assertAlmostEqual(b.height,70/.86)
        sparse=ShapeFrame([(-5,-4,0),(5,4,30)],True);self.assertEqual(sparse.lo,0)

    def test_calibrated_export_matches_preview(self):
        from test_project_characters import ProjectCharacterTests, mesh_file
        from ftt.characters.character_preview import load_pieces
        from ftt.projects.project_characters import capture, dec
        from meshes import parse_nif
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        v=[(x,y,z+70) for x,y,z in neck_head()]
        (f.root/'meshes/head.nif').write_bytes(mesh_file(v))
        c=f.c;c.shape_values={'Eye height':100,'Nose tip':100,'Lip projection':80}
        pieces,_=load_pieces(c);head=next(p for p in pieces if p.label=='Head');frames=shape_frames(pieces)
        self.assertGreater(frames[1].lo,78)
        expected=piece_vertices(head,c.shape_values,frames);saved=capture(c)
        self.assertFalse(saved['error'],saved['error'])
        nifs=[parse_nif(dec(raw)) for path,raw in saved['assets'].items() if path.endswith('.nif')]
        self.assertEqual(len(nifs),1);self.assertEqual(nifs[0].faces,head.mesh.faces)
        self.assertTrue(all(math.dist(a,b)<1e-4 for a,b in zip(nifs[0].vertices,expected)))
        self.assertEqual(nifs[0].vertices[:10],head.mesh.vertices[:10])
