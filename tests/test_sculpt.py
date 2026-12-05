import unittest,math,time
from unittest.mock import patch
from types import SimpleNamespace
from sculpt import Field,validate,hit,drag_vector
from ftt.characters.body_studio import shape_frames,piece_vertices
from ftt.characters.character_preview import load_pieces,resolved_pieces
from ftt.projects.project_characters import capture,restore,dec,key
from ftt.characters.character_workshop import Character
from meshes import Mesh,MeshLibrary,parse_nif
from viewport import Camera
from core import World,export_archive
import test_project_characters

class SculptTests(unittest.TestCase):
    def dab(self,tool='Grab',center=(5,0,40),v=(2,0,0),r=10,mirror=True,scope='Body'):
        return [scope,tool,center,r,v,1.,mirror]
    def test_mirror_falloff_mask(self):
        d=self.dab();f=Field(validate([d]),'Body',0)
        self.assertEqual(f.apply((5,0,40),(5,0,40),1),(7,0,40));self.assertEqual(f.apply((-5,0,40),(-5,0,40),1),(-7,0,40));self.assertEqual(f.apply((5,0,55),(5,0,55),1),(5,0,55))
        mask=self.dab('Mask',v=(0,0,0));f=Field(validate([d,mask]),'Body',0);self.assertEqual(f.apply((5,0,40),(5,0,40),1),(5,0,40))
        f=Field(validate([d,mask,self.dab('Unmask',v=(0,0,0))]),'Body',0);self.assertEqual(f.apply((5,0,40),(5,0,40),1),(7,0,40))
        self.assertEqual(f.apply((5,0,40),(5,0,40),0),(5,0,40))
    def test_push_pull_and_smooth(self):
        for tool,sign in [('Inflate',1),('Deflate',-1)]:
            f=Field(validate([self.dab(tool,v=(0,1,0),mirror=False)]),'Body',0);self.assertGreater(sign*f.apply((5,0,40),(5,0,40),1)[1],0)
        f=Field(validate([self.dab('Smooth',v=(0,1,0),mirror=False)]),'Body',0);self.assertLess(f.apply((5,3,40),(5,3,40),1)[1],3)
    def test_picking_front_surface_and_reference(self):
        verts=[(-5,2,-5),(5,2,-5),(0,2,5),(-5,-2,-5),(5,-2,-5),(0,-2,5)];m=Mesh(verts,[(0,1,2),(3,4,5)]);ref=Mesh([(x,y,z+10) for x,y,z in verts],m.faces);c=Camera(yaw=0,pitch=0,width=300,height=300,extent=20,exaggeration=1)
        p,n=hit(c,m,ref,150,150);self.assertAlmostEqual(p[1],-2);self.assertAlmostEqual(p[2],10);self.assertAlmostEqual(n[1],-1);self.assertIsNone(hit(c,m,ref,150,150,{0}));self.assertGreater(drag_vector(c,10,0,10)[0],0)
    def test_validation(self):
        for bad in ([self.dab(r=0)],[self.dab(v=(float('nan'),0,0))],[self.dab(v=(100,0,0))],[self.dab()]*257):
            with self.assertRaises(ValueError):validate(bad)

class SculptExportTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.c=f.c
    def test_sculpt_only_project_export_matches_preview(self):
        c=self.c;c.sculpt_strokes=validate([['Body','Grab',[10,5,61.5],12,[4,0,0],1,True],['Face','Inflate',[5,3,92.72],5,[0,1,0],.7,True]])
        pieces,_=load_pieces(c,None);pieces=resolved_pieces(c,pieces,True);frames=shape_frames(pieces,strokes=c.sculpt_strokes)
        d=capture(c);self.assertFalse(d['error'],d['error']);nifs=[parse_nif(dec(raw)) for p,raw in d['assets'].items() if p.endswith('.nif')];self.assertEqual(len(nifs),2)
        for p in pieces:
            if p.label not in ('Upper body','Head'):continue
            expected=piece_vertices(p,{},frames);actual=next(n for n in nifs if len(n.vertices)==len(expected));self.assertTrue(all(math.dist(a,b)<.0001 for a,b in zip(expected,actual.vertices)));self.assertEqual(actual.faces,p.mesh.faces);self.assertNotEqual(expected,p.mesh.vertices)
        fresh=Character(c.index,c.row,MeshLibrary(self.f.root));restore(fresh,d);self.assertEqual(fresh.sculpt_strokes,c.sculpt_strokes)
        w=World(size=1);w.project_characters[key(c)]=d;w.save(self.f.root/'sculpt.json');w=World.load(self.f.root/'sculpt.json');self.assertEqual(w.project_characters[key(c)]['sculpt'],c.sculpt_strokes);self.assertEqual(export_archive(w,self.f.m,self.f.root/'sculpt.zip')['characters'],1)
    def test_inline_panel_and_undo(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=self.f.m;s=RecordStudio(a,autoload=False);s.index=self.f.idx;s.root=self.f.root;s.selected=self.c.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            w.open_shapes();w.geometry('1100x700');a.update();b=w.shape_window;b.toggle_sculpt();a.update();p=b.sculpt;self.assertTrue(p.enabled());self.assertGreater(w.models[1].canvas.winfo_height(),100)
            # Click a visible synthetic body triangle, then drag in the edited canvas.
            cam=w.models[1].camera;mesh=w.models[1].mesh;ref=mesh
            for face in mesh.faces:
                vs=[cam.project(*mesh.vertices[i]) for i in face];x=sum(v[0] for v in vs)/3;y=sum(v[1] for v in vs)/3
                if 0<x<cam.width and 0<y<cam.height:
                    p.start(SimpleNamespace(x=x,y=y))
                    if p.stroke:break
            self.assertIsNotNone(p.stroke);p.finish(SimpleNamespace(x=x+15,y=y));self.assertTrue(w.character.sculpt_strokes);p.undo_stroke();self.assertFalse(w.character.sculpt_strokes);p.redo_stroke();self.assertTrue(w.character.sculpt_strokes)
            p.scope.set('Face');p.change_scope();a.update();self.assertTrue(w.head_only.get());b.toggle_sculpt();self.assertFalse(p.enabled());w.destroy();s.close()
        finally:a.destroy()
