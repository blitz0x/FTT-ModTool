from world_capacity import MAX_EXTERIOR_OBJECTS
import math, unittest
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from core import World, export, walk
from scatter import ScatterSettings, ScatterStroke, slope_at
from app import App
import test_core

class ScatterTests(unittest.TestCase):
    def test_spacing_seed_bounds_and_scale(self):
        w=World(size=1,relief=0);w.objects=[dict(slot=9,base=101,x=1000,y=1000,offset=0,angle=0,scale=1)]
        cfg=ScatterSettings(spacing=160,min_scale=.6,max_scale=.9,seed=17)
        def sample():
            stroke=ScatterStroke(w,[101,102],cfg);return stroke.paint((1000,1000),1000,20)+stroke.paint((3000,3000),1000,20)
        a=sample();self.assertEqual(a,sample());self.assertGreater(len(a),20);self.assertEqual(len({o['slot'] for o in a}),len(a));self.assertNotIn(9,[o['slot'] for o in a]);self.assertEqual(len(w.objects),1)
        for i,o in enumerate(a):
            self.assertIn(o['base'],[101,102]);self.assertTrue(.6<=o['scale']<=.9);self.assertTrue(0<=o['x']<4096 and 0<=o['y']<4096);self.assertGreaterEqual(math.hypot(o['x']-2048,o['y']-2048),512)
            for other in w.objects+a[:i]:self.assertGreaterEqual(math.hypot(o['x']-other['x'],o['y']-other['y']),160-1e-8)
    def test_slope_and_limit(self):
        w=World(size=1,relief=0);w.heights=[[i*16 for i in range(w.n)] for _ in range(w.n)]
        self.assertAlmostEqual(slope_at(w,2000,2000),45);self.assertEqual(ScatterStroke(w,[101],ScatterSettings(slope=30)).paint((1200,1200),500,20),[])
        w.objects=[dict(slot=i,x=0,y=0) for i in range(MAX_EXTERIOR_OBJECTS-1)];stroke=ScatterStroke(w,[101],ScatterSettings(slope=90,random_yaw=False));a=stroke.paint((1000,1000),600,20);self.assertEqual(len(a),1);self.assertEqual(a[0]['slot'],MAX_EXTERIOR_OBJECTS-1);self.assertEqual(a[0]['angle'],0);self.assertEqual(stroke.paint((3000,3000),800,20),[])
    def test_invalid_settings(self):
        for cfg in (ScatterSettings(spacing=0),ScatterSettings(min_scale=3,max_scale=1),ScatterSettings(slope=float('nan'))):
            with self.assertRaises(ValueError):ScatterStroke(World(size=1),[101],cfg)
    def test_scatter_export(self):
        f=test_core.Tests();f.setUp()
        try:
            w=World(size=1,relief=0);w.objects=ScatterStroke(w,[0x101],ScatterSettings()).paint((1000,1000),900,10);p=f.root/'Scatter.esm';export(w,f.m,p)
            refs=[r for r in walk(p.read_bytes()) if r.typ=='REFR'];self.assertEqual(len(refs),1+len(w.objects));self.assertGreater(len(w.objects),0)
        finally:f.tearDown()
    def test_gui_stroke_undo_persist_and_sliders(self):
        f=test_core.Tests();f.setUp();a=App(f.root/'settings.json')
        try:
            a.game_master=f.m;a.world=World(size=1,relief=0);a.mode.set('Map');a.sync();a.update();a.query.set('TestRock');a.assets.selection_set(0);a.add_scatter_asset();self.assertEqual(a.scatter_ids,[0x101]);a.tool_buttons['Scatter'].invoke();d=a.scatter_window;d.vars['radius'].set('6');d.vars['power'].set('12');d.apply();self.assertEqual(a.tool.get(),'Scatter');self.assertEqual(a.scatter_radius.get(),6);self.assertEqual(a.scatter_power.get(),12);a.update();a.start_scatter((800,800));a.paint_scatter((3200,3200));a.end_stroke();a.update();n=len(a.world.objects);self.assertGreater(n,12);self.assertEqual(len(a.undo),1);self.assertTrue(a.autosave());a.undo_action();self.assertEqual(a.world.objects,[])
        finally:a.destroy()
        b=App(f.root/'settings.json')
        try:self.assertEqual(len(b.world.objects),n);self.assertEqual(b.scatter_ids,[0x101]);self.assertEqual(b.scatter_radius.get(),6);self.assertEqual(b.scatter_power.get(),12)
        finally:b.destroy();f.tearDown()
