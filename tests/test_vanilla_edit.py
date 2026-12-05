"""Original room editing and geometry cutaway regressions."""
import math,unittest
from types import SimpleNamespace
from unittest.mock import patch
from core import World,export,walk,U
from vanilla_interior import clip_triangles,surface_position,load_scene,moved_records
from viewport import Camera
from meshes import Mesh
import test_vanilla_interior

class Cutaway(unittest.TestCase):
    def test_room_mesh_cut_and_surface_pick(self):
        vertices=[(-100,-100,0),(100,-100,0),(0,100,0),(-100,-100,240),(100,-100,240),(0,100,240)]
        mesh=Mesh(vertices,[(0,1,2),(3,4,5),(0,1,3),(1,3,4)])
        cam=Camera(width=500,height=500,extent=400,exaggeration=1,pitch=90,yaw=0)
        x,y=cam.project(0,0,0)[:2]
        self.assertEqual(surface_position(cam,x,y,[(mesh,vertices)])[2],240)
        self.assertEqual(surface_position(cam,x,y,[(mesh,vertices)],180)[2],0)
        triangles=clip_triangles(vertices,mesh.faces,180)
        self.assertTrue(all(v[2]<=180 for t in triangles for v in t));self.assertTrue(any(v[2]==180 for t in triangles for v in t));self.assertTrue(any(all(v[2]==0 for v in t) for t in triangles))
    def test_gl_clip_and_reset(self):
        from native_gl import Renderer
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        cam=Camera(width=160,height=120,extent=250,exaggeration=1,pitch=90,yaw=0)
        m=Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)])
        r.begin(cam,pick=True);r.clip_ceiling(180);r.draw(m,(0,0,240,0,1),pick=3);r.draw(m,(0,0,0,0,1),pick=2);self.assertEqual(r.pixel(80,60,120),2)
        r.begin(cam,pick=True);r.draw(m,(0,0,240,0,1),pick=3);r.draw(m,(0,0,0,0,1),pick=2);self.assertEqual(r.pixel(80,60,120),3)

class MoveRoom(unittest.TestCase):
    def setUp(self):
        f=test_vanilla_interior.VanillaInteriorTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.m=f.master
    def route(self):return dict(cell=0x103,door=0x102,x=10,y=20,z=-48,angle=0,moves={'1280':dict(x=-150,y=90,offset=-40,angle=180)})
    def test_export_transform_only_and_save_reload(self):
        q=self.route();w=World(size=1,route=q);p=self.f.f.root/'move.esp';original=self.m.path.read_bytes();export(w,self.m,p)
        refs={r.id:r for r in walk(p.read_bytes()) if r.typ=='REFR'};old=next(r for r in walk(original) if r.id==0x500);new=refs[0x500]
        self.assertEqual(old.path,new.path);self.assertEqual(U('<6f',new.fields()['DATA'])[:3],(-150,90,-40));self.assertAlmostEqual(U('<6f',new.fields()['DATA'])[5],math.pi,places=6);self.assertEqual(U('<6f',new.fields()['DATA'])[3:5],U('<6f',old.fields()['DATA'])[3:5]);self.assertEqual({k:v for k,v in old.fields().items() if k!='DATA'},{k:v for k,v in new.fields().items() if k!='DATA'});self.assertNotIn(0x501,refs);self.assertEqual(original,self.m.path.read_bytes());j=p.with_suffix('.json');w.save(j);self.assertEqual(World.load(j).route,q)
    def test_invalid_target_rejected(self):
        q=self.route();q['moves']['1281']=q['moves'].pop('1280')
        with self.assertRaisesRegex(ValueError,'cannot be moved'):export(World(size=1,route=q),self.m,self.f.f.root/'bad.esp')
    def test_drag_reset_cancel_apply(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.world=World(size=1);a.sync();manager=a.open_arrival();a.update();v=manager.vanilla
        for k in ('cell','door'):v.labels[k].set(next(label for label,i in v.ids[k].items() if i=={'cell':0x103,'door':0x102}[k]))
        w=v.open_interior();a.update();w.vars['x'].set('10');w.vars['y'].set('20');w.vars['z'].set('-48');w.camera.pitch=90;w.camera.yaw=0;w.tool.set('Move object');o=w.refs[0];w.select_object(o);w.draw();self.assertIn('X',w.handles);self.assertTrue(w.canvas.find_withtag('move-handle'))
        start=o['x'];p0,p1,vec,col=w.handles['X'];w.click(SimpleNamespace(x=p1[0],y=p1[1]));w.drag_object(SimpleNamespace(x=p1[0]+vec[0]*40,y=p1[1]+vec[1]*40));self.assertAlmostEqual(o['x'],start+40);self.assertIn('1280',w.moves);w.reset_selected();self.assertEqual(w.moves,{})
        w.update_target({'x':start+80});w.close();self.assertEqual(v.moves,{})
        w=v.open_interior();a.update();w.vars['x'].set('10');w.vars['y'].set('20');w.vars['z'].set('-48');w.select_object(w.refs[0]);w.update_target({'x':start+80});w.apply();self.assertEqual(v.moves['1280']['x'],start+80);self.assertIsNone(a.world.route)
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.save()
        self.assertEqual(a.world.route['moves'],v.moves);w=v.open_interior();a.update();self.assertEqual(w.refs[0]['x'],start+80);w.close();manager.history(False);self.assertIsNone(a.world.route);manager.history(True);self.assertEqual(a.world.route['moves']['1280']['x'],start+80);manager.close()
