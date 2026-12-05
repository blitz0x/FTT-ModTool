import math, unittest
from types import SimpleNamespace as E
from viewport import Camera
from mesh_view import selection_bounds_points, axis_handles, MOVE_HANDLE_LENGTH
from core import World, Entry
from meshes import Mesh
import test_geck_controls
import test_original_workspace

class CameraAndBounds(unittest.TestCase):
    def test_camera_unlock_relock_and_top(self):
        c=Camera(width=800,height=600,extent=4096,x=2048,y=2048,z=512)
        c.orbit(0,-300);self.assertEqual(c.pitch,15)
        c.set_free_pitch(True);c.orbit(0,-100);self.assertEqual(c.pitch,-20)
        self.assertAlmostEqual(c.pick(World(size=1,relief=0),400,300,(512,512))[0],2048,places=3)
        c.toggle_top();self.assertEqual(c.pitch,90);c.toggle_top();self.assertEqual(c.pitch,-20)
        c.set_free_pitch(False);self.assertEqual(c.pitch,15)
        c.set_free_pitch(True);c.pitch=35;c.orbit(0,-100);self.assertNotEqual(c.ray(400,300)[1][2],0)
    def test_oriented_bounds_and_handle_length(self):
        o=dict(x=10,y=20,scale=2,angle=90,angle_x=0,angle_y=0)
        pts=selection_bounds_points(((0,2),(0,1),(0,3)),o,30)
        self.assertEqual(len(pts),8);self.assertAlmostEqual(max(p[0] for p in pts),12);self.assertAlmostEqual(min(p[0] for p in pts),10);self.assertEqual(max(p[2] for p in pts),36)
        c=Camera(width=800,height=600,extent=4096)
        for a,b,*_ in axis_handles(c,o,30).values():self.assertAlmostEqual(math.dist(a,b),MOVE_HANDLE_LENGTH)

class ExteriorControls(unittest.TestCase):
    setUp=test_geck_controls.GeckTest.setUp
    def key(self,w,seq):
        w.focus_force();self.a.update();w.event_generate(seq);self.a.update()
    def test_real_move_undo_redo_from_canvas_and_list(self):
        a=self.a;a.geck_enabled.set(False);a.tool.set('Move');a.redraw();c=a.view.camera
        a.mesh_cache[1]=(Mesh([(-30,-20,0),(30,20,120),(30,-20,0)],[(0,1,2)]),'');a.redraw()
        self.assertTrue(a.canvas.find_withtag('selection_bounds'))
        old=a.world.objects[0]['offset'];p,q,v,_=a.view.handles['Z'];e=E(x=q[0],y=q[1],state=0)
        a.click(e);a.drag(E(x=e.x+v[0]*80,y=e.y+v[1]*80,state=0));a.end_stroke();new=a.world.objects[0]['offset'];self.assertNotEqual(old,new)
        self.key(a.canvas,'<Control-z>');self.assertEqual(a.world.objects[0]['offset'],old)
        a.right_tabs.select(a.placed_panel);a.update();self.assertTrue(a.objects.winfo_ismapped())
        self.key(a.objects,'<Control-y>');self.assertEqual(a.world.objects[0]['offset'],new)
        self.key(a.objects,'<Control-z>');self.assertEqual(a.world.objects[0]['offset'],old)
        self.key(a.canvas,'<Control-Shift-Z>');self.assertEqual(a.world.objects[0]['offset'],new)
    def test_placement_and_terrain_shortcuts(self):
        a=self.a;a.geck_enabled.set(False);a.pending=Entry(1,'STAT','test','');a.tool.set('Place');a.redraw();px,py,_=a.view.camera.project(2200,2200,a.world.height(2200,2200));a.click(E(x=px,y=py,state=0));a.end_stroke();self.assertEqual(len(a.world.objects),2)
        self.key(a.canvas,'<Control-z>');self.assertEqual(len(a.world.objects),1)
        self.key(a.canvas,'<Control-y>');self.assertEqual(len(a.world.objects),2)
        old=a.world.heights[8][8];a.snapshot_terrain_stroke('Raise terrain','heights');a.tool.set('Raise');a.stroke=True;a.sculpt((1024,1024));a.end_stroke();self.assertNotEqual(a.world.heights[8][8],old)
        self.key(a.canvas,'<Control-z>');self.assertEqual(a.world.heights[8][8],old)
    def test_toggle_and_look_up_redraw(self):
        a=self.a;cam=a.view.camera;self.assertFalse(a.free_orbit.get());from test_world_toolbar import descendants
        from tkinter import ttk
        button=next(w for w in descendants(a) if isinstance(w,ttk.Checkbutton) and w.cget('text')=='Free orbit');button.invoke();self.assertTrue(a.free_orbit.get());cam.orbit(0,-220);a.redraw();self.assertLess(cam.pitch,0);self.assertIn('software',a.view.active_backend.lower());a.free_orbit.set(False);a.redraw();self.assertGreaterEqual(cam.pitch,15)

class OriginalControls(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp;app=test_original_workspace.Integration.app
    def test_original_shortcuts(self):
        a=self.app();a.set_original_area_included(0x106,True);a.locations.open((-1,0x106));a.update();s=a.locations.original_editor.scene
        s.category.set('Search all');s.query.set('TestRock');a.update();self.assertTrue(s.select_by_id(0x101));key=s.add_at(100,200,12);a.update();s.update_target({'angle':75.});a.update()
        s.canvas.focus_force();a.update();s.canvas.event_generate('<Control-z>');a.update();self.assertEqual(s.target()['angle'],0.)
        s.right_tabs.select(1);a.update();self.assertTrue(s.objects.winfo_ismapped());s.objects.focus_force();a.update();s.objects.event_generate('<Control-y>');a.update();self.assertEqual(s.target()['angle'],75.);self.assertFalse(self.errors)

class InteriorControls(unittest.TestCase):
    from test_interior_tools import InteriorToolbarRegression as _fixture
    setUp=_fixture.setUp
    event=_fixture.event
    del _fixture
    def test_interior_keyboard_and_shared_toggle(self):
        d=self.d;a=self.a;d.click(self.event(4096,4096));a.ensure_mesh_library();a.mesh_cache[self.base]=(Mesh([(-128,-128,0),(128,128,0),(128,-128,0)],[(0,1,2)]),'');d.draw();self.assertTrue(d.canvas.find_withtag('selection_bounds'))
        d.canvas.focus_force();a.update();d.canvas.event_generate('<Control-z>');a.update();self.assertFalse(d.cell()['objects'])
        d.canvas.focus_force();a.update();d.canvas.event_generate('<Control-y>');a.update();self.assertEqual(len(d.cell()['objects']),1)
        a.free_orbit.set(True);d.camera.orbit(0,-250);d.draw();self.assertLess(d.camera.pitch,0);self.assertTrue(a.view.camera.free_pitch)
        a.free_orbit.set(False);d.draw();self.assertGreaterEqual(d.camera.pitch,15)
