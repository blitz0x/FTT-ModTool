"""All main toolbar controls remain available at compact and large widths."""
import time,unittest
import test_focus_view

class MainToolbarTests(unittest.TestCase):
    setUp=test_focus_view.FocusViewTests.setUp
    pump=test_focus_view.FocusViewTests.pump
    def test_toolbar_wrap_and_workspace_switch(self):
        a=self.a;s=a.shell
        for size in ('1100x650','1600x900','1100x650'):
            from window_size_fixture import set_size;set_size(a,size);self.pump(.15)
            for name in ('World Builder','Home','Characters','NPCs & Quests','World Builder'):
                a.select_workflow(name,remember=False);self.pump(.12)
                controls=[s.publish_button,s.problems_button]
                if name=='World Builder':controls.extend((s.fullscreen_button,s.world_export,s.game_data_button))
                for b in controls:
                    self.assertTrue(b.winfo_ismapped(),(size,name,b.cget('text')))
                    self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth(),(size,name,b.cget('text')))
                    hit=a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2)
                    self.assertIs(hit,b,(size,name,b.cget('text')))
        self.assertEqual(self.errors,[])
