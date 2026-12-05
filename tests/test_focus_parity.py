"""Shared focus mode must preserve canvas identity, project data and panel state."""
import time, unittest
from copy import deepcopy
from unittest.mock import patch
from interiors import new_cell
import test_original_workspace

class FocusParity(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def pump(self,a,seconds=.18):
        end=time.monotonic()+seconds
        while time.monotonic()<end:a.update();time.sleep(.01)
    def interior(self):
        a=self.app();a.geometry('1300x800');c=new_cell(a.world,'Focus test');a.world.interiors.append(c)
        self.assertTrue(a.locations.open((a.world.world_slot,c['slot'])));a.update();d=a.interior_window;a.focus_force();d.canvas.focus_force();a.update();return a,d,c
    def test_interior_focus_keyboard_and_restore(self):
        a,d,c=self.interior();f=d.focus_mode;canvas=d.canvas;pan=d.canvas.master.master
        roots=list(a.pack_slaves());panes=list(pan.panes());sashes=[pan.sashpos(i) for i in range(2)];d.right_tabs.select(1);d.inspector.tabs.select(1);d.tool.set('Move');a.update()
        before=deepcopy(a.world.__dict__);camera=deepcopy(d.camera.__dict__);size=(canvas.winfo_width(),canvas.winfo_height())
        canvas.event_generate('<F11>');self.pump(a);self.assertTrue(d.fullscreen);self.assertTrue(f.active);self.assertFalse(a.locations.bar.winfo_ismapped());self.assertEqual(list(pan.panes()),[str(f.center)]);self.assertIs(d.canvas,canvas);self.assertGreater(canvas.winfo_width(),size[0]);self.assertGreater(canvas.winfo_height(),size[1]);self.assertTrue(d.edit_flow.winfo_ismapped())
        canvas.event_generate('<F2>');self.pump(a);self.assertFalse(d.edit_flow.winfo_ismapped());canvas.event_generate('<F2>');self.pump(a);self.assertTrue(d.edit_flow.winfo_ismapped())
        dims=(canvas.winfo_width(),canvas.winfo_height());f.inspector_overlay.pinned.set(True);f.inspector_overlay.pin_changed();f.pinned.set(True);f.pin_changed();self.pump(a);self.assertTrue(f.left.winfo_ismapped());self.assertTrue(f.right.winfo_ismapped());self.assertEqual(dims,(canvas.winfo_width(),canvas.winfo_height()));self.assertEqual(f.progress,1)
        f.inspector_overlay.dismiss();f.dismiss();self.pump(a);self.assertFalse(f.left.winfo_ismapped());self.assertFalse(f.right.winfo_ismapped())
        canvas.event_generate('<Escape>');self.pump(a,.3);self.assertFalse(f.active);self.assertFalse(d.fullscreen);self.assertEqual(list(a.pack_slaves()),roots);self.assertEqual(list(pan.panes()),panes);self.assertEqual([pan.sashpos(i) for i in range(2)],sashes);self.assertEqual(d.right_tabs.index(d.right_tabs.select()),1);self.assertEqual(d.inspector.tabs.index(d.inspector.tabs.select()),1);self.assertEqual(d.tool.get(),'Move');self.assertEqual(camera,d.camera.__dict__);self.assertEqual(before,a.world.__dict__);self.assertFalse(self.errors)
    def test_switch_interior_while_focused(self):
        a,d,c=self.interior();f=d.focus_mode;f.enter();self.pump(a);f.reveal();self.assertTrue(a.locations.open((a.world.world_slot,-1)));self.pump(a);self.assertFalse(f.active);self.assertFalse(d.winfo_ismapped());self.assertTrue(a.canvas.winfo_ismapped());self.assertTrue(a.locations.bar.winfo_ismapped());self.assertIsNone(f.timer);self.assertIsNone(f.animation)
        self.assertTrue(a.locations.open((a.world.world_slot,c['slot'])));a.update();f.enter();self.pump(a);self.assertTrue(a.select_workflow('Home'));self.pump(a);self.assertFalse(d.fullscreen);self.assertFalse(d.winfo_ismapped());self.assertTrue(a.workflows.panel.winfo_ismapped());self.assertFalse(a.locations.bar.winfo_ismapped());self.assertFalse(self.errors)
    def test_left_hover_pin_on_all_location_types(self):
        a=self.app();a.geometry('1300x800');a.locations.open((a.world.world_slot,-1));a.update();f=a.focus_view
        for cid in (None,0x103,0x106):
            if cid is not None:
                a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();f=a.locations.original_editor.focus;canvas=a.locations.original_editor.scene.canvas
            else:canvas=a.canvas
            a.focus_force();canvas.focus_force();a.update();f.enter();self.pump(a);left=f.inspector_overlay;origin=(f.pan.winfo_rootx(),f.pan.winfo_rooty());edge=(origin[0]+2,origin[1]+f.pan.winfo_height()//2);away=(origin[0]+f.pan.winfo_width()//2,edge[1]);dims=(canvas.winfo_width(),canvas.winfo_height())
            with patch.object(f.pan,'winfo_pointerxy',return_value=edge):
                with patch.object(f,'busy',return_value=True):self.pump(a);self.assertFalse(left.open)
                self.pump(a);self.assertTrue(left.open);self.assertTrue(f.left.winfo_ismapped())
            left.pinned.set(True);left.pin_changed()
            with patch.object(f.pan,'winfo_pointerxy',return_value=away):self.pump(a,.55);self.assertTrue(left.open);left.pinned.set(False);left.pin_changed();self.pump(a,.65);self.assertFalse(left.open)
            self.assertEqual(dims,(canvas.winfo_width(),canvas.winfo_height()));f.exit();self.pump(a);self.assertIsNone(f.inspector_overlay)
        self.assertFalse(self.errors)
