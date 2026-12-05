"""Native room presentation: real offscreen GL, simulated WGL presentation on Linux."""
import sys,unittest
from unittest.mock import patch
from types import SimpleNamespace
import test_vanilla_interior
from app import App
from meshes import Mesh
from direct_view import DirectView

class Surface:
    def __init__(self,c,r,redraw):self.canvas=c;self.frames=0;self.closed=False;self.fail=False
    def present(self,w,h):
        self.frames+=1
        assert self.canvas.find_withtag('door-landing')
        assert not self.canvas.find_withtag('room-scene')
        if self.fail:raise RuntimeError('test native failure')
    def close(self):self.closed=True

class NativeInteriorTests(unittest.TestCase):
    def setUp(self):
        fixture=test_vanilla_interior.VanillaInteriorTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0','NVF_EXPERIMENTAL_NATIVE':'0'}):self.a=App(fixture.f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest(a.renderer_error)
        a.game_master=fixture.master;a.sync();self.manager=a.open_arrival();a.update();v=self.manager.vanilla
        for k in ('cell','door'):v.labels[k].set(next(label for label,i in v.ids[k].items() if i=={'cell':0x103,'door':0x102}[k]))
        self.w=v.open_interior();a.update();w=self.w
        for k,value in (('x','-300'),('y','150'),('z','-48')):w.vars[k].set(value)
        mesh=Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)])
        w.mesh=lambda base,priority=False:mesh
        w.draw()
    def activate(self):
        w=self.w;self.a.native_allowed=True;w.use_direct.set(True)
        with patch('direct_view.DirectView',Surface):w.switch_native()
        return w.direct
    def test_native_opt_in_and_no_readback_with_landing(self):
        w=self.w;self.assertIsNone(w.direct);self.assertFalse(w.native_available());self.assertTrue(w.canvas.find_withtag('room-scene'))
        w.use_direct.set(True);w.switch_native();self.assertFalse(w.use_direct.get())
        surface=self.activate()
        with patch.object(self.a.renderer,'image',side_effect=AssertionError('unexpected image readback')):
            w.draw();self.assertEqual(surface.frames,1);self.assertIn('/ native',w.backend.get());self.assertTrue(w.canvas.find_withtag('door-landing'));self.assertTrue(w.geometry_faces)
        w.use_direct.set(False);w.switch_native();w.draw();self.assertTrue(surface.closed);self.assertTrue(w.canvas.find_withtag('room-scene'));self.assertIn('/ readback',w.backend.get())
    def test_presentation_failure_and_close(self):
        w=self.w;s=self.activate();s.fail=True;w.draw();self.assertTrue(s.closed);self.assertIsNone(w.direct);self.assertFalse(w.use_direct.get());self.assertTrue(w.canvas.find_withtag('room-scene'));self.assertIn('test native failure',w.backend.get());self.assertTrue(w.canvas.find_withtag('door-landing'))
        s=self.activate();w.close();self.assertTrue(s.closed);self.assertIsNone(w.timer)
    def test_creation_failure_and_safe_mode(self):
        w=self.w;self.a.native_allowed=True;w.use_direct.set(True)
        with patch('direct_view.DirectView',side_effect=RuntimeError('init failure')):w.switch_native()
        w.draw();self.assertIsNone(w.direct);self.assertFalse(w.use_direct.get());self.assertIn('init failure',w.backend.get());self.assertTrue(w.canvas.find_withtag('room-scene'))
        self.a.use_gl.set(False);w.use_direct.set(True);w.switch_native();w.draw();self.assertFalse(w.native_available());self.assertIn('Software',w.backend.get());self.assertFalse(w.use_direct.get())
    def test_readback_failure_uses_software(self):
        w=self.w;s=self.activate();s.fail=True
        with patch.object(self.a.renderer,'image',side_effect=RuntimeError('readback failed')):w.draw()
        self.assertTrue(s.closed);self.assertTrue(w.gl_failed);self.assertIn('Software',w.backend.get());self.assertTrue(w.canvas.find_withtag('door-landing'))
    def test_rectangle_proxy_overlay(self):
        w=self.w;w.canvas.delete('all');w.canvas.create_rectangle(12,20,35,40,outline='#85929d')
        d=DirectView.__new__(DirectView);d.canvas=w.canvas;d.r=self.a.renderer;d.LineWidth=lambda v:None;d.primitive=unittest.mock.Mock()
        d.draw_overlays(w.camera.width,w.camera.height)
        d.primitive.assert_any_call(0x0002,[(12,20),(35,20),(35,40),(12,40)],'#85929d',1.0)
    @unittest.skipUnless(sys.platform=='win32','actual WGL requires Windows')
    def test_actual_wgl_room(self):
        self.a.native_allowed=True;w=self.w;w.use_direct.set(True);w.switch_native();w.draw();self.assertIsNotNone(w.direct,w.direct_error);self.assertTrue(w.direct.visible);w.close()
