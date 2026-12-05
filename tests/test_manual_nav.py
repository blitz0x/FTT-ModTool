import unittest,time,copy
from types import SimpleNamespace as E
from unittest.mock import patch
from core import World,export,walk,U
from ftt.navigation.navigation import *
import ftt.navigation.manual_nav as m

class ManualNavigationTests(unittest.TestCase):
    def world(self):
        w=World(size=2,relief=0);w.navigation={'cells':{'0,0':[1]*256,'1,0':[1]*256},'export':True};return w
    def test_unchanged_geometry_identical_records(self):
        w=self.world();old=build_meshes(w);w.navigation['manual']={'0,0':m.from_tiles(w.navigation['cells']['0,0'])};new=build_meshes(w)
        for k in old:self.assertEqual(parts(w,*k,old[k]),parts(w,*k,new[k]))
    def test_move_split_and_border(self):
        w=self.world();mesh=m.from_tiles([1]*256);mesh=m.moved(mesh,18,300,290);mesh=m.split(mesh,0);mesh=m.painted(mesh,0,2);w.navigation['manual']={'0,0':mesh}
        out=build_meshes(w);self.assertIn((300,290,w.height(300,290)),out[0,0]['vertices']);self.assertEqual(len(out[0,0]['triangles']),514);self.assertEqual(components(out),[1026]);self.assertEqual(len(out[0,0]['external']),16)
        labels,sizes,borders=inspect_world(w);self.assertEqual(sizes,[1026]);self.assertEqual(len(labels),1026);self.assertEqual(borders,{((0,0),(1,0)):16});self.assertTrue(out[0,0]['flags'][0]&64)
        with self.assertRaises(InterruptedError):inspect_world(w,lambda:True)
    def test_invalid_and_immutable(self):
        mesh=m.from_tiles([1]*256);before=copy.deepcopy(mesh)
        for index,x,y in ((0,1,1),(18,0,300),(18,900,900),(18,512,512)):
            with self.assertRaises(ValueError):m.moved(mesh,index,x,y)
        self.assertEqual(mesh,before)
        for bad in (copy.deepcopy(mesh),copy.deepcopy(mesh)):
            bad['faces'].pop();self.assertRaises(ValueError,m.validate,bad)
        bad=copy.deepcopy(mesh);bad['faces'][0]=bad['faces'][1][:];self.assertRaises(ValueError,m.validate,bad)
        w=self.world();w.navigation['manual']={'1,1':mesh};self.assertRaises(ValueError,w.validate)
    def test_flip_shared_edge(self):
        mesh=m.from_tiles([1]*256);edge,distance=m.nearest_edge(mesh,128,128);self.assertEqual(edge,(0,18));self.assertEqual(distance,0)
        flipped=m.flip_edge(mesh,*edge);self.assertTrue(all(1 in f[:3] and 17 in f[:3] for f in flipped['faces'][:2]));self.assertEqual(len(flipped['faces']),512)
        with self.assertRaises(ValueError):m.flip_edge(mesh,0,1)
        with self.assertRaises(ValueError):m.flip_edge(m.painted(mesh,0,0),*edge)
        w=self.world();w.navigation['manual']={'0,0':flipped};self.assertEqual(components(build_meshes(w)),[1024])

    def test_block_border_and_reopen(self):
        from test_core import Tests
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        w=self.world();mesh=m.from_tiles([1]*256);mesh=m.split(mesh,30);mesh=m.painted(mesh,31,0);w.navigation['manual']={'0,0':mesh};out=build_meshes(w)
        self.assertEqual(len(out[0,0]['external']),15);self.assertEqual(inspect_world(w)[1],components(out));self.assertEqual(inspect_world(w)[2],{((0,0),(1,0)):15})
        path=f.root/'project.json';w.save(path);w=World.load(path);w.validate();self.assertEqual(w.navigation['manual']['0,0'],mesh)
        esp=f.root/'nav.esm';export(w,f.m,esp);rs={r.id:r for r in walk(esp.read_bytes())};self.assertEqual(U('<6I',rs[nav_id(0,0)].fields()['DATA'])[2:4],(513,15))
    def test_gui_edit_and_undo(self):
        from test_core import Tests
        from app import App
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.world();a.sync();d=a.open_navigation();a.update();d.manual_enabled.set(True);d.manual_switch()
        def event(p):x,y=d.screen(p);return E(x=x,y=y)
        original=copy.deepcopy(a.world.navigation)
        # Clicking near a handle must not move the vertex or create an undo.
        d.begin(event((260,259)));d.end(event((260,259)));self.assertEqual(a.world.navigation,original)
        with patch.object(a,'snapshot_fields',wraps=a.snapshot_fields) as capture:
            d.begin(event((256,256)));self.assertIsNotNone(d.vertex_drag);d.drag(event((300,290)));self.assertEqual(a.world.navigation,original);capture.assert_not_called();d.end(event((300,290)));capture.assert_called_once()
        self.assertEqual(a.world.navigation['manual']['0,0']['vertices'][18],[300,290]);d.history(False);self.assertEqual(a.world.navigation,original);d.history(True)
        d.begin(event((300,290)));d.drag(event((900,900)));d.end(event((900,900)));self.assertEqual(a.world.navigation['manual']['0,0']['vertices'][18],[300,290])
        d.begin(event((0,0)));self.assertIsNone(d.vertex_drag);d.manual_mode.set('Split triangle');d.manual_switch();d.begin(event((180,50)));self.assertEqual(len(a.world.navigation['manual']['0,0']['faces']),514)
        d.manual_mode.set('Paint triangle');d.mode.set(0);d.manual_switch();d.begin(event((180,50)));self.assertEqual(authored_count(a.world.navigation,0,0),513)
        d.regions.set(True);d.check();deadline=time.monotonic()+10
        while d.generation and time.monotonic()<deadline:a.update();time.sleep(.01)
        self.assertIsNone(d.generation);self.assertIn('1,025 triangles',d.status.get());self.assertTrue(d.region_labels());self.assertTrue(d.canvas.find_withtag('nav_border'))
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=True):d.reset_geometry()
        self.assertNotIn('manual',a.world.navigation);d.history(False);self.assertIn('manual',a.world.navigation);
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=True):d.clear()
        self.assertNotIn('manual',a.world.navigation);d.history(False);self.assertIn('manual',a.world.navigation);d.close()
