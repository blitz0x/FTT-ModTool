"""Exercise integration on any GL-capable display; actual Win32/WGL is conditional."""
import os,sys,unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from app import App
from core import World
from meshes import Mesh

class Surface:
    def __init__(self,canvas,fail=False):self.canvas=canvas;self.frames=0;self.closed=False;self.visible=False;self.fail=fail
    def present(self,w,h):
        self.frames+=1;self.visible=True
        if self.fail:raise RuntimeError('simulated native failure')
        assert any(self.canvas.type(i)=='text' for i in self.canvas.find_all())
    def close(self):self.closed=True;self.visible=False
    def hide(self):self.visible=False

class DirectIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'0'}):self.app=App(Path(self.tmp.name)/'settings.json')
        self.addCleanup(self.app.destroy);self.app.select_workflow('World Builder',remember=False);self.app.update()
        if not self.app.renderer:self.skipTest(self.app.renderer_error)
        if self.app.view.direct:self.app.view.direct.close();self.app.view.direct=None
        self.app.world=World(size=1,relief=0);self.app.sync();self.app.focus_arrival()
    def test_native_no_frame_readback_and_map_toggle(self):
        a=self.app;r=a.renderer;v=a.view;surface=Surface(a.canvas);v.direct=surface
        with patch.object(r,'image',side_effect=AssertionError('full frame readback')):
            a.redraw();self.assertEqual(surface.frames,1);self.assertFalse(a.canvas.find_withtag('gpu_scene'));self.assertTrue(v.active_backend.endswith('/ native'));self.assertEqual(v.gpu_stats[2:4],(0,0));self.assertTrue(surface.visible)
            a.mode.set('Map');self.assertFalse(surface.visible);a.mode.set('3D terrain');self.assertTrue(surface.visible)
    def test_native_failure_keeps_opengl_readback(self):
        a=self.app;v=a.view;surface=Surface(a.canvas,fail=True);v.direct=surface
        a.redraw();self.assertTrue(surface.closed);self.assertIsNone(v.direct);self.assertIn('simulated native failure',v.direct_error);self.assertTrue(v.active_backend.endswith('/ readback'));self.assertTrue(a.canvas.find_withtag('gpu_scene'))
    def test_native_picking_and_handles(self):
        a=self.app;v=a.view;surface=Surface(a.canvas);v.direct=surface
        m=Mesh([(-250,-250,0),(250,-250,0),(0,250,0)],[(0,1,2)]);v.mesh_for=lambda _:m
        a.world.objects=[dict(slot=0,base=1,x=2048,y=2048,offset=200,angle=0,scale=1)];a.selected=0;a.focus_object();a.tool.set('Move');a.redraw()
        self.assertEqual(set(v.handles),{'X','Y','Z'});x,y,_=v.camera.project(2048,2048,a.world.height(2048,2048)+200)
        # A color-ID pick needs a single pixel, never a full-frame image.
        with patch.object(a.renderer,'image',side_effect=AssertionError('full frame readback')):
            from gpu_view import pick
            self.assertEqual(pick(v,x,y),0);self.assertEqual(v.object_at(x,y),0);a.redraw()
        a.tool.set('Raise');a.hover(SimpleNamespace(x=x,y=y));a.redraw();self.assertTrue(a.canvas.find_withtag('brush'));a.clear_brush();a.redraw();self.assertFalse(a.canvas.find_withtag('brush'))
    def test_travel_overlays_exist_at_native_present(self):
        from test_core import Tests
        from test_door_network import door
        from interiors import new_cell
        from ftt.travel.door_network import connect
        from ftt.travel.travel import set_link
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        a=self.app;v=a.view;a.game_master=f.m
        a.world.objects=[door(0,2000,2000),door(1,2400,2200)]
        cell=new_cell(a.world,'House');cell['objects']=[door(0,4000,4000),door(1,4400,4000)];a.world.interiors.append(cell)
        connect(a.world,f.m,(-1,0),(0,0));set_link(a.world,f.m,0,1,dict(x=2200,y=2400,offset=0,angle=0,distance=160))
        a.world.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        a.world.water={'0,0':{'height':20}};a.water_grid.set(True);a.focus_arrival()
        surface=Surface(a.canvas);v.direct=surface
        frames=[]
        def present(w,h):
            surface.visible=True
            frames.append({tag:len(a.canvas.find_withtag(tag)) for tag in ('door-slot:0','door-slot:1','door-landing','vanilla-gate','interior_door','water_grid')})
        surface.present=present
        with patch.object(a.renderer,'image',side_effect=AssertionError('full frame readback')):a.redraw()
        self.assertIs(v.direct,surface);self.assertEqual(len(frames),1)
        self.assertTrue(all(frames[-1].values()),frames)
        self.assertEqual(frames[-1]['door-slot:0'],2)
        self.assertEqual(frames[-1]['interior_door'],6)
        a.show_door_markers.set(False);a.redraw();self.assertFalse(frames[-1]['door-slot:0']);self.assertFalse(frames[-1]['door-landing'])
        a.show_door_markers.set(True);a.mode.set('Map');self.assertFalse(surface.visible);self.assertTrue(a.canvas.find_withtag('door-landing'))
        a.mode.set('3D terrain');self.assertTrue(frames[-1]['door-landing'])
        v.direct=None;a.redraw();self.assertEqual(len(a.canvas.find_withtag('door-slot:0')),2)
        v.renderer=None;a.redraw();self.assertEqual(len(a.canvas.find_withtag('door-slot:0')),2)
    def test_native_overlay_refresh_on_hover(self):
        a=self.app;v=a.view;surface=Surface(a.canvas);v.direct=surface
        a.tool.set('Water');a.redraw();a.hover(SimpleNamespace(x=v.camera.width/2,y=v.camera.height/2));self.assertIsNotNone(a.redraw_timer)
        a.redraw();self.assertTrue(a.canvas.find_withtag('water_hover'))
        a.clear_brush();a.redraw();self.assertFalse(a.canvas.find_withtag('water_hover'))
        a.redraw();a.road_preview();self.assertIsNotNone(a.redraw_timer)
    @unittest.skipUnless(sys.platform=='win32','actual native drawable requires Windows')
    def test_actual_windows_surface(self):
        a=self.app;a.native_allowed=True;a.use_direct.set(True);a.configure_direct();a.redraw();self.assertIsNotNone(a.view.direct,a.view.direct_error);self.assertTrue(a.view.direct.visible);self.assertTrue(a.view.active_backend.endswith('/ native'))
        a.mode.set('Map');self.assertFalse(a.view.direct.visible);a.mode.set('3D terrain');self.assertTrue(a.view.direct.visible)
