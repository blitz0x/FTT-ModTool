import unittest,math
from types import SimpleNamespace as E
from unittest.mock import patch
from ftt.construction.interior_snap import capture_distance,snap_position
from core import World
from interiors import new_cell
from meshes import Mesh
from mesh_view import axis_handles
import test_core

class InteriorSnapRegression(unittest.TestCase):
    def test_zoom_aware_capture_and_grid_fallback(self):
        self.assertEqual(capture_distance(32,.1),140)
        self.assertEqual(capture_distance(32,2),32)
        self.assertEqual(capture_distance(32,.001),256)
        self.assertEqual(capture_distance(0,.1),0)
        b=((-128,128),(-128,128),(-8,0));o=dict(base=1,x=1024,y=1024,offset=0,scale=1,angle=0,slot=0);p=dict(base=1,offset=0,scale=1,angle=0)
        # At distant zoom, a 75-unit gap can still be within a few screen pixels.
        self.assertEqual(snap_position(p,1355,1040,[o],lambda _:b,128,capture_distance(32,.1)),(1280,1024,0))
        self.assertEqual(snap_position(p,1355,1040,[o],lambda _:b,128,32),(1408,1024,None))
        # Grid rounding moves a candidate into capture range.
        self.assertEqual(snap_position(p,1315,1024,[o],lambda _:b,128,16),(1280,1024,0))
        self.assertEqual(snap_position(p,1270,1040,[o],lambda _:b,128,32,0),(1280,1040,0))

class InteriorToolbarRegression(unittest.TestCase):
    def setUp(self):
        from app import App
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=1);c=new_cell(a.world,'Room');a.world.interiors.append(c);a.sync();d=self.d=a.open_interiors();a.update()
        self.base=0x101;a.mesh_cache[self.base]=(Mesh([(-128,-128,0),(128,128,0),(128,-128,0)],[(0,1,2)]),'')
        d.asset=f.m.entries[self.base];d.tool.set('Place');d.grid_snap.set(True);d.grid_step.set('128');d.edge_snap.set(True);d.edge_step.set('32');d.draw()
    def event(self,x,y,z=0,state=0):
        a,b,_=self.d.camera.project(x,y,z);return E(x=a,y=b,state=state)
    def test_ghost_coordinates_and_placement(self):
        d=self.d;d.click(self.event(4096,4096));d.hover_snap(self.event(4390,4103));self.assertEqual(d.ghost_target,0);self.assertIn('Edge aligned',d.snap_text.get());self.assertIn('4352.0',d.snap_text.get());expected=dict(d.ghost);d.click(self.event(4390,4103));self.assertEqual({k:v for k,v in d.obj().items() if k!='slot'},expected)
        d.edge_snap.set(False);d.hover_snap(self.event(4701,4204));self.assertEqual((d.ghost['x'],d.ghost['y']),(4736,4224));self.assertIn('Grid aligned',d.snap_text.get());d.hover_snap(self.event(4701,4204,state=8));self.assertAlmostEqual(d.ghost['x'],4701);self.assertIn('temporarily disabled',d.snap_text.get());d.hover_snap(self.event(4701,4204));self.assertEqual(d.ghost['x'],4736)
    def test_toolbar_axis_rotate_scale_and_undo(self):
        d=self.d;a=self.a;d.click(self.event(4096,4096));d.edge_snap.set(False);d.tool_buttons['Move'].invoke();d.draw();self.assertTrue(d.canvas.find_withtag('interior_gizmo'));self.assertEqual(set(d.handles),set('XYZ'))
        o=d.obj();origin,end,vec,_=d.handles['Z'];e=E(x=end[0],y=end[1],state=0);d.click(e);self.assertEqual(d.drag[:2],('gizmo','Z'));d.move(E(x=e.x+vec[0]*128,y=e.y+vec[1]*128,state=0));d.release(E());self.assertEqual(d.obj()['offset'],128);self.assertEqual(d.obj()['x'],4096);d.history(False);self.assertEqual(d.obj()['offset'],0)
        d.tool_buttons['Rotate'].invoke();d.rotate_axis.set('X');d.draw();p=d.camera.project(4096,4096,0);e=E(x=p[0]+30,y=p[1],state=0);d.click(e);self.assertEqual(d.drag[:2],('gizmo','Rotate'));d.move(E(x=e.x+130,y=e.y,state=0));d.release(E());self.assertEqual(d.obj()['angle_x'],90);d.history(False);self.assertEqual(d.obj().get('angle_x',0),0)
        d.tool_buttons['Scale'].invoke();d.draw();d.click(e);d.move(E(x=e.x+math.log(2)*100,y=e.y,state=0));d.release(E());self.assertAlmostEqual(d.obj()['scale'],2);d.history(False);self.assertEqual(d.obj()['scale'],1)
