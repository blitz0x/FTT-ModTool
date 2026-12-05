import math, unittest
from types import SimpleNamespace
from unittest.mock import patch
from core import World, export, walk, U
from ftt.travel.arrival import vanilla_landing,validate
from camera_movement import translate
from viewport import Camera
import test_vanilla_interior

class ManualLandingTests(unittest.TestCase):
    def test_legacy_and_manual(self):
        q=dict(x=20,y=50,z=-40,angle=0,cell=0x103,door=0x102)
        self.assertEqual(vanilla_landing(q)[:3],(20,-110,-32))
        q['landing']=dict(x=-100,y=75,z=-12,angle=37)
        self.assertEqual(vanilla_landing(q)[:3],(-100,75,-12))
        self.assertAlmostEqual(vanilla_landing(q)[5],math.radians(37))
        q['x']=80;self.assertEqual(vanilla_landing(q)[:3],(-100,75,-12))
        validate(World(size=1,route=q))
        q['landing']['z']=float('nan')
        with self.assertRaises(ValueError):validate(World(size=1,route=q))
    def test_unbounded_camera(self):
        c=Camera(x=20000,y=-9000,extent=1800,width=800,height=600);c.unbounded=True
        self.assertTrue(translate(c,{'w'},.1));self.assertGreater(c.x,10000);self.assertLess(c.y,-8000)
    def test_gui_edit_and_export(self):
        from app import App
        f=test_vanilla_interior.VanillaInteriorTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.master;a.world=World(size=1);a.sync();manager=a.open_arrival();a.update();v=manager.vanilla
        for k in ('cell','door'):v.labels[k].set(next(label for label,i in v.ids[k].items() if i=={'cell':0x103,'door':0x102}[k]))
        w=v.open_interior();a.update();w.mode.set('Plane');w.plane.set('-48');w.camera.pitch=90;w.camera.yaw=0;w.draw();x,y=w.camera.project(-300,150,-48)[:2];w.click(SimpleNamespace(x=x,y=y));w.draw();self.assertEqual(w.tool.get(),'Move');self.assertEqual(set(w.tool_buttons),{'Select','Move','Rotate','Place','Arrival'})
        w.tool_buttons['Arrival'].invoke();x,y=w.camera.project(-100,90,-48)[:2];w.click(SimpleNamespace(x=x,y=y));self.assertEqual(w.selected,'landing');self.assertAlmostEqual(w.manual_landing['x'],-100);self.assertAlmostEqual(w.manual_landing['y'],90);self.assertEqual(w.manual_landing['z'],-40)
        w.draw();p0,p1,vec,col=w.handles['X'];w.click(SimpleNamespace(x=p1[0],y=p1[1]));w.drag_object(SimpleNamespace(x=p1[0]+vec[0]*40,y=p1[1]+vec[1]*40));w.object_drag=None;self.assertAlmostEqual(w.manual_landing['x'],-60)
        w.transform_vars['angle'].set('37');w.commit_fields();self.assertEqual(w.manual_landing['angle'],37);w.tool_buttons['Rotate'].invoke();w.draw();self.assertTrue(w.canvas.find_withtag('rotate-handle'));w.select_door();w.update_target({'x':-500,'angle':90});self.assertAlmostEqual(w.manual_landing['x'],-60);w.apply()
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.save()
        q=a.world.route;self.assertAlmostEqual(q['landing']['x'],-60);self.assertEqual(q['landing']['angle'],37)
        out=f.f.root/'custom.esp';export(a.world,f.master,out);refs={r.id:r for r in walk(out.read_bytes()) if r.typ=='REFR'};pose=U('<6f',refs[0x01000803].fields()['XTEL'],4)
        for actual,expected in zip(pose,vanilla_landing(q)):self.assertAlmostEqual(actual,expected,places=4)
        p=f.f.root/'world.json';a.world.save(p);self.assertEqual(World.load(p).route,q)
        w=v.open_interior();a.update();self.assertEqual(w.manual_landing,q['landing']);w.reset_landing();w.close();self.assertEqual(v.manual_landing,q['landing']);manager.close()
