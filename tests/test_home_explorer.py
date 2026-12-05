import unittest
from unittest.mock import patch
from pathlib import Path
from test_location_workspace import IntegratedLocations
from multiworld import add,switch,connect
from test_door_network import door

class HomeExplorerTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_embedded_actions_and_layout(self):
        a=self.a;e=a.workflows.home_explorer
        self.assertIs(e.winfo_toplevel(),a);self.assertIsNone(getattr(a,'project_explorer_window',None))
        self.assertNotIn('Project Explorer',a.shell.workspace_buttons);self.assertNotIn('Project Explorer',a.shell.by_title)
        a.geometry('1100x650');a.update()
        self.assertEqual([e.tabs.tab(t,'text') for t in e.tabs.tabs()],['Contents','Globals','NPCs & Quests','Records (0)'])
        for name,buttons in [('Contents',(e.new_btn,e.remove_btn,e.open_btn)),]:
            e.select_tab(name);a.update()
            for b in buttons:
                self.assertTrue(b.winfo_ismapped());self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth());self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
        e.select_tab('Globals');a.update();b=e.body_reset['female'];e.body_scroll.reveal(type('Event',(),{'widget':b})());a.update();self.assertLessEqual(b.winfo_rooty()+b.winfo_height(),e.body_scroll.canvas.winfo_rooty()+e.body_scroll.canvas.winfo_height()+2)
        self.assertFalse(self.errors)
    def test_live_contents_and_navigation_no_disk_write(self):
        a=self.a;a.world=add(a.world,'Other','OtherExterior',1,relief=0);a.world.objects=[door(0,1000,1000)];a.world=switch(a.world,0);connect(a.world,a.game_master,(0,-1,0),(1,-1,0));a.sync();e=a.workflows.explorer('Contents');a.update()
        self.assertEqual(e.tree.get_children(),('0','0:0','0:1','1'));e.tree.selection_set('0:1');e.tree.item('0',open=False);e.refresh();self.assertEqual(e.tree.selection(),('0:1',));self.assertEqual(e.tree.parent('0:1'),'')
        a.project=Path(a.preferences_path).with_name('home.nvfw.json');self.assertTrue(a.autosave());self.assertFalse(a.recovery_changed())
        if a.auto_timer is not None:a.after_cancel(a.auto_timer);a.auto_timer=None
        with patch('app.atomic_text',side_effect=AssertionError('navigation must not write')):
            e.tree.selection_set('1');e.open();a.update();self.assertEqual(a.locations.active,(1,-1));self.assertEqual(a.workflows.active,'World Builder');travel=a.workflows.explorer('Connections');a.update();self.assertEqual(len(travel.link_tree.get_children()),1);self.assertIsNot(travel,e);self.assertFalse(a.recovery_changed());a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
        self.assertEqual(e.selected_tab(),'Contents');self.assertFalse(self.errors)
    def test_refresh_after_undo_and_project_change(self):
        a=self.a;e=a.workflows.explorer('Contents');a.update();a.snapshot('Rename');a.world.interiors[0]['name']='Renamed';a.finish_edit();e.refresh();self.assertEqual(e.tree.item('0:0','text'),'Renamed');a.undo_action();e.refresh();self.assertEqual(e.tree.item('0:0','text'),'Store')
        with patch.object(a,'confirm',return_value=True):self.assertTrue(a.new_named_project('New',a.preferences_path.parent))
        a.workflows.refresh();a.update();self.assertFalse(e.tree.exists('0'));self.assertFalse(any(k.startswith('npc:') for k in e.tree.get_children()));self.assertFalse(e.story_tree.get_children());self.assertFalse(self.errors)

    def test_combined_contents_actions(self):
        from test_project_characters import ProjectCharacterTests
        from ftt.projects.project_characters import capture,key
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        a=self.a;e=a.workflows.explorer('Contents');k=key(f.c);iid='npc:'+k
        a.world.project_characters[k]=capture(f.c);e.refresh();a.geometry('1100x650');a.update()
        self.assertTrue(e.tree.exists(iid));self.assertTrue(e.tree.exists('0:0'))
        self.assertEqual(e.tree.item(iid,'values')[0],'Character')
        e.tree.selection_set(iid);a.update();self.assertFalse(hasattr(e,'char_outfit_btn'));self.assertFalse(hasattr(e,'rebuild_btn'));self.assertFalse(hasattr(e,'character_actions'))
        for b in (e.new_btn,e.remove_btn,e.open_btn):
            self.assertTrue(b.winfo_ismapped());self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth());self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
        with patch.object(e,'edit_character') as edit:
            e.open_btn.invoke();edit.assert_called_once()
        e.tree.selection_set('0:0');a.update();self.assertFalse(e.remove_btn.instate(['disabled']))
        with patch.object(e,'open') as open_location:
            e.open_btn.invoke();open_location.assert_called_once()
        e.tree.selection_set(iid);a.update();a.world.interiors[0]['name']='Changed';e.refresh();self.assertEqual(e.tree.selection(),(iid,))
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_btn.invoke()
        a.update();self.assertNotIn(k,a.world.project_characters);self.assertFalse(e.tree.exists(iid));self.assertTrue(e.tree.exists('0:0'))
        a.undo_action();e.refresh();self.assertTrue(e.tree.exists(iid));self.assertFalse(self.errors)

    def test_project_maintenance_moved_to_file_menu(self):
        a=self.a;a.update()
        labels=['Save named checkpoint…','Recover saved session…','Compress project copy…','Share project…']
        menu=a.nametowidget(a.shell.menubar.entrycget(1 if a.shell.menubar.type(0)=='tearoff' else 0,'menu'))
        entries={menu.entrycget(i,'label'):i for i in range(menu.index('end')+1) if menu.type(i)=='command'}
        for label in labels:self.assertIn(label,entries)
        with patch('checkpoint_ui.create_checkpoint') as checkpoint,patch('storage_stats_ui.compress_copy') as compress,patch('storage_stats_ui.share_project') as share:
            for label in labels:menu.invoke(entries[label])
            self.assertEqual(checkpoint.call_args_list,[unittest.mock.call(a),unittest.mock.call(a,recovery=True)])
            compress.assert_called_once_with(a);share.assert_called_once_with(a)
        def texts(w):
            result=[]
            if 'text' in w.keys():result.append(w.cget('text'))
            for child in w.winfo_children():result.extend(texts(child))
            return result
        home=texts(a.workflows.panel)
        for label in labels+['Project safety','Inspect assets…']:self.assertNotIn(label,home)
        self.assertIn('Optimize…',home)
        a.startup_recovery_note='Recovery warning for test';a.workflows.refresh();a.update()
        self.assertTrue(a.workflows.recovery_notice.winfo_ismapped())
        a.startup_recovery_note='';a.workflows.refresh();a.update()
        self.assertFalse(a.workflows.recovery_notice.winfo_manager())
        self.assertFalse(self.errors)
