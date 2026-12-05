import unittest
from unittest.mock import patch
import test_narrative
from core import World
from original_location_ui import OriginalLocationBrowser
from session import encode,encode_session
from app import App,OriginalAreasHistory

class Integration(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def app(self):
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.sync();a.update();self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e);return a
    def test_tabs_npc_placement_and_undo(self):
        a=self.app();self.assertTrue(a.set_original_area_included(0x103,True));self.assertTrue(a.set_original_area_included(0x106,True));self.assertTrue(a.locations.open((-1,0x103)));a.update();v=a.locations.original_editor;self.assertTrue(v.winfo_ismapped());self.assertIs(v.scene.canvas.winfo_toplevel(),a);self.assertFalse(a.canvas.winfo_ismapped());v.scene.camera.x=4321
        v.edit();a.update();
        for k,val in dict(x=-123,y=56,z=24,angle=180).items():v.scene.transform_vars['offset' if k=='z' else k].set(str(val))
        v.scene.commit_fields();v.scene.apply();a.update();p=a.world.narrative['npcs'][self.n]['placement'];self.assertEqual((p['world'],p['cell'],p['x'],p['z']),(-1,0x103,-123,24));self.assertTrue(v.winfo_ismapped());a.undo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.n]['placement']['world'],0);a.redo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.n]['placement']['world'],-1)
        self.assertTrue(a.locations.open((-1,0x106)));a.update();self.assertIsNotNone(a.locations.original_editor.scene.terrain);self.assertTrue(a.locations.open((-1,0x103)));a.update();self.assertEqual(a.locations.original_editor.scene.camera.x,4321)
        self.assertTrue(a.locations.open((0,-1)));a.update();self.assertTrue(a.canvas.winfo_ismapped());self.assertFalse(a.locations.original_editor.winfo_ismapped());self.assertFalse(self.errors)
    def test_metadata_add_no_full_snapshot_or_write(self):
        a=self.app();a.project=self.root/'project.nvfw.json';self.assertTrue(a.autosave());before=a.project.read_bytes()
        with patch.object(a,'history_state',side_effect=AssertionError('full snapshot')),patch('app.atomic_text',side_effect=AssertionError('immediate save')):
            self.assertTrue(a.set_original_area_included(0x103,True));self.assertIsInstance(a.undo[-1][1],OriginalAreasHistory);a.undo_action();self.assertNotIn('259',a.world.original_areas);a.redo_action();self.assertIn('259',a.world.original_areas)
        self.assertEqual(a.project.read_bytes(),before);self.assertTrue(a.autosave());self.assertIn('259',World.load(a.project).original_areas)
        with patch('app.atomic_text',side_effect=AssertionError('unchanged save')):a.save()
        self.assertFalse(self.errors)
    def test_reuse_encoded_world(self):
        import json
        d={'version':1,'world':self.w.__dict__,'project':None};self.assertEqual(json.loads(encode_session(d,encode(d['world']))),json.loads(encode(d)))
    def test_browser_layout_and_open(self):
        a=self.app();d=OriginalLocationBrowser(a,cell=0x103);d.geometry('900x600');a.update();a.update_idletasks()
        for b in (d.add_btn,d.preview_btn,d.open_location,d.new,d.move,d.open_btn):
            self.assertTrue(b.winfo_ismapped(),b['text']);self.assertLessEqual(b.winfo_rootx()+b.winfo_width(),d.winfo_rootx()+d.winfo_width(),b['text']);self.assertLessEqual(b.winfo_rooty()+b.winfo_height(),d.winfo_rooty()+d.winfo_height(),b['text'])
        d.open_location.invoke();a.update();self.assertFalse(d.winfo_exists());self.assertEqual(a.locations.active,(-1,0x103));self.assertIn('259',a.world.original_areas);self.assertFalse(self.errors)
