import unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from hotkeys import TOOLS, ALL, tool_key, dispatch_tool, reference_text, shortcut_modified, alt_pressed
from core import World
from interiors import new_cell
import test_core

class HotkeyMapTests(unittest.TestCase):
    def test_unique_and_shared(self):
        self.assertEqual(len({b.key for b in TOOLS}),len(TOOLS))
        self.assertEqual(len({b.tool for b in TOOLS}),len(TOOLS))
        for mode in ALL:
            for key,name in zip('1234',('Select','Move','Rotate','Scale')):
                self.assertEqual(tool_key(E(keysym=key,state=0),mode),name)
        self.assertIsNone(tool_key(E(keysym='5',state=0),'preview'))
        self.assertIsNone(tool_key(E(keysym='6',state=0),'interior'))
        self.assertEqual(tool_key(E(keysym='KP_2',state=0),'interior'),'Move')
        with patch('hotkeys.WINDOWS',False):
            for mod in (1,4,8,0x20000):self.assertIsNone(tool_key(E(keysym='2',state=mod),'exterior'))
        actions=[];self.assertTrue(dispatch_tool(E(keysym='3',state=0),'preview',actions.append,True));self.assertFalse(actions)
        self.assertIn('F7',reference_text())

    def test_platform_modifier_masks(self):
        with patch('hotkeys.WINDOWS',True):
            for state in (0,8,2,32,42,0x40008):
                self.assertFalse(shortcut_modified(state));self.assertFalse(alt_pressed(state))
                for mode in ALL:self.assertEqual(tool_key(E(keysym='2',state=state),mode),'Move')
            for state in (9,12,0x20008,0x2000c):self.assertTrue(shortcut_modified(state))
            self.assertTrue(alt_pressed(0x20008))
            self.assertFalse(shortcut_modified(9,allow_shift=True))
        with patch('hotkeys.WINDOWS',False):
            self.assertFalse(shortcut_modified(16|2));self.assertTrue(alt_pressed(8))
            for state in (8,0x80,0x40,0x20000):self.assertTrue(shortcut_modified(state))

class HotkeyGUI(unittest.TestCase):
    def setUp(self):
        from app import App
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy);a.select_workflow('World Builder',remember=False);a.game_master=f.m;a.world=World(size=1);a.world.interiors.append(new_cell(a.world,'Room'));a.sync();a.update();a.locations.open((a.world.world_slot,-1));a.update()
        self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e)
    def key(self,canvas,key):
        canvas.focus_force();self.a.update();canvas.event_generate('<KeyPress-'+key+'>');canvas.event_generate('<KeyRelease-'+key+'>');self.a.update()
    def test_editor_tools_and_context(self):
        a=self.a
        for scheme in (False,True):
            a.geck_enabled.set(scheme)
            for key,name in zip('1234',('Select','Move','Rotate','Scale')):
                self.key(a.canvas,key);self.assertEqual(a.tool.get(),name)
            a.pending=self.f.m.entries[0x101];self.key(a.canvas,'5');self.assertEqual(a.tool.get(),'Place')
            self.key(a.canvas,'6');self.assertEqual(a.tool.get(),'Raise')
            self.key(a.canvas,'F7');self.assertEqual(a.tool.get(),'Paint');self.assertEqual(a.right_tabs.select(),str(a.paint_panel))
        d=a.open_interiors();self.a.update()
        for scheme in (False,True):
            a.geck_enabled.set(scheme)
            for key,name in zip('1234',('Select','Move','Rotate','Scale')):
                self.key(d.canvas,key);self.assertEqual(d.tool.get(),name)
            d.asset=self.f.m.entries[0x101];self.key(d.canvas,'5');self.assertEqual(d.tool.get(),'Place')
            self.key(d.canvas,'6');self.assertEqual(d.tool.get(),'Place')
            self.key(d.canvas,'F6');self.assertEqual(d.tool.get(),'Arrival')
            old=d.grid_snap.get();self.key(d.canvas,'q');self.assertNotEqual(d.grid_snap.get(),old)
        d.close();self.assertFalse(self.errors)
    def test_typing_tooltips_and_drag(self):
        a=self.a;a.tool.set('Select');a.stroke=True
        a.geck_press(E(keysym='2',state=0,widget=a.canvas));self.assertEqual(a.tool.get(),'Select');a.stroke=False
        self.assertIn('Shortcut: 2',a.tool_buttons['Move'].tooltip_text)
        d=a.open_interiors();a.update();self.assertIn('Shortcut: 2',d.tool_buttons['Move'].tooltip_text)
        d.search_entry.focus_force();a.update();d.search_entry.event_generate('<KeyPress-2>');a.update();self.assertEqual(d.tool.get(),'Select')
        d.close();self.assertFalse(self.errors)

    def test_windows_numlock_scene_dispatch(self):
        a=self.a
        with patch('hotkeys.WINDOWS',True):
            self.exercise_windows_keys(a,a.view.camera,a.geck_press,a.geck_release)
            d=a.open_interiors();a.update()
            self.exercise_windows_keys(d,d.camera,d.key_down,d.key_up)
            d.close()
        self.assertFalse(self.errors)
    def exercise_windows_keys(self,owner,cam,press,release):
        owner.canvas.focus_force();self.a.update()
        for scheme in (False,True):
            self.a.geck_enabled.set(scheme)
            for key,name in zip('1234',('Select','Move','Rotate','Scale')):
                press(E(keysym=key,state=8,widget=owner.canvas));self.assertEqual(owner.tool.get(),name)
            owner.tool.set('Select');before=(cam.yaw,cam.pitch)
            e=E(keysym='t',state=8,widget=owner.canvas)
            press(e);self.assertEqual(cam.pitch,90);release(e);press(e);release(e);self.assertEqual((cam.yaw,cam.pitch),before)
            for key in ('w','a','s','d','Up'):
                e=E(keysym=key,state=8|(0x40000 if key=='Up' else 0),widget=owner.canvas)
                press(e);self.assertIn(key.lower(),owner.camera_keys.keys);release(e);self.a.update();self.assertFalse(owner.camera_keys.keys)
            old=owner.grid_snap.get();press(E(keysym='q',state=8,widget=owner.canvas));self.assertNotEqual(owner.grid_snap.get(),old)
            press(E(keysym='2',state=0x20008,widget=owner.canvas));self.assertEqual(owner.tool.get(),'Select')
            if scheme:
                e=E(keysym='space',state=8,widget=owner.canvas);press(e)
                self.assertIn('space',owner.geck_keys if owner is self.a else owner.held);release(e)
    def test_viewport_focus_return_without_stealing_text(self):
        a=self.a;d=a.open_interiors();a.update()
        d.tool_buttons['Move'].focus_force();a.update();d.canvas.event_generate('<Enter>');a.update();self.assertEqual(d.focus_get(),d.canvas)
        d.search_entry.focus_force();a.update();d.canvas.event_generate('<Enter>');a.update();self.assertEqual(d.focus_get(),d.search_entry)
        d.close();self.assertFalse(self.errors)

if __name__=='__main__':unittest.main()
