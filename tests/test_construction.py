import math, struct, unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from core import World, export, walk
from ftt.construction.construction import copies, snapped, rotate_vertex
from app import App
import test_core

class ConstructionTests(unittest.TestCase):
    def test_rotations(self):
        for v,angles,expected in [((0,1,0),(90,0,0),(0,0,-1)),((0,0,1),(0,90,0),(-1,0,0)),((1,0,0),(0,0,90),(0,-1,0)),((0,1,0),(90,90,0),(1,0,0))]:
            for a,b in zip(rotate_vertex(v,*angles),expected):self.assertAlmostEqual(a,b)
        self.assertEqual(snapped(-7.5,5),-10);self.assertEqual(snapped(7.5,5),10);self.assertEqual(snapped(12,0),12)
    def test_array_atomicity_and_elevation(self):
        w=World(size=1,relief=1000);o=dict(slot=2,base=0x101,x=512,y=512,offset=42,angle=12,angle_x=9,scale=2);w.objects=[o,dict(o,slot=0)]
        batch=copies(w,o,3,128,64,8,15,False)
        self.assertEqual([i['slot'] for i in batch],[1,3,4]);self.assertEqual([i['angle'] for i in batch],[27,42,57]);self.assertEqual(batch[-1]['angle_x'],9)
        self.assertAlmostEqual(w.height(batch[-1]['x'],batch[-1]['y'])+batch[-1]['offset'],w.height(512,512)+42+24)
        self.assertEqual(copies(w,o,3,128,64,8)[-1]['offset'],66)
        for args in [(3,1500,0,0),(1,float('nan'),0,0),(4095,1,0,0)]:
            with self.assertRaises(ValueError):copies(w,o,*args)
            self.assertEqual(len(w.objects),2)
    def test_export_legacy_and_xyz(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=1,relief=0);w.objects=[dict(slot=0,base=0x101,x=512,y=512,offset=0,angle=30,scale=1)]
        p=f.root/'a.esm';export(w,f.m,p);original=p.read_bytes();w.objects[0].update(angle_x=0,angle_y=0);export(w,f.m,p);self.assertEqual(original,p.read_bytes())
        w.objects[0].update(angle_x=25,angle_y=45);export(w,f.m,p);r=next(r for r in walk(p.read_bytes()) if r.id==0x01003000)
        for a,b in zip(struct.unpack('<6f',r.fields()['DATA'])[3:],map(math.radians,(25,45,30))):self.assertAlmostEqual(a,b)
    def test_gui_snap_rotate_and_array(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'settings.json';a=App(p)
            try:
                a.world=World(size=1,relief=0);a.world.objects=[dict(slot=0,base=0x101,x=2048,y=2048,offset=0,angle=0,scale=1)];a.selected=0;a.sync();a.update();a.focus_arrival()
                a.grid_snap.set(True);a.grid_step.set('128');a.move_selected((2100,2170));self.assertEqual((a.world.objects[0]['x'],a.world.objects[0]['y']),(2048,2176))
                a.angle_snap.set(True);a.angle_step.set('15');a.rotate_axis.set('X');a.tool.set('Rotate');o=a.world.objects[0];x,y,_=a.view.camera.project(o['x'],o['y'],512)
                a.click(SimpleNamespace(x=x+30,y=y));a.drag(SimpleNamespace(x=x+65,y=y));a.end_stroke();self.assertEqual(o['angle_x'],30);self.assertEqual(o['angle'],0)
                a.duplicate_object();self.assertEqual(len(a.world.objects),2);a.add_copies(3,0,128,0);self.assertEqual(len(a.world.objects),5);a.undo_action();self.assertEqual(len(a.world.objects),2)
                a.save_construction_prefs();a.autosave()
            finally:a.destroy()
            b=App(p)
            try:self.assertTrue(b.grid_snap.get());self.assertTrue(b.angle_snap.get());self.assertEqual(b.world.objects[0]['angle_x'],30)
            finally:b.destroy()
