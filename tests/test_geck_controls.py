import tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as E
from unittest.mock import patch
from app import App
from core import World
from preferences import read_settings, update_settings

class GeckTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'settings.json'
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(self.path)
        self.addCleanup(self.a.destroy);a=self.a;a.select_workflow('World Builder',remember=False);a.geck_enabled.set(True);a.geck_toggle();a.update();a.canvas.focus_force();a.update()
        a.world=World(size=1);a.world.objects=[dict(slot=0,base=1,x=2000,y=2000,angle=0,offset=10,scale=1.)];a.sync();a.update();a.locations.open((a.world.world_slot,-1));a.update();a.view.reset(a.world);a.selected=0;a.refresh_objects();a.redraw()
    def event(self,x=0,y=0,state=0,keysym=''):
        return E(x=x,y=y,state=state,keysym=keysym,widget=self.a.canvas)
    def test_all_icon_buttons_have_tooltips(self):
        a=self.a
        def walk(w):
            for child in w.winfo_children():
                if child.winfo_class() in ('TButton','TRadiobutton') and child.cget('image'):
                    self.assertTrue(child.tooltip_text)
                walk(child)
        walk(a);a.tooltips.schedule(a.tool_buttons['Move']);a.after_cancel(a.tooltips.timer);a.tooltips.show();self.assertTrue(a.tooltips.popup.winfo_exists());a.tooltips.hide();self.assertIsNone(a.tooltips.popup)
    def test_keys_camera_and_preferences(self):
        a=self.a;self.assertTrue(a.geck_active());a.geck_press(self.event(keysym='q'));self.assertTrue(a.grid_snap.get());a.geck_angle();self.assertTrue(a.angle_snap.get());a.geck_press(self.event(keysym='Shift_L'));a.geck_motion(self.event(20,20));yaw=a.view.camera.yaw;a.geck_motion(self.event(50,20));self.assertNotEqual(yaw,a.view.camera.yaw);a.geck_release(self.event(keysym='Shift_L'));a.geck_press(self.event(keysym='space'));a.geck_motion(self.event(20,20));x=a.view.camera.x;a.geck_motion(self.event(40,20));self.assertNotEqual(x,a.view.camera.x);a.geck_blur();self.assertFalse(a.geck_keys);a.geck_enabled.set(False);a.geck_toggle();self.assertFalse(read_settings(self.path)['geck_controls']);self.assertFalse(a.geck_active())
    def test_axis_move_rotate_scale_undo(self):
        a=self.a;a.geck_keys={'z'};cam=a.view.camera;p=a.selection_pivot();x,y,_=cam.project(*p);q=cam.project(p[0],p[1],p[2]+256);a.geck_begin(self.event(x,y),'move');a.geck_transform(self.event(q[0],q[1]));a.geck_finish();self.assertAlmostEqual(a.world.objects[0]['offset'],266);self.assertEqual(len(a.undo),1);a.undo_action();self.assertAlmostEqual(a.world.objects[0]['offset'],10);a.selected=0;a.geck_keys={'x'};a.geck_begin(self.event(100,100),'rotate');a.geck_transform(self.event(130,100));a.geck_finish();self.assertAlmostEqual(a.world.objects[0]['angle_x'],21);a.geck_keys={'s'};a.geck_begin(self.event(100,100),'move');a.geck_transform(self.event(130,100));a.geck_finish();self.assertGreater(a.world.objects[0]['scale'],1.)
    def test_typing_does_not_trigger_viewport_hotkeys(self):
        a=self.a;old=a.grid_snap.get();a.query.set('');a.query_entry=None
        def entries(w):
            for child in w.winfo_children():
                if child.winfo_class()=='TEntry':yield child
                yield from entries(child)
        entry=next(entries(a));entry.focus_force();a.update();entry.event_generate('<KeyPress-q>');a.update();self.assertEqual(old,a.grid_snap.get())
    def test_click_without_drag_no_history(self):
        a=self.a;a.geck_begin(self.event(100,100),'move');a.geck_transform(self.event(101,101));a.geck_finish();self.assertFalse(a.undo)
    def test_dispatch_and_compact_toolbar(self):
        a=self.a;a.geometry('1100x650');a.update();a.canvas.focus_force();a.update()
        a.canvas.event_generate('<KeyPress-q>');a.update();self.assertTrue(a.grid_snap.get());a.canvas.event_generate('<Control-KeyPress-q>');a.update();self.assertTrue(a.angle_snap.get())
        for button in a.undo_button.master.winfo_children():self.assertTrue(button.winfo_ismapped());self.assertGreater(button.winfo_width(),25)
        old_wire=a.wire.get();a.canvas.event_generate('<Shift-KeyPress-W>');a.update();self.assertEqual(a.wire.get(),old_wire);self.assertIn('w',a.camera_keys.keys);a.camera_keys.stop()
        a.canvas.event_generate('<KeyPress-f>');a.update();self.assertEqual(a.world.objects[0]['offset'],0)
        a.canvas.event_generate('<Shift-KeyPress-D>');a.update();self.assertEqual(a.selected,0);self.assertIn('d',a.camera_keys.keys);a.camera_keys.stop()

    def test_settings_choice_persists_and_classic_default(self):
        a=self.a
        a.setup_geck({});self.assertFalse(a.geck_active());self.assertEqual(a.controls_label.get(),'Classic')
        d=a.controls_settings();a.update()
        children=d.winfo_children()[0].winfo_children()
        geck=next(w for w in children if w.winfo_class()=='TRadiobutton' and w.cget('text')=='GECK controls');geck.invoke()
        buttons=children[-1];next(w for w in buttons.winfo_children() if w.cget('text')=='Apply').invoke();a.update()
        self.assertTrue(a.geck_active());self.assertTrue(read_settings(self.path)['geck_controls']);self.assertEqual(a.controls_label.get(),'GECK')
        a.setup_geck(read_settings(self.path));self.assertTrue(a.geck_active())
        d=a.controls_settings();a.update();children=d.winfo_children()[0].winfo_children();next(w for w in children if w.winfo_class()=='TRadiobutton' and w.cget('text')=='Classic controls').invoke();next(w for w in children[-1].winfo_children() if w.cget('text')=='Cancel').invoke();self.assertTrue(a.geck_active())
        a.geck_enabled.set(False);a.geck_toggle();a.geck_right(self.event(10,10));self.assertEqual(a.camera_drag[0],'orbit');a.geck_right_up(self.event());self.assertFalse(a.geck_active())
