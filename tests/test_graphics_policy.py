import os,sys,unittest,tkinter as tk
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from app import App
from mesh_view import Preview
from ftt.characters.character_workshop_ui import CharacterModelView
from graphics import Presentation
from meshes import Mesh
from interiors import new_cell
from preferences import read_settings

class Surface:
    def __init__(self,c,r,redraw):self.canvas=c;self.frames=0;self.closed=False;self.visible=False;self.fail=False
    def present(self,w,h):
        self.frames+=1;self.visible=True
        if self.fail:raise RuntimeError('simulated native error')
    def close(self):self.closed=True;self.visible=False
    def hide(self):self.visible=False

class GraphicsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'0','NVF_EXPERIMENTAL_NATIVE':'0'}):self.a=App(Path(self.tmp.name)/'settings.json')
        self.addCleanup(self.a.destroy);self.a.update()
        if not self.a.renderer:self.skipTest(self.a.renderer_error)
        self.a.native_allowed=True
        self.patch=patch('direct_view.DirectView',Surface);self.patch.start();self.addCleanup(self.patch.stop)
    def model(self,cls=Preview):
        w=tk.Toplevel(self.a);c=tk.Canvas(w,width=240,height=160);c.pack();w.update();v=cls(c,self.a.renderer);v.set(Mesh([(-1,0,0),(1,0,0),(0,0,2)],[(0,1,2)]));w.update();return w,v
    def test_shared_policy_and_failure(self):
        a=self.a;w1,v1=self.model();w2,v2=self.model(CharacterModelView)
        a.use_direct.set(True);a.switch_renderer();a.update();self.assertTrue(read_settings(a.preferences_path)['native_presentation']);self.assertIsNotNone(v1.presentation.surface);self.assertIsNotNone(v2.presentation.surface)
        s=v1.presentation.surface;t=v2.presentation.surface
        v2.fit_points=[((0,0,1),'#ffffff')]
        with patch.object(a.renderer,'image',side_effect=AssertionError('unexpected full-frame readback')):
            v1.draw();v2._draw_now();self.assertGreater(s.frames,0);self.assertGreater(t.frames,0);self.assertTrue(any(v2.canvas.type(i)=='oval' for i in v2.canvas.find_all()))
        s.fail=True;v1.draw();self.assertTrue(s.closed);self.assertIsNone(v1.presentation.surface);self.assertTrue(a.use_direct.get());self.assertIs(v2.presentation.surface,t);self.assertIn('simulated native error',v1.presentation.error);v1.draw();self.assertIsNone(v1.presentation.surface)
        a.use_direct.set(False);a.switch_renderer();a.update();self.assertTrue(t.closed);self.assertIsNone(v2.presentation.surface);self.assertFalse(read_settings(a.preferences_path)['native_presentation']);w1.destroy();w2.destroy()
    def test_interior_and_game_preview(self):
        a=self.a;from test_core import Tests
        f=Tests();f.setUp();self.addCleanup(f.tearDown);a.game_master=f.m;a.sync();a.world.interiors.append(new_cell(a.world,'Test room'));d=a.open_interiors();a.update();p=d.open_game_preview();a.update();a.use_direct.set(True);a.switch_renderer();a.update();d.draw();p.draw();self.assertIsNotNone(d.presentation.surface);self.assertIsNotNone(p.presentation.surface)
        with patch.object(a.renderer,'image',side_effect=AssertionError('unexpected full-frame readback')):d.draw();p.draw();self.assertIn('Native',p.status.get())
        s=p.presentation.surface;p.destroy();self.assertTrue(s.closed)
    def test_incompatible_view_and_software(self):
        from ftt.characters.face_paint_ui import PaintModelView
        # Check painting policy without constructing a full paint document.
        self.assertFalse(PaintModelView.native_compatible)
        w,v=self.model();a=self.a;a.use_direct.set(True);a.switch_renderer();a.update();s=v.presentation.surface;self.assertIsNotNone(s)
        a.use_gl.set(False);a.switch_renderer();a.update();self.assertTrue(s.closed);self.assertIsNone(v.renderer);self.assertEqual(v.presentation.status,'Software');w.destroy()
    def test_dialog_available_from_home(self):
        a=self.a;w=a.graphics_settings();a.update();self.assertEqual(w.title(),'Graphics settings');self.assertIs(a.graphics_settings(),w);w.destroy()
