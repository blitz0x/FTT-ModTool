import unittest
from unittest.mock import patch
from core import World
from interiors import new_cell
from ftt.travel.door_network import connect,arrival
from test_door_network import door
import test_core

class TravelLayoutTests(unittest.TestCase):
    def test_controls_fit_and_elevation_matches_export(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy)
        w=World(size=2,objects=[door(0)]);c=new_cell(w,'House');c['objects']=[door(0,4000,4000)];w.interiors.append(c)
        connect(w,f.m,(-1,0),(0,0));a.world=w;a.game_master=f.m;a.sync()
        # Exercise a reduced window with enlarged fonts, approximating high-DPI layout.
        a.tk.call('tk','scaling',2.0)
        n=a.open_door_network((-1,0));a.geometry('1100x800');a.update()
        self.assertEqual(n.link_btn.cget('text'),'Save changes')
        self.assertEqual(n.preview_pose(0),arrival(w,(-1,0),160))
        for expanded in (False,True):
            if expanded:n.toggle_advanced();a.update()
            for button in (n.link_btn,n.advanced_btn,n.close_btn):
                self.assertTrue(button.winfo_ismapped(),button.cget('text'))
                self.assertGreaterEqual(button.winfo_height(),button.winfo_reqheight(),button.cget('text'))
                self.assertGreaterEqual(button.winfo_width(),button.winfo_reqwidth(),button.cget('text'))
                self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),n.winfo_rooty()+n.winfo_height())
            for preview in n.previews:
                self.assertGreaterEqual(preview.view.canvas.winfo_height(),60)
        n.advanced_dialog.destroy();a.geometry('1100x650');a.update();a.update_idletasks();a.update()
        for preview in n.previews:self.assertGreaterEqual(preview.view.canvas.winfo_height(),60)
        n.close()
