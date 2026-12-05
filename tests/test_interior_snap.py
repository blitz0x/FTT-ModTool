import unittest
from types import SimpleNamespace as Event
from unittest.mock import patch
from ftt.construction.interior_snap import snap_position,local_box
from meshes import Mesh
from preferences import read_settings
from interiors import new_cell
from core import World,Entry
import test_core

class SnapMath(unittest.TestCase):
    def setUp(self):
        self.bounds={1:((-128,128),(-128,128),(-16,0)),2:((0,128),(0,256),(-16,0))}
        self.o=dict(slot=0,base=1,x=1024,y=1024,offset=0,angle=0,scale=1)
        self.p=dict(base=1,offset=0,angle=0,scale=1)
    def snap(self,x,y,**kw):return snap_position(self.p,x,y,[self.o],self.bounds.get,**kw)
    def test_grid_and_off(self):
        self.assertEqual(self.snap(1274,1032),(1274,1032,None))
        self.assertEqual(self.snap(1274,1032,grid=64),(1280,1024,None))
    def test_four_edges(self):
        for x,y,ex,ey in [(1270,1010,1280,1024),(778,1038,768,1024),(1034,1271,1024,1280),(1014,778,1024,768)]:
            self.assertEqual(self.snap(x,y,tolerance=32),(ex,ey,0))
    def test_offset_model_rotated_scaled(self):
        self.p.update(base=2,scale=2,angle=90)
        self.assertEqual(local_box(self.bounds[2],self.p),((0,512),(-256,0),(-32,0)))
        self.assertEqual(self.snap(1159,1150,tolerance=32),(1152,1152,0))
    def test_out_of_range_self_and_other_level(self):
        self.assertEqual(self.snap(1400,1024,tolerance=32),(1400,1024,None))
        self.p.update(slot=0);self.assertEqual(self.snap(1270,1024,tolerance=32),(1270,1024,None))
        self.p.pop('slot');self.p.update(offset=256);self.assertEqual(self.snap(1270,1024,tolerance=32),(1270,1024,None))
    def test_grid_priority_missing_and_diagonal(self):
        self.o['x']=1011
        self.assertEqual(self.snap(1260,1022,grid=64,tolerance=32),(1267,1024,0))
        self.p['base']=99;self.assertEqual(self.snap(1260,1022,grid=64,tolerance=32),(1280,1024,None))
        self.p.update(base=1,angle=45);self.assertEqual(self.snap(1260,1022,grid=64,tolerance=32),(1280,1024,None))

class SnapUI(unittest.TestCase):
    def test_placement_drag_undo_preferences(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=1);c=new_cell(a.world,'Room');a.world.interiors.append(c);a.sync();d=a.open_interiors();a.update()
        base=0x101;mesh=Mesh([(-128,-128,0),(128,128,0),(128,-128,0)],[(0,1,2)])
        a.mesh_cache[base]=(mesh,'');d.asset=f.m.entries[base];d.tool.set('Place');d.grid_snap.set(False);d.edge_snap.set(True);d.edge_step.set('32')
        d.draw()
        def event(x,y):return Event(x=d.camera.project(x,y,0)[0],y=d.camera.project(x,y,0)[1])
        d.click(event(4096,4096));d.hover_snap(event(4350,4100));self.assertEqual(d.snap_hint[1],0);self.assertTrue(d.canvas.find_withtag('snap_hint'))
        d.click(event(4350,4100));self.assertAlmostEqual(d.obj()['x'],4352);self.assertAlmostEqual(d.obj()['y'],4096)
        d.tool.set('Move');d.drag=('object',0,0,dict(d.obj()));a.snapshot('Move interior object');d.move(event(3845,4102));d.release(Event());self.assertAlmostEqual(d.obj()['x'],3840);d.history(False);self.assertAlmostEqual(d.obj()['x'],4352)
        d.duplicate();self.assertAlmostEqual(d.obj()['x'],4608);d.history(False);self.assertEqual(len(d.cell()['objects']),2);self.assertTrue(read_settings(a.preferences_path)['interior_edge_snap']);self.assertFalse(a.grid_snap.get());d.close();d=a.open_interiors();self.assertTrue(d.edge_snap.get());self.assertEqual(d.edge_step.get(),'32')
