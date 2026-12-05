import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from test_location_browser_map import LocationBrowserMap
from reference_picker import ReferencePicker
from mojave_map_ui import MojaveMapPanel

class ReferencePickerTests(unittest.TestCase):
    setUp=LocationBrowserMap.setUp
    app=LocationBrowserMap.app

    def test_map_search_filters_and_read_only_selection(self):
        a=self.app();before=deepcopy(a.world.__dict__);loaded=[]
        dock=SimpleNamespace(app=a,source=None,load=lambda key:loaded.append(key) or True)
        # The real dock is a Tk parent, so attach the minimal contract to a frame.
        import tkinter as tk
        parent=tk.Frame(a);parent.app=dock.app;parent.source=dock.source;parent.load=dock.load
        p=ReferencePicker(parent);a.update();self.assertIsInstance(p.map,MojaveMapPanel)
        self.assertIn((-1,0x111),p.rows);self.assertNotIn((-1,0x106),p.rows);self.assertIn((0,-1),p.rows)
        p.query.set('trading post');a.update();self.assertEqual(p.rows,[(-1,0x111)])
        p.listing.selection_set(0);p.selection_changed();self.assertEqual(p.map.selected,(-1,0))
        p.map.select((0,0),notify=True);a.update();self.assertEqual(p.selected(),(-1,0x106));self.assertEqual(p.map.selected,(0,0));self.assertEqual(p.query.get(),'')
        p.filter.set('All exterior cells');a.update();self.assertEqual(set(p.rows),{(-1,0x106),(-1,0x111)})
        p.filter.set('Project scenes');a.update();self.assertEqual(p.rows,[(0,-1)]);self.assertIsNone(p.map.selected)
        p.map.select((-1,0),notify=True);a.update();self.assertEqual(p.selected(),(-1,0x111))
        p.use();self.assertEqual(loaded,[(-1,0x111)]);self.assertFalse(p.winfo_exists());self.assertEqual(before,a.world.__dict__)

    def test_real_dock_picker_reopen(self):
        a=self.app();a.select_workflow('World Builder');a.update();a.locations.open_reference();a.update();d=a.locations.reference;p=d.picker
        self.assertIsInstance(p,ReferencePicker);p.map.select((-1,0),notify=True)
        with patch.object(d,'load',return_value=True) as load:p.use()
        load.assert_called_once_with((-1,0x111));d.choose();a.update();self.assertTrue(d.picker.winfo_exists());a.locations.close_reference();self.assertFalse(d.picker.winfo_exists())
