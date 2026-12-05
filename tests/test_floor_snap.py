import unittest
from types import SimpleNamespace as E
from unittest.mock import patch
from ftt.construction.interior_floor import floor_alignment
from viewport import Camera
from meshes import Mesh
from core import World,Entry
from interiors import new_cell
import test_core


def obj(slot,base=1,x=100,y=100,z=0,scale=1,angle=0,**kw):
    return dict(slot=slot,base=base,x=x,y=y,offset=z,scale=scale,angle=angle,**kw)


def slab(r=50,lo=-8,hi=8):
    v=[(-r,-r,lo),(r,-r,lo),(r,r,lo),(-r,r,lo),(-r,-r,hi),(r,-r,hi),(r,r,hi),(-r,r,hi)]
    return Mesh(v,[(0,1,2),(0,2,3),(4,5,6),(4,6,7)])


class FloorMath(unittest.TestCase):
    def test_floating_and_buried_with_model_origin(self):
        floor=obj(1,z=16);f=slab();m=slab(10,-5,20)
        for z in (5,60):
            self.assertEqual(floor_alignment(obj(0,z=z,scale=2),m,[(floor,f,True)]),(34,1,[]))
    def test_floor_height_and_overlaps(self):
        o=obj(0,z=100);m=slab(10,-5,20);f=slab(80,-8,8)
        neighbors=[(obj(1,z=80),f,True),(obj(2,z=200),f,True),(obj(3,z=97),m,False),(obj(4,x=120,z=97),m,False)]
        self.assertEqual(floor_alignment(o,m,neighbors),(93,1,[3]))
    def test_reject_gap_in_floor_mesh(self):
        o=obj(0,z=100);m=slab(5);mesh=Mesh([(-50,-50,0),(-25,-50,0),(-25,50,0),(25,-50,0),(50,-50,0),(25,50,0)],[(0,1,2),(3,4,5)])
        self.assertIsNone(floor_alignment(o,m,[(obj(1),mesh,True)]))
    def test_rotation_and_scaled_floor(self):
        m=slab(10,-10,10);f=slab(50,-4,4)
        self.assertAlmostEqual(floor_alignment(obj(0,z=40,angle_x=90,scale=2),m,[(obj(1,z=10,scale=3,angle=90),f,True)])[0],42)
    def test_camera_toggle_preserves_pan_zoom_and_manual_orbit(self):
        c=Camera(yaw=31,pitch=43,zoom=2,x=20,y=40);self.assertTrue(c.toggle_top());self.assertEqual((c.yaw,c.pitch),(0,90));c.pan(1,1);c.zoom=3;p=(c.x,c.y,c.zoom);self.assertFalse(c.toggle_top());self.assertEqual((c.yaw,c.pitch),(31,43));self.assertEqual((c.x,c.y,c.zoom),p);c.toggle_top();c.orbit(15,0);a=c.yaw,c.pitch;self.assertTrue(c.toggle_top());c.toggle_top();self.assertEqual((c.yaw,c.pitch),a)


class FloorUI(unittest.TestCase):
    def setUp(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=1);c=new_cell(a.world,'Room');a.world.interiors.append(c);a.sync();self.d=a.open_interiors();a.update()
        # Use a real Entry with a floor Editor ID for categorization.
        f.m.entries[0x102]=Entry(0x102,'STAT','TestFloor','','floor.nif')
        a.ensure_mesh_library();a.mesh_cache[0x101]=(slab(10,-5,20),'');a.mesh_cache[0x102]=(slab(50,-8,8),'')
        c['objects']=[obj(0,0x101,x=4096,y=4096,z=60),obj(1,0x102,x=4096,y=4096,z=16)]
        self.d.obj_slot=0;self.d.refresh();self.d.draw()
    def test_floor_button_undo_and_noop(self):
        d=self.d;a=self.a;d.floor_button.invoke();self.assertAlmostEqual(d.obj()['offset'],29);self.assertIn('Floor aligned',d.info.get());n=len(a.undo);d.floor_button.invoke();self.assertEqual(len(a.undo),n);d.history(False);self.assertEqual(d.obj()['offset'],60);d.history(True);self.assertEqual(d.obj()['offset'],29)
    def test_t_both_schemes_and_exterior(self):
        d=self.d;a=self.a;e=E(keysym='t',state=0)
        for flag in (False,True):
            a.geck_enabled.set(flag);before=(d.camera.yaw,d.camera.pitch);d.key_down(e);self.assertEqual(d.camera.pitch,90);d.key_down(e);self.assertEqual(d.camera.pitch,90);d.key_up(e);d.key_down(e);d.key_up(e);self.assertEqual((d.camera.yaw,d.camera.pitch),before)
            before=(a.view.camera.yaw,a.view.camera.pitch);a.geck_press(e);self.assertEqual(a.view.camera.pitch,90);a.geck_release(e);a.geck_press(e);a.geck_release(e);self.assertEqual((a.view.camera.yaw,a.view.camera.pitch),before)
