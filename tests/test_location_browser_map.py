import unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import Master,record,group,z,P,World
from test_world_gates import GateTests
from original_locations import catalog,landmarks,browse_status,modified

class LocationBrowserMap(unittest.TestCase):
    def setUp(self):
        f=GateTests();f.setUp();self.addCleanup(f.doCleanups);f.add_mojave();self.root=f.f.root;path=f.f.m.path
        def marker(i,name,x,y,flags=0):return record('REFR',i,[('XMRK',b''),('FULL',z(name)),('DATA',P('<6f',x,y,640,0,0,0))],flags)
        path.write_bytes(path.read_bytes()+group(0,'WRLD',group(1,0x104,group(6,0x109,group(8,0x109,marker(0x900,'Test Settlement',-100,250),marker(0x901,'Old Trading Post',-900,300),marker(0x902,'Deleted Landmark',200,200,0x20),marker(0x903,'Outside indexed cells',90000,90000))))))
        self.m=Master(path)
    def test_parse_markers_by_absolute_position(self):
        self.assertEqual(set(landmarks(self.m)),{(-1,0)})
        self.assertEqual({x[0] for x in landmarks(self.m)[(-1,0)]},{'Test Settlement','Old Trading Post'})
        self.assertIn('Test Settlement',catalog(self.m)[0x111][0]);self.assertEqual(catalog(self.m)[0x106][0],'Mojave (0, 0)')
    def app(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=self.m;a.sync();a.update();return a
    def test_named_search_map_and_raw_cells(self):
        from original_location_ui import OriginalLocationBrowser
        a=self.app();before=a.world.__dict__.copy();d=OriginalLocationBrowser(a);a.update()
        self.assertTrue(d.tree.exists('273'));self.assertFalse(d.tree.exists('262'));d.search.set('trading post');a.update();self.assertEqual(d.tree.get_children(),('273',))
        d.tree.selection_set('273');a.update();self.assertEqual(d.map.selected,(-1,0));self.assertGreaterEqual(len(d.map.marker_hits),1)
        d.choose_map((0,0));a.update();self.assertEqual(d.selected(),262);self.assertEqual(d.map.selected,(0,0));self.assertTrue(d.tree.exists('262'));d.filter.set('All exterior cells');a.update();self.assertEqual(set(d.tree.get_children()),{'262','273'})
        d.destroy();self.assertEqual(a.world.__dict__,before)
    def test_preview_only_and_read_only_3d(self):
        from original_location_ui import OriginalLocationBrowser
        self.m.location_blocked={0x111:'Example.esm'};a=self.app();d=OriginalLocationBrowser(a,cell=0x111);a.update();self.assertEqual(browse_status(self.m,0x111,catalog(self.m)[0x111]),'Preview only');self.assertIn('Example.esm',d.info.get());self.assertTrue(d.new.instate(['disabled']));self.assertTrue(d.preview_btn.instate(['!disabled']))
        before=a.world.__dict__.copy();v=d.preview();self.assertIsNotNone(v);a.update();v.draw();self.assertTrue(v.preview_mode);self.assertIsNone(v.door());self.assertFalse(v.edit_flow.winfo_ismapped());self.assertFalse(v.inspector.winfo_ismapped());self.assertFalse(v.apply_btn.winfo_ismapped());self.assertTrue(all(not r['movable'] for r in v.refs));v.click(SimpleNamespace(x=20,y=20));v.apply();v.close();a.update();self.assertEqual(a.world.__dict__,before)
        d.ready_only.set(True);d.refresh();a.update();self.assertFalse(d.tree.exists('273'));d.destroy()
    def test_home_modified_landmark_name(self):
        w=World(size=1,route=dict(kind='mojave',cell=0x109,door=0x102,x=-100,y=200,z=640,angle=0));v=modified(w,self.m)[('mojave',-1,0)];self.assertIn('Test Settlement',v['name']);self.assertEqual(v['cell'],0x111)
    def test_explicit_add_remove_from_home(self):
        from original_location_ui import OriginalLocationBrowser
        a=self.app();e=a.workflows.explorer('Contents');d=OriginalLocationBrowser(a,cell=0x111);a.update();self.assertIn('Add to project',d.add_btn['text']);d.add_btn.invoke();a.update();key='original:mojave:-1:0';e.refresh();self.assertTrue(e.tree.exists(key));self.assertEqual(e.tree.item(key,'values')[0],'Original exterior');self.assertIn((-1,0),d.map.included);self.assertNotIn((-1,0),d.map.changed);d.filter.set('Modified only');a.update();self.assertFalse(d.tree.get_children());d.filter.set('Project locations');a.update();self.assertEqual(d.tree.get_children(),('273',));d.tree.selection_set('273');a.update();d.add_btn.invoke();a.update();e.refresh();self.assertFalse(e.tree.exists(key));d.destroy()
    def test_major_landmarks(self):
        from original_locations import major_landmark
        self.assertTrue(major_landmark('Goodsprings'));self.assertTrue(major_landmark('Novac'));self.assertFalse(major_landmark('Goodsprings Cave'))
    def test_add_interior_and_home_remove_undo(self):
        from original_location_ui import OriginalLocationBrowser
        a=self.app();e=a.workflows.explorer('Contents');d=OriginalLocationBrowser(a,cell=0x103);a.update();d.add_btn.invoke();a.update();d.destroy();e.refresh();key='original:cell:259';self.assertTrue(e.tree.exists(key));self.assertEqual(e.tree.item(key,'values')[0],'Original interior');e.tree.selection_set(key);a.update();self.assertTrue(e.remove_btn.instate(['!disabled']))
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_selected()
        a.update();self.assertFalse(e.tree.exists(key));a.undo_action();a.update();e.refresh();self.assertTrue(e.tree.exists(key));self.assertIn('259',a.world.original_areas)
