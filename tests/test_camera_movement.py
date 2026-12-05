import math
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from camera_movement import translate, speed_percent, Motion, direction, boost_value, smoothing_value
from viewport import Camera
from core import World
from interiors import new_cell
import test_core

class MovementMath(unittest.TestCase):
    def test_direction_yaw_and_top(self):
        c=Camera(x=2048,y=2048,z=50,extent=4096,width=800,height=600,yaw=90)
        self.assertTrue(translate(c,{'w'},.1));self.assertLess(c.x,2048);self.assertAlmostEqual(c.y,2048);self.assertEqual(c.z,50)
        c.toggle_top();x,y=c.x,c.y;translate(c,{'d'},.1);self.assertGreater(c.x,x);self.assertEqual(c.y,y)
    def test_diagonal_zoom_and_alias(self):
        def distance(keys,zoom):
            c=Camera(x=2048,y=2048,extent=4096,width=800,height=600,zoom=zoom)
            translate(c,keys,.1);return math.hypot(c.x-2048,c.y-2048)
        self.assertAlmostEqual(distance({'w','d'},1),distance({'w'},1))
        self.assertAlmostEqual(distance({'w','up'},1),distance({'w'},1))
        self.assertAlmostEqual(distance({'w'},2),distance({'w'},1)/2)
        self.assertEqual(distance({'w','s'},1),0)

    def test_motion_smoothing_and_vertical(self):
        for tau in (0,.065,.12):
            def run(dt,count):
                m=Motion();total=0
                for _ in range(count):total+=m.advance((320,0,0),dt,tau)[0]
                return total,m
            a,m=run(.01,100);b,_=run(.05,20);self.assertAlmostEqual(a,b,places=8)
            self.assertLessEqual(a,320.00001)
            coast=sum(m.advance((0,0,0),.02,tau)[0] for _ in range(20))
            self.assertLess(coast,12);self.assertFalse(m.moving)
        c=Camera(x=100,y=100,z=0,extent=4096,width=800,height=600,exaggeration=2)
        self.assertTrue(translate(c,{'prior'},.1));self.assertGreater(c.z,0);self.assertEqual((c.x,c.y),(100,100))
        self.assertAlmostEqual(sum(v*v for v in direction({'w','d','prior'})),1)
        self.assertEqual(boost_value('bad'),3);self.assertEqual(boost_value(100),8);self.assertEqual(smoothing_value(None),'Normal')

    def test_speed_preference_validation(self):
        for raw,expected in [(None,100),('bad',100),(float('nan'),100),(-20,5),(10000,500),(102,100),(103,105)]:
            self.assertEqual(speed_percent(raw),expected)

class MovementUI(unittest.TestCase):
    def setUp(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy);a.select_workflow('World Builder',remember=False);a.game_master=f.m;a.world=World(size=1);a.world.interiors.append(new_cell(a.world,'Room'));a.sync();a.update();a.locations.open((a.world.world_slot,-1));a.update();self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e)
    def step(self,owner):
        m=owner.camera_keys
        if m.timer is not None:m.canvas.after_cancel(m.timer)
        m.last=time.monotonic()-.05;m.tick()
    def exercise(self,owner,cam):
        a=self.a;c=owner.canvas;m=owner.camera_keys
        c.focus_force();a.update();cam.yaw=0;cam.x=cam.y=cam.extent/2
        old=(cam.x,cam.y,cam.z);n=len(a.undo)
        c.event_generate('<KeyPress-w>');self.assertIn('w',m.keys);self.step(owner);self.assertGreater(cam.y,old[1]);self.assertEqual(cam.x,old[0]);self.assertEqual(cam.z,old[2]);self.assertEqual(len(a.undo),n)
        c.event_generate('<KeyRelease-w>');a.update();self.assertFalse(m.keys);m.stop()
        old=cam.x;c.event_generate('<KeyPress-d>');self.step(owner);self.assertGreater(cam.x,old)
        c.event_generate('<FocusOut>');a.update();self.assertFalse(m.keys);self.assertIsNone(m.timer)
    def test_both_workspaces_and_presets(self):
        a=self.a
        for scheme in (False,True):
            a.geck_enabled.set(scheme);self.exercise(a,a.view.camera)
        d=a.open_interiors();a.update()
        for scheme in (False,True):
            a.geck_enabled.set(scheme);self.exercise(d,d.camera)
        d.close();self.assertFalse(self.errors)
    def test_busy_map_and_text_focus(self):
        a=self.a;c=a.canvas;c.focus_force();a.update();a.stroke=True;old=a.view.camera.y
        c.event_generate('<KeyPress-w>');self.step(a);self.assertEqual(a.view.camera.y,old);a.stroke=False;c.event_generate('<KeyRelease-w>');a.update()
        a.mode.set('Map');c.event_generate('<KeyPress-w>');self.assertFalse(a.camera_keys.keys);a.mode.set('3D terrain')
        d=a.open_interiors();a.update();d.search_entry.focus_force();a.update();d.search_entry.event_generate('<KeyPress-w>');a.update();self.assertFalse(d.camera_keys.keys);self.assertIn('w',d.query.get());d.close();self.assertFalse(self.errors)
    def test_continuous_timer_and_key_release(self):
        a=self.a;c=a.canvas;c.focus_force();a.update();cam=a.view.camera;cam.x=cam.y=cam.extent/2;cam.yaw=0
        before=cam.y;c.event_generate('<KeyPress-w>')
        for _ in range(4):time.sleep(.025);a.update()
        self.assertGreater(cam.y,before);self.assertIsNotNone(a.camera_keys.timer)
        c.event_generate('<KeyRelease-w>');a.update()
        for _ in range(12):time.sleep(.02);a.update()
        after=cam.y;self.assertIsNone(a.camera_keys.timer)
        time.sleep(.05);a.update();self.assertEqual(cam.y,after)
        self.assertFalse(self.errors)
    def test_destruction_cancels_timer(self):
        a=self.a;d=a.open_interiors();a.update();d.canvas.focus_force();a.update();d.canvas.event_generate('<KeyPress-a>');m=d.camera_keys;self.assertIsNotNone(m.timer);d.close();self.assertIsNone(m.timer);self.assertFalse(m.keys);self.assertFalse(self.errors)

    def test_speed_settings_apply_cancel_and_reload(self):
        from preferences import read_settings
        from brush_slider import BrushSlider
        a=self.a;d=a.open_interiors();a.update()
        settings=a.controls_settings();a.update()
        def widgets(w):
            for child in w.winfo_children():
                yield child
                yield from widgets(child)
        def click(window,label):
            next(w for w in widgets(window) if w.winfo_class()=='TButton' and w.cget('text')==label).invoke()
        sliders=[w for w in widgets(settings) if isinstance(w,BrushSlider)]
        self.assertEqual(len(sliders),2)
        sliders[0].set(10);sliders[1].set(60) # 50% interior, 300% exterior
        self.assertEqual(a.camera_keys.speed(),100)
        settings.boost_setting.set('4.5');settings.smoothing_setting.set('Light')
        click(settings,'Apply');a.update()
        self.assertEqual(a.camera_keys.speed(),300);self.assertEqual(d.camera_keys.speed(),50)
        prefs=read_settings(a.preferences_path)
        self.assertEqual(prefs['world_camera_boost'],4.5);self.assertEqual(prefs['world_camera_smoothing'],'Light');self.assertEqual(a.camera_keys.boost(),4.5);self.assertEqual(d.camera_keys.smoothing(),'Light')
        self.assertEqual(prefs['exterior_camera_speed_percent'],300);self.assertEqual(prefs['interior_camera_speed_percent'],50)
        a.setup_geck(prefs);self.assertEqual(a.camera_keys.speed(),300);self.assertEqual(d.camera_keys.speed(),50)
        settings=a.controls_settings();a.update()
        click(settings,'Reset');self.assertEqual(settings.speed_sliders['interior'].get(),'20')
        click(settings,'Cancel');self.assertEqual(d.camera_keys.speed(),50)
        self.assertEqual(read_settings(a.preferences_path)['interior_camera_speed_percent'],50)
        d.close();self.assertFalse(self.errors)

    def test_speed_scales_actual_tick(self):
        a=self.a;d=a.open_interiors();a.update()
        for owner,cam,kind in [(a,a.view.camera,'exterior'),(d,d.camera,'interior')]:
            a.locations.open((a.world.world_slot,-1 if owner is a else d.cell_slot));a.update();m=owner.camera_keys;owner.canvas.focus_force();a.update();cam.yaw=0
            def distance(percent):
                a.camera_speed_settings[kind]=percent;cam.x=cam.y=cam.extent/2
                m.keys={'w'};m.last=1.0;old=cam.y
                with patch('camera_movement.time.monotonic',return_value=1.02):m.tick()
                m.stop();return cam.y-old
            base=distance(100);self.assertGreater(base,0)
            self.assertAlmostEqual(distance(50),base*.5,places=6)
            self.assertAlmostEqual(distance(300),base*3,places=6)
        d.close();self.assertFalse(self.errors)

    def test_shift_boost_and_camera_drag(self):
        a=self.a;d=a.open_interiors();a.update();a.camera_smoothing='Off'
        for owner,cam in [(a,a.view.camera),(d,d.camera)]:
            a.locations.open((a.world.world_slot,-1 if owner is a else d.cell_slot));a.update()
            c=owner.canvas;c.focus_force();a.update();m=owner.camera_keys
            for scheme in (False,True):
                a.geck_enabled.set(scheme);cam.x=cam.y=cam.extent/2;cam.yaw=0
                def move(key,shift=False):
                    m.stop();cam.x=cam.y=cam.extent/2;before=cam.y
                    if shift:c.event_generate('<KeyPress-Shift_L>')
                    c.event_generate('<KeyPress-'+key+'>',state=1 if shift else 0)
                    self.assertIn(key,m.keys);m.canvas.after_cancel(m.timer);m.last=1
                    with patch('camera_movement.time.monotonic',return_value=1.02):m.tick()
                    c.event_generate('<KeyRelease-'+key+'>');c.event_generate('<KeyRelease-Shift_L>');a.update();m.stop()
                    return cam.y-before
                normal=move('w');fast=move('w',True);self.assertGreater(normal,0);self.assertAlmostEqual(fast,normal*3,places=6)
                c.event_generate('<KeyPress-w>');self.assertFalse(m.shift);c.event_generate('<KeyPress-Shift_L>');self.assertTrue(m.shift);c.event_generate('<KeyRelease-Shift_L>');self.assertFalse(m.shift);m.stop()
                if owner is a:owner.camera_drag=('orbit',0,0)
                else:owner.drag=('orbit',0,0)
                old=cam.y;c.event_generate('<KeyPress-w>');self.step(owner);self.assertGreater(cam.y,old);m.stop()
                if owner is a:owner.camera_drag=None
                else:owner.drag=None
                z=cam.z;c.event_generate('<KeyPress-Prior>');self.step(owner);self.assertGreater(cam.z,z);m.stop()
                c.event_generate('<KeyPress-Shift_L>');c.event_generate('<FocusOut>');a.update();self.assertFalse(m.shift);self.assertFalse(m.keys)
        d.close();self.assertFalse(self.errors)
