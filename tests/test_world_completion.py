"""Final World Builder regression checks: independent live tab view state."""
import unittest
from copy import deepcopy
from interiors import new_cell
from test_original_workspace import Integration

class Completion(unittest.TestCase):
    setUp=Integration.setUp
    app=Integration.app
    def test_views_and_selection_survive_location_switches(self):
        a=self.app();w=a.locations
        room=new_cell(a.world,'Room');a.world.interiors.append(room)
        other=new_cell(a.world,'Other room');a.world.interiors.append(other)
        a.world.objects=[dict(slot=i,base=0x101,x=1000+i*50,y=1000,offset=0,scale=1,angle=0) for i in range(2)]
        a.sync();a.update()
        for cid in (0x103,0x106):self.assertTrue(a.set_original_area_included(cid,True))
        before=deepcopy(a.world.__dict__)
        w.open((0,-1));a.update();a.select_many((0,1),1);a.refresh_objects();a.tool.set('Move');a.show_door_markers.set(False);a.view.camera.yaw=22;a.view.camera.pitch=41;a.toggle_top_view()
        w.open((0,room['slot']));a.update();d=a.interior_window;d.wire.set(True);d.show_door_markers.set(False);d.plane.set('128');d.tool.set('Rotate');d.camera.yaw=17;d.camera.pitch=47;d.top()
        w.open((0,other['slot']));a.update();self.assertFalse(d.wire.get());self.assertNotEqual(d.camera.pitch,90)
        w.open((-1,0x103));a.update();s=w.original_editor.scene;s.wire.set(True);s.doors.set(False);s.plane.set('144');s.tool.set('Move');s.camera.yaw=19;s.camera.pitch=39;s.top()
        w.open((-1,0x106));a.update();s=w.original_editor.scene;s.light_preview.set(False);s.night.set(True);s.tool.set('Scale');s.camera.yaw=20;s.camera.pitch=46;s.top()
        w.open((0,-1));a.update();self.assertEqual(a.selected,1);self.assertEqual(a.selected_indices(),[0,1]);self.assertFalse(a.show_door_markers.get());self.assertEqual(a.tool.get(),'Move');self.assertEqual(a.view.camera.pitch,90);a.toggle_top_view();self.assertEqual((a.view.camera.yaw,a.view.camera.pitch),(22,41))
        w.open((0,room['slot']));a.update();self.assertTrue(d.wire.get());self.assertFalse(d.show_door_markers.get());self.assertEqual(d.plane.get(),'128');self.assertEqual(d.tool.get(),'Rotate');d.top();self.assertEqual((d.camera.yaw,d.camera.pitch),(17,47))
        w.open((-1,0x103));a.update();s=w.original_editor.scene;self.assertTrue(s.wire.get());self.assertFalse(s.doors.get());self.assertEqual(s.plane.get(),'144');self.assertEqual(s.tool.get(),'Move');s.top();self.assertEqual((s.camera.yaw,s.camera.pitch),(19,39))
        w.open((-1,0x106));a.update();s=w.original_editor.scene;self.assertFalse(s.light_preview.get());self.assertTrue(s.night.get());self.assertEqual(s.tool.get(),'Scale');s.top();self.assertEqual((s.camera.yaw,s.camera.pitch),(20,46))
        self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
    def test_placement_not_rearmed_by_tab(self):
        a=self.app();w=a.locations;c=new_cell(a.world,'Room');a.world.interiors.append(c);a.sync();w.open((0,-1));a.update();a.query.set('TestRock');a.assets.selection_set(0);a.place_mode();self.assertEqual(a.tool.get(),'Place');before=deepcopy(a.world.__dict__)
        w.open((0,c['slot']));a.update();w.open((0,-1));a.update();self.assertEqual(a.tool.get(),'Select');self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
    def test_original_panes_are_adjustable_and_survive_focus(self):
        import time
        from tkinter import ttk
        a=self.app();a.geometry('1500x850')
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();s=a.locations.original_editor.scene;pan=s.canvas.master.master
            self.assertIsInstance(pan,ttk.Panedwindow);self.assertEqual(len(pan.panes()),3)
            pan.sashpos(0,260);pan.sashpos(1,pan.winfo_width()-310);a.update();before=[pan.sashpos(i) for i in range(2)];panes=pan.panes()
            f=a.locations.original_editor.focus;f.enter();a.update();self.assertEqual(len(pan.panes()),1);f.exit()
            until=time.monotonic()+.3
            while time.monotonic()<until:a.update();time.sleep(.015)
            self.assertEqual(pan.panes(),panes);self.assertEqual([pan.sashpos(i) for i in range(2)],before)
        self.assertFalse(self.errors)
