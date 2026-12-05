import math,unittest
from types import SimpleNamespace as E
from unittest.mock import patch
from core import World,export,walk,U
from interiors import new_cell
from ftt.travel.door_network import connect,endpoint_landing,ref_id
from preview_travel import portals,nearby
from game_preview import GameCamera,EYE_HEIGHT
from test_door_network import door
import test_game_preview
import test_core

class TraversalTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown);self.w=World(size=1,relief=0,objects=[door(0)])
        for label in ('House','Basement'):
            c=new_cell(self.w,label);c['objects']=[door(0,4000,4000),door(1,4500,4000)];self.w.interiors.append(c)
    def test_manual_pose_and_export(self):
        w=self.w;m=self.f.m;point=dict(x=3900,y=3900,z=144,angle=43);connect(w,m,(-1,0),(0,0),landing_b=point);connect(w,m,(0,1),(1,0))
        arr=endpoint_landing(w,(0,0));self.assertEqual(arr[:3],(3900,3900,144));self.assertAlmostEqual(arr[5],math.radians(43))
        w.interiors[0]['objects'][0]['x']+=300;self.assertEqual(endpoint_landing(w,(0,0)),arr)
        p=self.f.root/'test.esm';export(w,m,p);r={r.id:r for r in walk(p.read_bytes())};a=U('<6f',r[ref_id((-1,0))].fields()['XTEL'],4);self.assertEqual(a[:3],arr[:3]);self.assertAlmostEqual(a[5],arr[5])
        q=self.f.root/'test.json';w.save(q);self.assertEqual(World.load(q).door_links,w.door_links)
        with self.assertRaises(ValueError):connect(w,m,(-1,0),(0,0),replace=True,landing_b=dict(point,x=-1))
        self.assertEqual(endpoint_landing(w,(0,0)),arr)
    def test_generated_and_facing(self):
        from ftt.travel.travel import set_link
        w=self.w;set_link(w,self.f.m,0,0,dict(x=2200,y=2400,offset=0,angle=0,distance=160));p=list(portals(w,-1))[0];self.assertTrue(p.generated);self.assertEqual(p.destination,0)
        cam=GameCamera(x=2200,y=2200,z=w.height(2200,2400)+EYE_HEIGHT,yaw=0,pitch=0);self.assertEqual(nearby(w,-1,cam,EYE_HEIGHT),p);cam.yaw=180;self.assertIsNone(nearby(w,-1,cam,EYE_HEIGHT));cam.yaw=0;cam.z+=300;self.assertIsNone(nearby(w,-1,cam,EYE_HEIGHT))
        back=list(portals(w,0))[0];self.assertEqual(back.destination,-1);self.assertEqual(back.pose[:2],(2200,2240))
    def test_manual_ui(self):
        from app import App
        from ftt.projects.project_landing_ui import ProjectLandingEditor
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();connect(a.world,a.game_master,(-1,0),(0,0));n=a.open_door_network((-1,0));a.update();d=n.edit_landing(1);a.update();d.transform_vars['x'].set('3850');d.transform_vars['y'].set('3900');d.transform_vars['offset'].set('55');d.transform_vars['angle'].set('90');d.apply();self.assertTrue(n.pair_dirty());n.save_pair();self.assertEqual(endpoint_landing(a.world,(0,0))[:3],(3850,3900,55));n.close();n=a.open_door_network((0,0));a.update();self.assertEqual(n.manual[0]['x'],3850);self.assertIsNone(n.manual[1]);n.close()

class TraversalGUI(unittest.TestCase):
    setUp=test_game_preview.PreviewGUI.setUp
    def test_traverse_chain_and_back(self):
        a=self.a;w=a.world;w.objects=[door(0,2048,2248)];w.objects[0]['angle']=0
        for label in ('House','Basement'):
            c=new_cell(w,label);c['objects']=[door(0,4000,4000),door(1,4400,4000)];w.interiors.append(c)
        connect(w,a.game_master,(-1,0),(0,0),landing_b=dict(x=4000,y=3850,z=40,angle=0));connect(w,a.game_master,(0,1),(1,0));p=a.open_game_preview();a.update();p.draw();self.assertTrue(p.use_door());self.assertEqual(p.location(),0);self.assertEqual((p.camera.x,p.camera.y,p.camera.z,p.camera.yaw),(4000,3850,40+EYE_HEIGHT,0));p.draw();self.assertIsNone(p.ground);self.assertTrue(p.use_door());self.assertEqual(p.location(),-1);p.draw();self.assertIsNotNone(p.ground)
        p.camera.x=2048;p.camera.y=2050;p.camera.z=w.height(2048,2248)+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());p.camera.x=4400;p.camera.y=3800;p.camera.z=32+EYE_HEIGHT;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertEqual(p.location(),1);p.close();self.assertFalse(self.errors)

    def test_original_room_roundtrip(self):
        from ftt.travel.door_network import VANILLA
        from world_gates import put
        a=self.a;w=a.world;w.route=dict(cell=0x103,door=0x102,x=-100,y=200,z=10,angle=0,landing=dict(x=-100,y=40,z=18,angle=0));w.arrival=dict(x=2048,y=2248,angle=0)
        put(w,1,dict(w.route,x=-100,y=600,landing=dict(x=-100,y=440,z=18,angle=0)),dict(x=3000,y=3000,angle=0))
        p=a.open_game_preview();a.update();p.camera.x=2048;p.camera.y=2088;p.camera.z=w.height(2048,2248)+EYE_HEIGHT;p.camera.yaw=0
        self.assertTrue(p.use_door());self.assertEqual(p.location(),VANILLA);self.assertEqual((p.camera.x,p.camera.y,p.camera.z),(-100,40,18+EYE_HEIGHT));p.draw();self.assertIn('Read-only',p.status.get());self.assertEqual(len(list(portals(w,VANILLA,a.game_master))),2);p.show_tools.set(True);p.toggle_tools();self.assertFalse(p.floating.winfo_manager());self.assertIsNone(p.obj());p.camera.y=440;p.camera.yaw=0;self.assertTrue(p.use_door());self.assertEqual(p.location(),-1);self.assertEqual((p.camera.x,p.camera.y),(3000,2840));p.close();self.assertFalse(self.errors)

    def test_original_mojave_roundtrip(self):
        from test_world_gates import GateTests
        from ftt.travel.door_network import VANILLA
        a=self.a;w=a.world;fixture=GateTests();fixture.f=self.f;fixture.add_mojave();a.game_master=fixture.f.m
        w.route=dict(kind='mojave',cell=0x109,door=0x102,x=-1000,y=500,z=640,angle=0,landing=dict(x=-1000,y=340,z=648,angle=0));w.arrival=dict(x=2048,y=2248,angle=0)
        p=a.open_game_preview();a.update();p.camera.x=2048;p.camera.y=2088;p.camera.z=w.height(2048,2248)+EYE_HEIGHT;p.camera.yaw=0
        self.assertTrue(p.use_door());self.assertEqual(p.location(),VANILLA);self.assertEqual(p.camera.x,-1000);self.assertIsNotNone(p.original_terrain);p.draw();self.assertIn('Read-only',p.status.get());self.assertTrue(p.use_door());self.assertEqual(p.location(),-1);self.assertIsNone(p.original_terrain);p.close();self.assertFalse(self.errors)
