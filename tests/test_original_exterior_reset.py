import unittest
from copy import deepcopy
from unittest.mock import patch
from core import World, export
from original_locations import modified, include
from ftt.projects.project_content_removal import original_exterior_reset
from ftt.travel.map_markers import put
from test_original_scenery import place
import test_narrative
import test_location_workspace
from multiworld import add, switch, worlds

class ResetData(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def test_clean_reset_and_export(self):
        w=World(size=1);include(w,self.m,0x103);baseline=self.root/'baseline.esm';export(w,self.m,baseline)
        k=place(w,self.m,0x106);w.export_exclusions=['original:mojave:0:0']
        before=deepcopy(w.__dict__);v,notes=original_exterior_reset(w,self.m,0x106)
        self.assertEqual(w.__dict__,before);self.assertNotIn('262',v.original_areas);self.assertIn('259',v.original_areas);self.assertFalse(v.export_exclusions)
        self.assertIn('placed objects',' '.join(notes));dest=self.root/'reset.esm';export(v,self.m,dest);self.assertEqual(dest.read_bytes(),baseline.read_bytes());self.assertEqual(w.original_areas['262']['objects'][k]['base'],0x101)
    def test_dependencies_preserve_content(self):
        w=self.w;w.narrative['npcs'][self.n]['placement']=dict(world=-1,cell=0x106,grid=[0,0],x=100,y=200,z=0,angle=90)
        k=place(w,self.m,0x106,base=0x102,x=1000,y=1000);w.original_areas['262']['objects'][k].update(angle=0.,angle_x=0.,angle_y=0.)
        put(w,0,0x106,'My home',dict(x=1000,y=1000,z=0,angle=0))
        w=add(w,'Other','Other',1,relief=0);from interiors import new_cell
        from test_door_network import door
        c=new_cell(w,'Home');c['objects']=[door(0,4000,4000)];c['objects'][0]['original_home_link']=dict(cell=0x106,object=k,reverse=False);w.interiors.append(c)
        w.route=dict(kind='mojave',cell=0x106,door=0x102,x=1000,y=1000,z=0,angle=0)
        w=switch(w,0);w.export_exclusions=['home:1:0:0','gate:1:0'];w.validate()
        v,notes=original_exterior_reset(w,self.m,0x106);text=' '.join(notes)
        for x in ('Merchant','My home','Home','Other'):self.assertIn(x,text)
        self.assertNotIn('placement',v.narrative['npcs'][self.n]);self.assertEqual(v.narrative['quests'],w.narrative['quests']);self.assertFalse(v.map_markers['items']);self.assertIsNone(worlds(v)[1].route);self.assertNotIn('original_home_link',worlds(v)[1].interiors[0]['objects'][0]);self.assertFalse(v.export_exclusions);self.assertFalse(modified(v,self.m));v.validate()
    def test_interior_not_reset(self):
        include(self.w,self.m,0x103)
        with self.assertRaises(ValueError):original_exterior_reset(self.w,self.m,0x103)

class ResetUI(unittest.TestCase):
    setUp=test_location_workspace.IntegratedLocations.setUp
    def test_remove_cancel_undo_redo(self):
        a=self.a;key=place(a.world,a.game_master,0x106);a.sync();a.select_workflow('Home');a.update();e=a.workflows.explorer('Contents');iid='original:mojave:0:0';e.refresh();e.tree.selection_set(iid);a.update();self.assertFalse(e.remove_btn.instate(['disabled']))
        before=deepcopy(a.world.original_areas)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=False):e.remove_btn.invoke()
        self.assertEqual(before,a.world.original_areas)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True) as confirm,patch('ftt.projects.project_explorer.messagebox.showerror',side_effect=AssertionError('reset failed')):e.remove_btn.invoke()
        self.assertIn('placed objects',confirm.call_args.args[1]);a.update();self.assertFalse(e.tree.exists(iid));self.assertNotIn('262',a.world.original_areas)
        a.undo_action();a.update();self.assertEqual(a.world.original_areas,before);self.assertTrue(e.tree.exists(iid));a.redo_action();a.update();self.assertFalse(e.tree.exists(iid));self.assertFalse(self.errors)
