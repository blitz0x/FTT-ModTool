import json, os, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app import App

class StartupSafety(unittest.TestCase):
    def test_old_native_preference_cannot_activate_surface(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {'NVF_SOFTWARE':'0', 'NVF_EXPERIMENTAL_NATIVE':'0'}):
            p=Path(d)/'settings.json';p.write_text(json.dumps({'use_direct': True, 'use_gl':True}))
            with patch('app.native_supported',return_value=False), patch('direct_view.DirectView', side_effect=AssertionError('native surface must not start')) as native:
                a=App(p)
                try:
                    from core import World
                    a.world=World(size=1);a.sync(draw=False)
                    a.select_workflow('World Builder',remember=False);a.update();a.redraw();self.assertFalse(a.use_direct.get());self.assertIsNone(a.view.direct)
                    a.use_direct.set(True);a.configure_direct();self.assertFalse(a.use_direct.get());native.assert_not_called()
                    if a.renderer:self.assertTrue(a.view.active_backend.endswith('/ readback'))
                finally:a.destroy()
    def test_safe_mode_bypasses_gl_and_preserves_preference(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {'NVF_SOFTWARE':'1','NVF_EXPERIMENTAL_NATIVE':'1'}):
            p=Path(d)/'settings.json';p.write_text(json.dumps({'use_direct':True,'use_gl':True}))
            with patch('native_gl.Renderer',side_effect=AssertionError('OpenGL must not initialize')) as renderer:
                a=App(p)
                try:
                    a.update();self.assertFalse(a.native_allowed);self.assertFalse(a.use_direct.get());self.assertIsNone(a.renderer);renderer.assert_not_called();self.assertTrue(json.loads(p.read_text())['use_gl'])
                finally:a.destroy()
