import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from test_location_workspace import IntegratedLocations as _Fixture
from ftt.projects.project_navigator import NavigationHistory,open_window,history

class HistoryTests(unittest.TestCase):
    def test_scoped_preferences(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);a=SimpleNamespace(project=root/'A.ftt',preferences_path=root/'settings.json');h=NavigationHistory(a);r=('location',0,1);h.toggle(r);h.visit(r);h.visit(r)
            self.assertEqual(h.recent,[r]);self.assertEqual(NavigationHistory(a).favorites,[r]);a.project=root/'B.ftt';h.load();self.assertFalse(h.favorites);self.assertFalse(h.recent)
            h.toggle(('location',0,0));a.project=root/'A.ftt';h.load();self.assertEqual(h.favorites,[r]);h.toggle(r);self.assertEqual(NavigationHistory(a).favorites,[]);self.assertFalse(a.project.exists())
    def test_unnamed_reset(self):
        with TemporaryDirectory() as tmp:
            a=SimpleNamespace(project=None,preferences_path=Path(tmp)/'settings.json');h=NavigationHistory(a);h.toggle(('location',0,0));h.reset();self.assertFalse(h.favorites);self.assertFalse(a.preferences_path.exists())

class NavigatorTests(unittest.TestCase):
    setUp=_Fixture.setUp
    def select(self,w,route):
        iid=next(i for i,r in w.items.items() if r==route);w.tree.selection_set(iid);w.selection();return iid
    def test_navigate_favorites_recent_and_rename(self):
        a=self.a;win=a.shell.by_title['Project navigator'].callback();a.update();r=('location',0,1);self.select(win,r);win.toggle();win.scope.set('Favorites');self.assertEqual(list(win.items.values()),[r]);win.activate();a.update();self.assertEqual(a.locations.active,(0,1));self.assertTrue(win.winfo_exists());self.assertEqual(history(a).recent,[r]);a.select_workflow('Home');a.update();self.assertIs(open_window(a),win)
        a.world.interiors[1]['name']='New basement';a.sync();win.refresh();self.assertEqual(win.catalog[r].title,'New basement');self.assertEqual(win.selected(),r);win.scope.set('Recent');self.assertEqual(list(win.items.values()),[r]);win.destroy();a.update();self.assertFalse(self.errors)
    def test_removed_target_cannot_open(self):
        a=self.a;win=open_window(a);r=('location',0,1);self.select(win,r);a.world.interiors.pop();a.sync();win.activate();self.assertIn('no longer exists',a.status.get());self.assertNotIn(r,win.catalog);self.assertFalse(self.errors)
    def test_project_replacement_closes_window(self):
        a=self.a;win=open_window(a);self.select(win,('location',0,1));win.toggle()
        with patch.object(a,'confirm',return_value=True):self.assertTrue(a.new_named_project('Different',a.preferences_path.parent))
        a.update();self.assertFalse(win.winfo_exists());win=open_window(a);self.assertFalse(win.catalog);self.assertFalse(win.history.favorites);self.assertFalse(self.errors)
    def test_relationships_and_direct_open(self):
        a=self.a;from narrative import state,allocate
        s=a.world.narrative=state(a.world);n=allocate(s);q=allocate(s);t=allocate(s)
        s['npcs'][n]=dict(name='Store keeper',edid='StoreKeeper',base=0x777,clone=True,placement=dict(world=0,cell=0,x=0,y=0,z=0,angle=0))
        s['quests'][q]=dict(name='Shop quest',edid='ShopQuest',topics={t:dict(name='Hello',speaker=n,stage=None)},stages=[],objectives=[])
        from ftt.travel.door_network import connect
        connect(a.world,a.game_master,(-1,0),(0,0));a.sync();win=open_window(a);r=('location',0,0);self.select(win,r)
        self.assertIn(('narrative','npcs',n),win.related.values());self.assertIn(('location',0,-1),win.related.values());self.select(win,('narrative','npcs',n));self.assertIn(('narrative','quests',q),win.related.values());self.assertIn(('narrative','topics',q+':'+t),win.related.values());self.assertIn(('contents','npc:project:'+n),win.related.values());iid=next(i for i,r in win.related.items() if r==('location',0,0));win.links.selection_set(iid);win.activate_related();a.update();self.assertEqual(a.locations.active,(0,0));self.assertFalse(self.errors)
    def test_palette_history(self):
        a=self.a;p=a.shell.open_palette();p.scope.set('Project content');p.query.set('Basement');p.activate();a.update();self.assertIn(('location',0,1),history(a).recent);self.assertFalse(self.errors)
