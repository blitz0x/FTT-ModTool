import math
import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from core import World, export_archive
from viewport import Camera
from app import App
import test_core

class CameraTests(unittest.TestCase):
    def test_flat_surface_roundtrip(self):
        w=World(size=1,relief=0); c=Camera(width=900,height=680); c.fit(w)
        for yaw in (0,45,130,270):
            for pitch in (15,38,85):
                c.yaw=yaw;c.pitch=pitch
                for x,y in ((100,100),(2048,2048),(3999,1000)):
                    sx,sy,_=c.project(x,y,512);p=c.pick(w,sx,sy,(512,512));self.assertIsNotNone(p)
                    self.assertAlmostEqual(x,p[0],places=2);self.assertAlmostEqual(y,p[1],places=2)
    def test_pan_and_zoom(self):
        w=World(size=2);c=Camera(width=800,height=600);c.fit(w);p=(4000,3900,500);a=c.project(*p);c.pan(21,-15);b=c.project(*p)
        self.assertAlmostEqual(b[0]-a[0],21);self.assertAlmostEqual(b[1]-a[1],-15)
        c.magnify(1000);self.assertEqual(c.zoom,32);c.orbit(100,1000);self.assertEqual(c.pitch,85)
    def test_miss(self):
        w=World(size=1);c=Camera(width=800,height=600);c.fit(w)
        self.assertIsNone(c.pick(w,-10000,-10000,(0,2000)))

class EditorTests(unittest.TestCase):
    def test_interactive_edit_and_export(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        app=App(f.root/'settings.json');self.addCleanup(app.destroy);errors=[];app.report_callback_exception=lambda *e:errors.append(e);app.update();app.game_master=f.m;app.world=World(size=1,relief=0);app.select_workflow('World Builder');app.sync();app.focus_arrival();app.update()
        def event(x,y):
            # Project against the settled, currently displayed viewport.
            app.update();app.redraw()
            sx,sy,_=app.view.camera.project(x,y,app.world.height(x,y));return SimpleNamespace(x=sx,y=sy)
        # Place, move, undo and select in the 3D viewport.
        app.query.set('TestRock');app.assets.selection_set(0);app.place_mode();self.assertEqual(app.mode.get(),'3D terrain');app.click(event(1700,1800));self.assertEqual(len(app.world.objects),1)
        self.assertAlmostEqual(app.world.objects[0]['x'],1700,places=2)
        app.tool.set('Move');app.click(event(2300,2200));app.end_stroke();self.assertAlmostEqual(app.world.objects[0]['x'],2300,places=2);app.undo_action();self.assertAlmostEqual(app.world.objects[0]['x'],1700,places=2)
        app.tool.set('Raise');before=app.world.heights[16][16];app.click(event(2048,2048));app.end_stroke();self.assertGreater(app.world.heights[16][16],before)
        app.tool.set('Smooth');app.click(event(2048,2048));app.end_stroke();app.world.validate()
        app.wire.set(True);app.redraw();app.mode.set('Map');self.assertIsNotNone(app.mapbox);app.mode.set('3D terrain');app.update();self.assertIsNone(app.mapbox)
        export_archive(app.world,f.m,f.root/'Edited.zip');self.assertTrue((f.root/'Edited.zip').exists());self.assertEqual(errors,[])
    def test_sculpt_keeps_encodable_slopes(self):
        with TemporaryDirectory() as temp:
            app=App(Path(temp)/'settings.json');self.addCleanup(app.destroy);app.world=World(size=1,relief=0);app.mode.set('Map');app.sync();app.brush.set('1');app.strength.set('20');app.tool.set('Raise')
            for _ in range(12):app.sculpt((2048,2048))
            app.world.validate();self.assertEqual(app.world.heights[16][16]-64,127)
