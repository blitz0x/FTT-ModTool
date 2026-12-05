import random,time,unittest
from types import SimpleNamespace as Event
from unittest.mock import patch
from ftt.navigation.navigation import *
from core import World,export,walk,U

class TriangleNavigationTests(unittest.TestCase):
    def test_all_encodings_and_legacy(self):
        for code,states in enumerate(TILE_STATES):
            for half in (0,1):
                for state in (0,1,2):
                    expected=list(states);expected[half]=state
                    self.assertEqual(triangle_states(edit_triangle(code,half,state)),tuple(expected))
        self.assertEqual(TILE_STATES[:3],((0,0),(1,1),(2,2)))
        self.assertEqual(triangle_count(list(range(9))),12)

    def test_half_triangles_and_borders(self):
        w=World(size=2,relief=0);a=[0]*256;b=a[:];a[15]=3;b[0]=6
        w.navigation={'cells':{'0,0':a,'1,0':b}}
        mesh=build_meshes(w);self.assertEqual(components(mesh),[2]);self.assertEqual(mesh[0,0]['external'],[(nav_id(1,0),0)])
        self.assertEqual(mesh[1,0]['flags'][0]&64,64);self.assertEqual(len(mesh[0,0]['vertices']),3)
        labels,sizes,borders=inspect_tiles(w.navigation['cells']);self.assertEqual(sizes,[2]);self.assertEqual(borders,{((0,0),(1,0)):1})
        b[0]=3;self.assertEqual(components(build_meshes(w)),[1,1]);self.assertEqual(inspect_tiles(w.navigation['cells'])[1:],([1,1],{}))

    def test_random_topology_matches_mesh(self):
        w=World(size=2,relief=0);r=random.Random(87)
        for _ in range(5):
            cells={key(x,y):[r.randrange(9) for _ in range(256)] for x in range(2) for y in range(2)}
            w.navigation={'cells':cells};mesh=build_meshes(w);labels,sizes,borders=inspect_tiles(cells)
            self.assertEqual(sizes,components(mesh));self.assertEqual(len(labels),sum(sizes));self.assertEqual(sum(borders.values())*2,sum(len(m['external']) for m in mesh.values()))
        with self.assertRaises(InterruptedError):inspect_tiles(cells,lambda:True)

    def test_export_and_reload(self):
        from test_core import Tests
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=1,relief=0);a=[0]*256;a[0]=5;a[1]=4;w.navigation={'export':True,'cells':{'0,0':a}}
        p=f.root/'world.json';w.save(p);w=World.load(p);self.assertEqual(w.navigation['cells']['0,0'],a)
        esp=f.root/'test.esm';export(w,f.m,esp);m=next(r for r in walk(esp.read_bytes()) if r.typ=='NAVM');self.assertEqual(U('<6I',m.fields()['DATA'])[2],2)
        w.navigation['cells']['0,0'][0]=9
        with self.assertRaises(ValueError):w.validate()

    def test_gui_triangle_undo_and_border(self):
        from app import App
        from test_core import Tests
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=2,relief=0);a.sync();d=a.open_navigation();a.update();d.generate(False)
        d.triangle_mode.set(True);d.change_brush();d.mode.set(0);ox,oy=d.origin;step=d.tile_size
        event=Event(x=ox+step*.75,y=oy+step*.75);self.assertEqual(d.locate(event),(0,15,0));d.begin(event);d.end();self.assertEqual(d.cells()['0,0'][15*16],4)
        d.history(False);self.assertEqual(d.cells()['0,0'][15*16],1);d.history(True);self.assertEqual(d.cells()['0,0'][15*16],4)
        d.regions.set(True);d.check();self.assertTrue(d.region_labels());self.assertIn('511 triangles',d.status.get());self.assertTrue(d.canvas.find_withtag('nav_border'))
        d.begin(Event(x=ox+step*.25,y=oy+step*.25));d.end();self.assertFalse(d.region_labels());d.close()

    def test_background_fallback_and_inspection(self):
        from app import App
        from test_core import Tests
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=5,relief=0);a.sync();d=a.open_navigation();a.update();d.geometry_mode.set(False)
        def wait():
            deadline=time.monotonic()+10
            while d.generation and time.monotonic()<deadline:a.update();time.sleep(.01)
            self.assertIsNone(d.generation)
        d.generate(True);self.assertIsNotNone(d.generation);wait();self.assertEqual(len(d.cells()),25)
        d.regions.set(True);d.check();self.assertIsNotNone(d.generation);wait();self.assertEqual(len(d.region_labels()),25*512);self.assertIn('40 joined cell pairs',d.status.get())
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=True):d.generate(True);d.cancel_generation()
        wait();self.assertIn('canceled',d.status.get());self.assertEqual(len(d.cells()),25);d.close()
