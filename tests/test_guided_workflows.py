import os,unittest
from unittest.mock import patch
from test_core import Tests as Fixture
from workflow_wizards import open_task,TASKS
from guided_workflows import choices,steps_for,scope

class GuidedTests(unittest.TestCase):
    def setUp(self):
        from app import App
        f=Fixture();f.setUp();self.addCleanup(f.tearDown);self.f=f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.game_master=f.m;self.a.sync();self.a.update();self.assertTrue(self.a.new_named_project('Guided',f.root))
    def test_direct_actions_and_optional_tutorial(self):
        from guided_workflows import GuideWindow
        from ftt.narrative.quest_studio_ui import QuestGallery
        a=self.a;self.assertEqual(len(TASKS),10)
        for key in ('npc','merchant','companion','home','interior','exterior'):
            w=open_task(a,key);self.assertIs(w,open_task(a,key));self.assertEqual(w.creation_task,key);self.assertNotIsInstance(w,GuideWindow);w.destroy()
        w=open_task(a,'quest');self.assertIsInstance(w,QuestGallery);w.destroy()
        for key in ('appearance','gameplay','item'):
            with patch('workflow_wizards.launch_task',return_value=True) as launch:
                self.assertTrue(open_task(a,key));launch.assert_called_once_with(a,key)
        self.assertIsNone(getattr(a,'task_tutorial',None));self.assertTrue(a.world.draft_anchor);self.assertFalse(a.locations.labels())
        g=open_task(a,'quest',tutorial=True);a.update();self.assertIsInstance(g,GuideWindow);self.assertIsInstance(g.creation_editor,QuestGallery);self.assertIs(g,open_task(a,'quest',tutorial=True));self.assertFalse(hasattr(g,'tree'));self.assertIsNone(g.route);self.assertTrue(g.next.instate(['disabled']));self.assertEqual(g.heading.get(),'Choose a quest template');g.creation_editor.destroy();g.refresh(force=True);self.assertIsNone(g.route);self.assertIsNone(g.pending);self.assertEqual(g.page,0)
    def test_create_interior_resume_and_deleted(self):
        a=self.a;w=open_task(a,'interior',tutorial=True);d=w.creation_editor;d.blank.set(True);d.toggle_blank();d.name.set('Starter room');d.submit();a.update();w.refresh(force=True)
        self.assertEqual(w.route,('location',0,0));self.assertEqual(w.page,1);self.assertIn('0 placed objects',w.observed.get());self.assertTrue(a.world.draft_anchor);w.confirm_step();w.destroy();w=open_task(a,'interior',tutorial=True);self.assertEqual(w.route,('location',0,0));self.assertEqual(w.steps[w.page].action,'travel')
        with patch.object(a,'open_door_network') as travel:w.start();travel.assert_called_once_with(use_selection=False)
        w.go(len(w.steps)-1)
        with patch.object(a,'playtest_dialog') as test:w.start();test.assert_called_once_with()
        a.world.interiors.clear();w.refresh(force=True);self.assertIsNone(w.route);self.assertIn('No saved content',w.observed.get());w.go(1);self.assertTrue(w.primary.instate(['disabled']))
    def test_scope_switch_and_no_implicit_exterior(self):
        a=self.a;self.assertTrue(a.locations.create_interior('One'));w=open_task(a,'interior',tutorial=True);w.creation_editor.destroy();w.refresh(force=True);self.assertIsNone(w.route);self.assertIsNone(w.pending);w.chosen.set(next(iter(w.mapping)));w.choose();self.assertIsNotNone(w.route);w.go(2);before=scope(a);self.assertTrue(a.save());self.assertTrue(self.replace_project(a));self.assertNotEqual(before,scope(a));self.assertFalse(w.winfo_exists());w=open_task(a,'interior',tutorial=True);self.assertIsNone(w.route);self.assertEqual(w.page,0)
    def test_quest_wizard_live_progress_and_save(self):
        import test_npc_design
        f=test_npc_design.NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);a=self.a;a.game_master=f.m;a.sync();npc=open_task(a,'npc');npc.vars['origin'].set('Generic race / gender');npc.update_npc_origin();npc.vars['gender'].set('Female');npc.update_npc_origin();npc.vars['name'].set('Contact');npc.save();a.update()
        g=open_task(a,'quest',tutorial=True);w=g.creation_editor.launch();w.fields['name'].set('Tutorial quest');w.next_page();g.render();self.assertEqual(g.heading.get(),'Quest wizard · 2/5');self.assertIsNone(g.route);self.assertTrue(g.next.instate(['disabled']))
        w.save(open_graph=False);a.update();g.refresh(force=True);self.assertIsNotNone(g.route);self.assertEqual(g.steps[g.page].action,'dialogue');self.assertIn('objectives',g.observed.get());g.confirm_step();self.assertEqual(g.steps[g.page].action,'save');self.assertTrue(g.next.instate(['disabled']));self.assertTrue(a.save());g.refresh(force=True);self.assertEqual(g.steps[g.page].action,'check');g.confirm_step();self.assertEqual(g.steps[g.page].action,'test')
    def test_tutorial_stays_open_when_another_creation_action_runs(self):
        a=self.a;g=open_task(a,'quest',tutorial=True);g.creation_editor.destroy();npc=open_task(a,'npc');self.assertTrue(g.winfo_exists());npc.destroy();self.assertTrue(g.winfo_exists())
    def replace_project(self,a):
        with patch.object(a,'confirm',return_value=True):return a.new_named_project('Second',self.f.root)
    def test_merchant_role_and_cancel(self):
        a=self.a;d=open_task(a,'merchant');self.assertTrue(d.roles_panel.enabled.get());d.destroy();self.assertFalse(choices(a,'merchant'));self.assertTrue(a.world.draft_anchor)
    def test_merchant_creation_saved_and_role_reopen(self):
        import test_npc_design
        f=test_npc_design.NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);a=self.a;a.game_master=f.m;a.sync();d=open_task(a,'merchant');d.vars['gender'].set('Female');d.update_npc_origin();d.vars['name'].set('Shopkeeper');d.roles_panel.rows=[dict(item=0x920,count=1)];d.save();a.update();rows=choices(a,'merchant');self.assertEqual(len(rows),1);route=next(iter(rows));d=a.workflows.narrative_panel.edit('npcs',route[2]);self.assertTrue(d.roles_panel.enabled.get());self.assertEqual(d.roles_panel.rows,[dict(item=0x920,count=1)]);d.destroy()
    def test_guide_cancelled_create_and_existing_selection(self):
        a=self.a;self.assertTrue(a.locations.create_interior('Old room'));w=open_task(a,'interior',tutorial=True);self.assertIsNone(w.route);d=w.creation_editor;d.destroy();w.refresh(force=True);self.assertIsNone(w.route);self.assertIsNone(w.pending);w.chosen.set(next(iter(w.mapping)));w.choose();self.assertEqual(w.route,('location',0,0));w.go(1);self.assertTrue(w.start());self.assertEqual(a.locations.active,(0,0))

if __name__=='__main__':unittest.main()

