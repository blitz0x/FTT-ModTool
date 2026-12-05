import unittest, time, tkinter as tk
from concurrent.futures import Future
from unittest.mock import patch
from processing import processing, track_future
from mesh_view import Preview, PREVIEW_BACKGROUNDS
from meshes import Mesh
from viewport import Camera

class ProcessingTests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.root.geometry('500x300');self.root.update()
        self.addCleanup(self.cleanup)
    def cleanup(self):
        if hasattr(self.root,'processing_monitor'):self.root.processing_monitor.close()
        self.root.destroy()
    def spin(self,predicate):
        deadline=time.monotonic()+2
        while not predicate() and time.monotonic()<deadline:self.root.update();time.sleep(.025)
        self.assertTrue(predicate())
    def test_synchronous_nested_exception_and_no_timer_dispatch(self):
        d=tk.Toplevel(self.root);d.geometry('400x200');self.root.update();ran=[];self.root.after(0,lambda:ran.append(True))
        with self.assertRaises(ValueError):
            with processing(d,'Saving character'):
                m=self.root.processing_monitor
                self.assertTrue(m.badges[d][0].winfo_ismapped());self.assertFalse(ran)
                self.assertIsNone(d.grab_current())
                with processing(self.root,'Saving session'):
                    self.assertEqual(m.badges[d][1].cget('text'),'Saving session  •  +1 more')
                    self.assertNotIn(self.root,m.badges)
                self.assertEqual(m.badges[d][1].cget('text'),'Saving character')
                raise ValueError('simulated failure')
        self.assertFalse(m.tasks);self.assertFalse(m.badges);self.assertIsNone(m.job)
    def test_background_animation_failure_and_owner_destroy(self):
        d=tk.Toplevel(self.root);d.geometry('400x200');self.root.update()
        f=Future();self.assertIs(track_future(d,'Loading',f),f);m=self.root.processing_monitor
        self.spin(lambda:d in m.badges);self.assertIn('background',m.badges[d][2].cget('text'))
        f.set_exception(ValueError('failed'));self.spin(lambda:not m.tasks);self.assertFalse(m.badges);self.assertIsNone(m.job)
        f=Future();track_future(d,'Loading again',f);d.destroy();self.spin(lambda:not m.tasks);self.assertFalse(m.badges);self.assertFalse(f.done())
    def test_closed_monitor_does_not_schedule_new_callbacks(self):
        f=Future();track_future(self.root,'Loading',f);m=self.root.processing_monitor
        m.close();self.assertIsNone(m.job);self.assertIs(track_future(self.root,'Late worker',f),f)
        m.tick();self.assertFalse(m.tasks);self.assertIsNone(m.job)
    def test_preview_color_reset_and_contrast(self):
        c=tk.Canvas(self.root,bg='#10151b');c.pack(fill='both',expand=True);self.root.update();v=Preview(c)
        for mode in ('Black','White','Default'):
            v.set_background(mode);self.assertEqual(c.cget('bg'),PREVIEW_BACKGROUNDS[mode][0]);self.assertEqual(v.camera.background,PREVIEW_BACKGROUNDS[mode][2]);self.assertEqual(c.itemcget(c.find_all()[0],'fill'),PREVIEW_BACKGROUNDS[mode][1])
            v.set(Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)]));self.assertEqual(v.camera.background,PREVIEW_BACKGROUNDS[mode][2]);v.set()
    def test_actual_gl_clear_color(self):
        from native_gl import Renderer
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        c=tk.Canvas(self.root,bg='#10151b');c.pack(fill='both',expand=True);self.root.update();v=Preview(c,r)
        for mode in ('White','Black','Default'):
            v.set_background(mode);v.set(Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)]))
            self.assertNotIn('fallback',v.message.lower());pixel=r.pixel(1,1,v.camera.height);rgb=(pixel&255,(pixel>>8)&255,(pixel>>16)&255)
            expected=tuple(round(x*255) for x in PREVIEW_BACKGROUNDS[mode][2][:3]);self.assertTrue(all(abs(x-y)<=1 for x,y in zip(rgb,expected)),(mode,rgb,expected))
        # Clearing a different camera without a background still uses its own default.
        r.begin(Camera(width=32,height=32));self.assertNotEqual(r.pixel(1,1,32),0)
