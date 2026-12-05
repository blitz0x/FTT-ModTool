import unittest
from test_location_workspace import IntegratedLocations as _IntegratedLocations
from workspace_navigation import targets,issue_route
from multiworld import add

class NavigationTests(unittest.TestCase):
    setUp=_IntegratedLocations.setUp
    def test_search_location(self):
        a=self.a;a.world=add(a.world,'Another exterior','Another',1,relief=0);a.sync();a.update()
        found=next(t for t in targets(a) if t.title=='Basement');self.assertEqual(found.route,('location',0,1))
        p=a.shell.open_palette();p.scope.set('Project content');p.query.set('basement interior');self.assertEqual(len(p.matches),1)
        p.activate();a.update();self.assertEqual(a.locations.active,(0,1));self.assertFalse(self.errors)
    def test_stale_target_rejected(self):
        a=self.a;p=a.shell.open_palette();p.query.set('Basement');self.assertEqual(len(p.matches),1)
        a.world.interiors.pop();a.sync();p.activate();self.assertIn('no longer exists',a.status.get());self.assertFalse(self.errors)
    def test_problems_survives_workspace_change_and_detects_edits(self):
        a=self.a;win=a.shell.by_title['Project problems'].callback();a.update();self.assertTrue(win.is_current());a.select_workflow('NPCs & Quests');a.update();self.assertTrue(win.winfo_exists());self.assertIs(win,a.workflows.narrative_panel.readiness());a.select_workflow('World Builder');a.update();self.assertTrue(win.is_current())
        a.world.interiors[0]['name']='Renamed';self.assertFalse(win.is_current());win.refresh();self.assertTrue(win.is_current());self.assertFalse(self.errors)
    def test_issue_routes(self):
        self.assertEqual(issue_route(dict(kind='location',key=[-1,5])),('location',-1,5))
        self.assertEqual(issue_route(dict(area='Game data',name='Masters')),('setup',))
        self.assertEqual(issue_route(dict(kind='npcs',key='7')),('narrative','npcs','7'))
        self.assertIsNone(issue_route({}))

    def test_typed_picker_search_and_source_priority(self):
        from ftt.projects.project_record_ui import ProjectPicker
        a=self.a;p=ProjectPicker(a,[(('game','game:test'),'Dirt','LTEX','game'),(('project',5),'Dirt improved','LTEX','new')],5)
        self.assertEqual(p.tree.get_children(),('none','5','game:test'));self.assertEqual(p.tree.set('5','source'),'Project')
        p.query.set('game dirt');a.update();self.assertEqual(p.value,5);self.assertIn('hidden by search',p.hint.get())
        p.tree.selection_set('game:test');a.update();self.assertEqual(p.value,'game:test');p.destroy()
