import unittest
from test_player_home import PlayerHome as Fixture
from workflow_wizards import open_task
from ftt.construction.housing_templates import copy_layout
from ftt.construction.player_home import transform

class HomeWizardPolish(unittest.TestCase):
    def setUp(self):
        f=Fixture();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.a=f.a
    def test_progress_and_revalidation(self):
        a=self.a;w=self.f.exterior();d=open_task(a,'home');a.update()
        self.assertEqual(d._step_states(),{1:'done',2:'current',3:'future',4:'future'})
        self.assertEqual(d.browse_house_btn.cget('style'),'Accent.TButton')
        d.house=a.game_master.entries[0x600];d.refresh();self.assertEqual(d.place_house_btn.cget('style'),'Accent.TButton')
        d.set_house(transform(0x600,dict(x=1000,y=1000,offset=0,angle=0),w));self.assertEqual(d._step_states()[3],'current')
        d.door=a.game_master.entries[0x102];d.set_door(transform(0x102,dict(x=1100,y=1000,offset=0,angle=0),w));self.assertEqual(d._step_states()[4],'current')
        d.set_layout(copy_layout(a.game_master,0x400));a.update();self.assertEqual(d.progress_text.get(),'4 of 4 required steps complete');self.assertIn('Test Cabin',d.layout_label.get());self.assertFalse(d.finish_btn.instate(['disabled']))
        d.name.set('');self.assertTrue(d.finish_btn.instate(['disabled']));self.assertIn('name',d.next_hint.get());d.name.set('My home')
        d.set_house(d.house_pose);self.assertEqual(d._step_states()[3],'current');self.assertEqual(d._step_states()[4],'future');self.assertTrue(d.finish_btn.instate(['disabled']));d.destroy()
    def test_optional_fields_and_preview_bindings(self):
        d=open_task(self.a,'home');self.a.update();self.assertFalse(d.marker_details.winfo_ismapped());self.assertNotIn(d.scroll.tag,d.visual.canvas.bindtags())
        d.fast_travel.set(True);self.a.update();self.assertTrue(d.marker_details.winfo_ismapped());d.marker_name.set('My marker');d.fast_travel.set(False);self.a.update();self.assertFalse(d.marker_details.winfo_ismapped());d.fast_travel.set(True);self.assertEqual(d.marker_name.get(),'My marker');d.destroy()
