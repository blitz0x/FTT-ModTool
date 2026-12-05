import unittest
from types import SimpleNamespace
from core import Entry
from ftt.construction.scatter_ui import catalog_entries
from test_world_toolbar import WorldToolbarTests

class ScatterStudioTests(unittest.TestCase):
    setUp=WorldToolbarTests.setUp
    def setup_props(self):
        a=self.app
        self.entries={101:Entry(101,'STAT','Rock01','Boulder','rock.nif'),102:Entry(102,'TREE','Tree01','Dead tree','tree.nif'),103:Entry(103,'STAT','Junk01','Junk','junk.nif'),104:Entry(104,'DOOR','Door01','Door','door.nif'),105:Entry(105,'STAT','XMarkerRock','','rock.nif')}
        a.game_master=SimpleNamespace(entries=self.entries)
        self.addCleanup(setattr,a,'game_master',None)
        return a
    def test_filters(self):
        a=self.setup_props()
        for cat,expected in [('Rocks & terrain',[101]),('Trees & plants',[102]),('Clutter & props',[103]),('All props',[101,102,103])]:
            self.assertEqual(sorted(e.id for e in catalog_entries(a.game_master,cat)),expected)
        self.assertEqual([e.id for e in catalog_entries(a.game_master,'All props','dead tree')],[102])
    def test_popup_transaction_and_shortcut(self):
        a=self.setup_props();a.tool_buttons['Scatter'].invoke();d=a.scatter_window;a.update();self.assertFalse(a.focus_view.brush.terrain_drawer.opened);self.assertEqual(a.tool.get(),'Select');self.assertTrue(d.apply_button.instate(['disabled']));d.catalog.selection_set('101');d.add();d.category.set('Trees & plants');d.catalog.selection_set('102');d.add();self.assertEqual(d.ids,[101,102]);self.assertEqual(a.scatter_ids,[]);d.close();self.assertEqual(a.scatter_ids,[])
        a.activate_tool_hotkey('Scatter');d=a.scatter_window;d.category.set('All props');d.catalog.selection_set(('101','102'));d.add();d.preset((5,12,128));d.vars['min_scale'].set('5');d.apply();self.assertTrue(d.winfo_exists());self.assertEqual(a.tool.get(),'Select');d.vars['min_scale'].set('.8');d.apply();self.assertEqual(a.scatter_ids,[101,102]);self.assertEqual(a.tool.get(),'Scatter');self.assertEqual(a.scatter_radius.get(),5);self.assertEqual(a.scatter_power.get(),12);self.assertNotEqual(a.brush.get(),'5');self.assertFalse(a.focus_view.brush.terrain_drawer.opened)

    def test_compact_layout(self):
        a=self.setup_props();d=a.scatter_dialog();d.geometry('860x620');a.update();self.assertTrue(d.apply_button.winfo_ismapped());self.assertGreater(d.catalog.winfo_height(),80);self.assertGreater(d.palette.winfo_height(),25);self.assertTrue(d.visual.winfo_ismapped());d.close()
