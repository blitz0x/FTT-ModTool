"""No full project encoding/compression/validation/disk flush on interactive edits."""
from release_check import ROOT
import ast, json, unittest
from pathlib import Path
from types import SimpleNamespace as E
from unittest.mock import patch
from contextlib import ExitStack
from core import World, Entry
from app import App
from edit_history import TerrainStrokeHistory, FieldHistory, clone_session
from multiworld import add, switch, worlds
from test_location_workspace import IntegratedLocations

class EditPriority(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def guard(self):
        stack=ExitStack();self.addCleanup(stack.close);a=self.a
        for obj,name in ((a,'history_state'),(a,'autosave'),(World,'validate')):
            stack.enter_context(patch.object(obj,name,side_effect=AssertionError('Interactive edit invoked '+name)))
        for name in ('app.encode','app.atomic_text','zlib.compress'):
            stack.enter_context(patch(name,side_effect=AssertionError('Interactive edit invoked '+name)))
        return stack
    def terrain(self):
        a=self.a;a.select_workflow('World Builder');a.mode.set('Map');a.world.shared_bodies={'female':{'embedded':'x'*32_000_000}}
        a.game_master.entries[0x110]=Entry(0x110,'LTEX','Dirt','');a.paint_palette=[0x110];a.paint_material=0x110;a.refresh_paint_panel();a.update();return a
    def test_paint_mouse_down_drag_release_undo_and_erase(self):
        a=self.terrain();a.activate_paint('Paint');a.update()
        with self.guard(),patch.object(a,'coords',return_value=(2000,2000)):
            a.click(E(x=100,y=100,state=0));self.assertTrue(a.stroke)
            journal=a.history_pending[1];self.assertIsInstance(journal,TerrainStrokeHistory);self.assertGreater(len(journal.before),0)
            a.paint_dab((2200,2100));a.end_stroke();paint=json.dumps(a.world.paint,sort_keys=True);self.assertEqual(len(a.undo),1)
            a.undo_action();self.assertFalse(a.world.paint);a.redo_action();self.assertEqual(json.dumps(a.world.paint,sort_keys=True),paint)
            a.activate_paint('Erase');a.start_paint((2000,2000));a.end_stroke();self.assertNotEqual(json.dumps(a.world.paint,sort_keys=True),paint)
            a.undo_action();self.assertEqual(json.dumps(a.world.paint,sort_keys=True),paint)
        self.assertEqual(len(a.world.shared_bodies['female']['embedded']),32_000_000);self.assertFalse(self.errors)
    def test_sculpt_stroke_is_sparse_and_noop_does_not_clear_redo(self):
        a=self.terrain();a.tool.set('Raise');a.update();old=[r[:] for r in a.world.heights]
        with self.guard(),patch.object(a,'coords',return_value=(2000,2000)):
            a.click(E(x=100,y=100,state=0));a.sculpt((2300,2100));a.end_stroke();new=[r[:] for r in a.world.heights]
            self.assertNotEqual(old,new);journal=a.undo[-1][1];self.assertIsInstance(journal,TerrainStrokeHistory);self.assertLess(len(journal.before),a.world.n**2)
            a.undo_action();self.assertEqual(a.world.heights,old);a.snapshot_terrain_stroke('No change','heights');a.finish_edit();self.assertEqual(len(a.redo),1)
            a.redo_action();self.assertEqual(a.world.heights,new)
    def test_water_and_navigation_use_scoped_history_and_queued_save(self):
        a=self.terrain();a.water_height.set('700');a.activate_water('Water')
        with self.guard():
            a.water_click((2000,2000),'Water');a.end_stroke();self.assertIsInstance(a.undo[-1][1],FieldHistory)
            a.undo_action();self.assertFalse(a.world.water);a.redo_action();self.assertTrue(a.world.water)
            a.snapshot_fields('Navigation',('navigation',));a.world.navigation['export']=True;a.finish_edit();a.undo_action();self.assertNotIn('export',a.world.navigation);a.redo_action();self.assertTrue(a.world.navigation['export']);self.assertTrue(a._narrative_autosave_pending)
    def test_stroke_undo_does_not_switch_exteriors_or_overwrite_other_data(self):
        a=self.terrain();a.world=add(a.world,'Second','Second',1,relief=0);a.world=switch(a.world,0);a.sync();a.activate_paint('Paint');a.start_paint((2000,2000));a.end_stroke();a.world=switch(a.world,1);a.sync();a.world.texture=0x110
        a.undo_action();self.assertEqual(a.world.world_slot,1);self.assertEqual(a.world.texture,0x110);self.assertFalse(worlds(a.world)[0].paint)
        a.redo_action();self.assertTrue(worlds(a.world)[0].paint)
    def test_structural_fallback_does_not_encode_and_detaches_assets(self):
        a=self.terrain();a.world.project_characters={'test':{'assets':{'x':'a'*10000},'rows':[1]}}
        with patch('app.encode',side_effect=AssertionError('encoding')),patch('zlib.compress',side_effect=AssertionError('compression')):
            a.snapshot('Structural');a.world.project_characters['test']['rows'].append(2);a.finish_edit();old=a.undo[-1][1]
            self.assertEqual(old['project_characters']['test']['rows'],[1]);self.assertIs(old['project_characters']['test']['assets']['x'],a.world.project_characters['test']['assets']['x'])
        detached=clone_session(a.session_data());a.world.heights[0][0]+=1;a.world.project_characters['test']['rows'].append(3);self.assertNotEqual(detached['world']['heights'],a.world.heights);self.assertEqual(detached['world']['project_characters']['test']['rows'],[1,2])

class Audit(unittest.TestCase):
    def test_no_interactive_full_snapshot_or_autosave_calls(self):
        # Audit all shipped Python UI modules, not just a single brush callback.
        # Explicit whole-project import and recovery at project open are not interactive brush edits.
        allowed_full={'app.py':{'generate'},'location_workspace.py':{'create_exterior'},'project_explorer.py':{'remove'},'saved_projects_ui.py':{'copy_selected'},'gameplay_studio.py':{'import_content'}}
        allowed_sync={'app.py':{'leave_project','new','new_named_project','open_project','finish_project_open','close'}}
        root=ROOT
        for p in list(root.glob('*.py')) + list((root/'ftt').rglob('*.py')):
            if p.name.startswith('test_'):continue
            tree=ast.parse(p.read_text(encoding='utf-8-sig'))
            for fn in (n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))):
                for n in ast.walk(fn):
                    if not isinstance(n,ast.Call) or not isinstance(n.func,ast.Attribute):continue
                    if n.func.attr=='snapshot':self.assertIn(fn.name,allowed_full.get(p.name,set()),f'{p.name}:{n.lineno} unscoped history')
                    if n.func.attr=='autosave':self.assertIn(fn.name,allowed_sync.get(p.name,set()),f'{p.name}:{n.lineno} synchronous save')
    def test_chunked_encoder_exact_escaping(self):
        from narrative_persistence import background_encode
        from session import encode
        data={'payload':('a\\\né😀"'*100000),'key':{None:[1,2],True:(1,False),2.5:'value'}}
        self.assertEqual(background_encode(data),encode(data))
