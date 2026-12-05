import unittest, math
from ftt.characters.body_studio import ShapeFrame, FACE_TARGETS, FACE_SLIDERS, piece_vertices, shape_frames, preset
from ftt.characters.character_preview import Piece, combine, load_pieces
from meshes import Mesh, parse_nif

class FaceStudioTests(unittest.TestCase):
    def setUp(self):
        self.verts=[(x,y,z) for x in (-10,10) for y in (-6,6) for z in (0,20)]
        self.frame=ShapeFrame(self.verts,True)
    def test_local_controls_and_symmetry(self):
        f=self.frame
        for name in FACE_TARGETS:
            t,w=FACE_SLIDERS[name];_,u,r=FACE_TARGETS[name]
            # A point inside each local region, slightly off center to test size/angle.
            x=(u+r*.22)*10;z=(t+w*.20)*20
            samples=[(x,6,z),(-x,6,z),(x,-6,z),(10,6,z),(x,6,20),(x,6,0)]
            with self.subTest(name=name):
                a=f.deform(samples,{name:100});b=f.deform(samples,{name:-100})
                self.assertGreater(math.dist(a[0],samples[0]),.001)
                self.assertAlmostEqual(a[0][0],-a[1][0]);self.assertAlmostEqual(a[0][1],a[1][1]);self.assertAlmostEqual(a[0][2],a[1][2]);self.assertEqual(a[2:],samples[2:]);self.assertEqual(b[2:],samples[2:]);self.assertEqual(f.deform(samples,{}),samples)
                for p,q,r in zip(samples,a,b):
                    for x,y,z in zip(p,q,r):self.assertAlmostEqual(y-x,x-z)
    def test_nose_direction_and_eye_spacing(self):
        f=self.frame
        nose=(1,6,7.8);eye=(4.3,6,11.4);mouth=(2,6,5.6)
        self.assertGreater(f.deform([nose],{'Nose tip':100})[0][1],nose[1]);self.assertLess(f.deform([nose],{'Nose length':100})[0][2],nose[2]);self.assertGreater(f.deform([eye],{'Eye spacing':100})[0][0],eye[0]);self.assertEqual(f.deform([mouth],{'Eye spacing':100})[0],mouth)
        self.assertEqual(f.deform([nose],{'Nose tip':100},False),f.deform([nose],{'Nose tip':100}))
    def test_regions_masks_and_unexportable_attachments(self):
        nose=(1,6,7.8);f=ShapeFrame(self.verts,True,masks=[['Face',.39,.15]])
        self.assertEqual(f.deform([nose],{'Nose tip':200}),[nose]);f=ShapeFrame(self.verts,True,regions={'Nose tip':[.70,.06]});self.assertEqual(f.deform([nose],{'Nose tip':200}),[nose])
        head=Piece('Head',Mesh(self.verts,[]));hair=Piece('Hair',Mesh([nose],[]));frames=shape_frames([head,hair]);self.assertEqual(piece_vertices(hair,{'Nose tip':200},frames),[nose]);self.assertEqual(preset({'Nose tip':200},{'Nose tip':[.70,.06]},[])['sliders'],{'Nose tip':200.})
    def test_bake_and_reload_new_face(self):
        from test_project_characters import ProjectCharacterTests,mesh_file
        from ftt.projects.project_characters import capture,restore,dec
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        c=f.c;verts=[(x,y,86+14*t) for x in (-5,-2,-1,1,2,5) for y in (-3,3) for t in (0,.28,.39,.43,.57,.69,1)]
        (f.root/'meshes/head.nif').write_bytes(mesh_file(verts));c.shape_values={'Nose tip':120,'Eye spacing':-60,'Lip width':50};pieces,_=load_pieces(c);head=next(p for p in pieces if p.label=='Head');expected=piece_vertices(head,c.shape_values,shape_frames(pieces));d=capture(c);self.assertFalse(d['error'],d['error']);nifs=[dec(b) for p,b in d['assets'].items() if p.endswith('.nif')];self.assertEqual(len(nifs),1);actual=parse_nif(nifs[0]);self.assertEqual(actual.faces,head.mesh.faces);self.assertEqual(actual.uvs,head.mesh.uvs);self.assertTrue(all(math.dist(a,b)<1e-4 for a,b in zip(expected,actual.vertices)));self.assertNotEqual(actual.vertices,head.mesh.vertices);fresh=Character(c.index,c.row,MeshLibrary(f.root));restore(fresh,d);self.assertEqual(fresh.shape_values,c.shape_values)
    def test_hide_hair_in_head_preview(self):
        from types import SimpleNamespace
        c=SimpleNamespace(shared_replacements={});m=Mesh([(0,0,0),(1,0,0),(0,0,1)],[(0,1,2)]);parts=[Piece('Head',m),Piece('Hair',m),Piece('Upper body',m)]
        self.assertEqual(len(combine(c,parts,head_only=True)[0].faces),2);self.assertEqual(len(combine(c,parts,head_only=True,hide_hair=True)[0].faces),1);self.assertEqual(len(combine(c,parts,hide_hair=True)[0].faces),3)

    def test_face_studio_ui(self):
        from test_project_characters import ProjectCharacterTests
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from core import World
        import time
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=f.m;s=RecordStudio(a,autoload=False);s.index=f.idx;s.root=f.root;s.selected=f.c.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            w.geometry('1100x700');w.open_face();a.update();b=w.shape_window
            self.assertTrue(w.head_only.get());self.assertEqual(b.tabs.index(b.tabs.select()),1);self.assertTrue(all(k in b.vars for k in FACE_SLIDERS));self.assertTrue(w.project_btn.winfo_ismapped());self.assertGreater(w.models[0].canvas.winfo_height(),100)
            b.vars['Nose tip'].set(150);b.apply();self.assertEqual(w.character.shape_values['Nose tip'],150);w.open_body();a.update();self.assertFalse(w.head_only.get());w.destroy();s.close()
        finally:a.destroy()
