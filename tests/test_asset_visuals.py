import time, unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import Entry,World
from interiors import new_cell
from test_door_network import door
from test_meshes import fixture_nif
import test_core
from asset_visuals import model_entry

class AssetVisualTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        (f.root/'meshes').mkdir();(f.root/'meshes'/'door.nif').write_bytes(fixture_nif());(f.root/'meshes'/'other.nif').write_bytes(fixture_nif(True))
        f.m.entries[0x102]=Entry(0x102,'DOOR','TestDoor','Test door','door.nif');f.m.entries[0x202]=Entry(0x202,'DOOR','OtherDoor','Other door','other.nif');f.m.entries[0x302]=Entry(0x302,'DOOR','MissingDoor','Missing door','missing.nif')
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e)
        self.a.game_master=f.m;w=self.a.world=World(size=2,objects=[door(0)]);c=new_cell(w,'House');c['objects']=[door(0,4000,4000)];w.interiors.append(c);self.a.sync();self.a.update()
    def pump(self,condition,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.a.update()
            if condition():return True
            time.sleep(.02)
        return False
    def test_travel_thumbnails_and_filter(self):
        n=self.a.open_door_network((-1,0));t=n.overview;v=t.visuals
        self.assertTrue(self.pump(lambda:(0x102,'door.nif') in v.cache))
        self.assertIsNot(v.cache[(0x102,'door.nif')],v.missing)
        self.assertTrue(t.item('-1:0','image'));n.query.set('not-a-door');self.assertTrue(self.pump(lambda:not v.shown));n.query.set('');self.assertTrue(self.pump(lambda:bool(t.item('-1:0','image'))))
        n.show_generated(0,0);g=n.generated.doors.visuals;self.assertTrue(self.pump(lambda:(0x102,'door.nif') in g.cache));n.close();self.assertTrue(v.closed);self.assertTrue(g.closed);self.assertEqual(self.errors,[])
    def test_vanilla_browser_and_grab(self):
        n=self.a.open_door_network();n.show_vanilla();self.a.update();v=n.vanilla;d=v.visual_doors();self.a.update()
        def descendants(w):
            for c in w.winfo_children():yield c;yield from descendants(c)
        from tkinter import ttk
        t=next(c for c in descendants(d) if isinstance(c,ttk.Treeview));t.selection_set(str(0x202));self.assertTrue(self.pump(lambda:0x202 in self.a.mesh_cache));self.assertTrue(self.pump(lambda:(0x202,'other.nif') in t.visuals.cache))
        t.focus_set();t.event_generate('<Return>');self.a.update();self.assertFalse(d.winfo_exists());self.assertEqual(v.ids['door'][v.labels['door'].get()],0x202);self.assertIsNone(self.a.grab_current());self.assertTrue(self.pump(lambda:v.door_visual.preview.mesh is not None));v.load();n.close();self.assertEqual(self.errors,[])
    def test_record_path_matching_not_local_id(self):
        self.assertEqual(model_entry(self.a,SimpleNamespace(id=0x102,model='other.nif')).id,0x202)
        self.assertIsNone(model_entry(self.a,SimpleNamespace(id=0x102,model='not-installed.nif')))
