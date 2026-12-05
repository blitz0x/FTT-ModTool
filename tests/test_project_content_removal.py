import unittest
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from multiworld import add,switch,worlds,connect
from ftt.travel.door_network import connect as local_connect
from test_door_network import door
from interiors import new_cell
from ftt.projects.project_content_removal import remove_location
from export_selection import plan

class RemovalTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def remove(self,iid):
        a=self.a;e=a.workflows.explorer('Contents');a.update();e.tree.selection_set(iid);a.update();self.assertFalse(e.remove_btn.instate(['disabled']))
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True),patch('ftt.projects.project_explorer.messagebox.showerror',side_effect=AssertionError('Remove failed')):e.remove_btn.invoke()
        a.update();self.assertFalse(e.tree.exists(iid));self.assertFalse(self.errors)
    def test_remove_interior_and_undo(self):
        a=self.a;local_connect(a.world,a.game_master,(-1,0),(0,0));a.sync();self.remove('0:0');self.assertEqual([c['slot'] for c in a.world.interiors],[1]);self.assertFalse(a.world.door_links)
        a.undo_action();a.update();self.assertEqual(len(a.world.interiors),2);self.assertEqual(len(a.world.door_links),1);a.redo_action();self.assertEqual(len(a.world.interiors),1)
    def test_remove_primary_keeps_project(self):
        a=self.a;old=a.world.edid;local_connect(a.world,a.game_master,(-1,0),(0,0));a.sync();self.remove('0');self.assertTrue(a.world.draft_anchor);self.assertEqual(a.world.edid,old);self.assertEqual(len(a.world.interiors),2);self.assertFalse(a.world.objects);self.assertFalse(a.world.door_links);self.assertIn('location:0',a.world.export_exclusions)
        filtered,warn,err=plan(a.world,a.game_master);self.assertFalse(err);self.assertEqual(len(filtered.interiors),2);a.undo_action();self.assertFalse(a.world.draft_anchor);self.assertTrue(a.world.objects)
    def test_remote_interior_and_exterior(self):
        a=self.a;a.world=add(a.world,'Other','OtherExterior',2,relief=0);a.world.objects=[door(0,1000,1000)];c=new_cell(a.world,'Other room');c['objects']=[door(0,4000,4000)];a.world.interiors=[c];a.world=switch(a.world,0);connect(a.world,a.game_master,(0,0,0),(1,0,0));a.sync();self.remove('1:0');self.assertFalse(worlds(a.world)[1].interiors);self.assertFalse(a.world.cross_links);a.undo_action();a.sync();self.remove('1');self.assertTrue(worlds(a.world)[1].draft_anchor);self.assertEqual(len(worlds(a.world)[1].interiors),1);self.assertEqual(len(a.world.cross_links),1);self.assertFalse(plan(a.world,a.game_master)[2])
    def test_cancel(self):
        a=self.a;e=a.workflows.explorer('Contents');e.tree.selection_set('0:0');a.update();before=len(a.undo)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=False):e.remove_btn.invoke()
        self.assertEqual(len(a.undo),before);self.assertEqual(len(a.world.interiors),2)
    def test_npc_dependency_and_remove(self):
        from narrative import state,allocate
        a=self.a;s=a.world.narrative=state(a.world);n=allocate(s);q=allocate(s);t=allocate(s)
        s['npcs'][n]=dict(edid='MyNpc',name='Resident',base=0x777,clone=True,placement=dict(world=0,cell=0,x=4000,y=4000,z=8,angle=90))
        s['quests'][q]=dict(edid='MyQuest',name='A quest',priority=50,start=True,stages=[],objectives=[],topics={t:dict(edid='MyTopic',name='Hello',speaker=n,response='Hi',stage=None,goodbye=False,once=False)})
        a.sync();e=a.workflows.explorer('Contents');a.update();iid='npc:project:'+n;e.tree.selection_set(iid);a.update();self.assertFalse(e.remove_btn.instate(['disabled']))
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True),patch('ftt.projects.project_explorer.messagebox.showerror') as err:e.remove_btn.invoke();err.assert_called_once()
        self.assertIn(n,a.world.narrative['npcs'])
        with self.assertRaisesRegex(ValueError,'Resident'):remove_location(a.world,0,0)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True),patch('ftt.projects.project_explorer.messagebox.showerror',side_effect=AssertionError('Remove failed')):
            e.select_tab('NPCs & Quests');e.story_tree.selection_set('quests:'+q);a.update();self.assertFalse(e.story_remove.instate(['disabled']));e.story_remove.invoke();e.select_tab('Contents');e.tree.selection_set(iid);a.update();e.remove_btn.invoke()
        a.update();self.assertNotIn(n,a.world.narrative['npcs']);self.assertFalse(e.tree.exists(iid));a.undo_action();self.assertIn(n,a.world.narrative['npcs']);self.assertFalse(self.errors)
    def test_native_export_after_removal(self):
        from core import export_archive,walk
        from zipfile import ZipFile
        a=self.a;a.world=add(a.world,'Other','OtherExterior',1,relief=0);c=new_cell(a.world,'Remote room');a.world.interiors.append(c);a.world=switch(a.world,0)
        candidate=remove_location(remove_location(a.world,0),1)
        path=a.preferences_path.parent/'removed.zip';report=export_archive(candidate,a.game_master,path)
        with ZipFile(path) as z:records=list(walk(z.read(report['plugin'])))
        self.assertFalse(any(r.typ in ('WRLD','LAND') for r in records));self.assertEqual(sum(r.typ=='CELL' for r in records),3)
