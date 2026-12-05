import tempfile,time,unittest,sys
from pathlib import Path
from unittest.mock import patch
from app import App
class FocusViewTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(Path(t.name)/'prefs.json')
        self.addCleanup(self.a.destroy);self.assertTrue(self.a.locations.create_exterior('Focus test','FocusTest',1,42,0));self.a.select_workflow('World Builder',remember=False);from window_size_fixture import set_size;set_size(self.a,'1100x650');self.a.focus_force();self.a.canvas.focus_set();self.a.update();self.v=self.a.focus_view;self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e)
    def pump(self, seconds=.15):
        end=time.monotonic()+seconds
        while time.monotonic()<end:self.a.update();time.sleep(.01)
    def test_fullscreen_restore(self):
        a,v=self.a,self.v;original=list(v.pan.panes());sashes=[v.pan.sashpos(i) for i in range(2)];self.assertGreaterEqual(a.shell.fullscreen_button.winfo_width(),a.shell.fullscreen_button.winfo_reqwidth());root=list(a.pack_slaves());center=list(v.center.pack_slaves());size=(a.canvas.winfo_width(),a.canvas.winfo_height());a.right_tabs.select(a.paint_panel);a.tool.set('Paint');a.canvas.event_generate('<F11>');self.pump();self.assertTrue(v.active);self.assertEqual(list(v.pan.panes()),[str(v.center)]);self.assertGreater(a.canvas.winfo_width(),size[0]);self.assertGreater(a.canvas.winfo_height(),size[1]);self.assertTrue(v.tools.winfo_ismapped());self.assertTrue(v.brush.winfo_ismapped());self.assertEqual(a.tool.get(),'Paint');a.canvas.event_generate('<F2>');self.pump();self.assertFalse(v.tools.winfo_ismapped());a.canvas.event_generate('<F2>');self.pump();self.assertTrue(v.tools.winfo_ismapped());v.more.set(True);v.apply_tools();self.pump();self.assertEqual([w for w in v.center.pack_slaves() if w is not v.controls],center);a.canvas.event_generate('<F11>');self.pump();self.assertFalse(v.active);self.assertEqual(list(v.pan.panes()),original);self.assertEqual([v.pan.sashpos(i) for i in range(2)],sashes);self.assertEqual(list(a.pack_slaves()),root);self.assertEqual(list(v.center.pack_slaves()),center);self.assertEqual(a.right_tabs.select(),str(a.paint_panel));self.assertEqual(self.errors,[])
    def test_overlay_pin(self):
        a,v=self.a,self.v;v.enter();self.pump();canvas=a.canvas;dims=(canvas.winfo_width(),canvas.winfo_height());v.pinned.set(True);v.pin_changed();self.pump();self.assertTrue(v.open);self.assertTrue(v.right.winfo_ismapped());self.assertEqual(v.progress,1);self.assertEqual((canvas.winfo_width(),canvas.winfo_height()),dims);self.assertEqual(v.right.winfo_rootx()+v.right.winfo_width(),v.pan.winfo_rootx()+v.pan.winfo_width());self.assertTrue(a.right_tabs.winfo_ismapped());v.dismiss();self.pump();self.assertFalse(v.right.winfo_ismapped());self.assertTrue(v.edge.winfo_ismapped());self.assertEqual((canvas.winfo_width(),canvas.winfo_height()),dims);v.exit();self.pump();self.assertEqual(self.errors,[])
    def test_hover_busy(self):
        a,v=self.a,self.v;v.enter();self.pump();w,h=v.pan.winfo_width(),v.pan.winfo_height();origin=(v.pan.winfo_rootx(),v.pan.winfo_rooty());a.canvas.focus_set();a.update();edge=(origin[0]+w-2,origin[1]+h//2);away=(origin[0]+20,origin[1]+h//2)
        with patch.object(v.pan,'winfo_pointerxy',return_value=edge):
            with patch.object(v,'busy',return_value=True):self.pump(.2);self.assertFalse(v.open)
            self.pump(.2);self.assertTrue(v.open)
        with patch.object(v.pan,'winfo_pointerxy',return_value=away):self.pump(.75);self.assertFalse(v.open);self.assertEqual(v.progress,0)
        v.exit();self.pump();self.assertEqual(self.errors,[])
    def test_close_jobs(self):
        v=self.v;v.enter();v.reveal();v.close();self.assertIsNone(v.timer);self.assertIsNone(v.animation);self.assertFalse(v.active)
