import time
import unittest
from copy import deepcopy
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from test_reference_scene import ReferenceTests
from cutaway_slider import height_range
from native_gl import rgb_dds_rgba

class CutawayAndToolLatency(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    dock=ReferenceTests.dock
    def test_exterior_switch_coalesces_and_defers_optional_work(self):
        a=self.a;a.select_workflow('World Builder');a.update();a.redraw();d=self.dock();d.load((0,0));a.redraw()
        before=deepcopy(a.world.__dict__)
        with patch.object(a,'redraw',wraps=a.redraw) as draw:
            for tool in ('Move','Rotate','Scale','Select','Move'):
                a.tool_buttons[tool].invoke()
            self.assertEqual(draw.call_count,0);self.assertIsNotNone(a.redraw_timer)
            if d.timer is not None:d.after_cancel(d.timer);d.timer=None
            with patch.object(d,'draw') as ref_draw:
                d.draw_when_idle();ref_draw.assert_not_called();self.assertIsNotNone(d.timer)
            time.sleep(.04);a.update();self.assertGreaterEqual(draw.call_count,1)
        self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
    def test_reference_slider_is_view_only_and_syncs_numeric_field(self):
        a=self.a;d=self.dock();a.world.interiors[0]['objects'][0]['offset']=-4300;d.load((0,0));before=deepcopy(a.world.__dict__)
        self.assertLess(float(d.cut_slider.cget('from')),-4300);self.assertLess(float(d.cut_slider.cget('to')),0)
        d.cut.set(False);d.cut_slider.slide(-4001);self.assertTrue(d.cut.get());self.assertEqual(d.ceiling(),-4001)
        d.cut_z.set('-3900.25');self.assertAlmostEqual(d.cut_slider.position.get(),-3900.25)
        d.cut_z.set('');self.assertEqual(a.world.__dict__,before);d.cut_z.set('1000');self.assertGreaterEqual(float(d.cut_slider.cget('to')),1000)
        a.locations.close_reference();self.assertFalse(self.errors)
    def test_created_and_original_interior_relative_cutaway(self):
        a=self.a;a.select_workflow('World Builder');d=a.open_interiors(0);a.update();before=deepcopy(a.world.__dict__)
        d.plane.set('-4000');d.cut.set(False);d.cut_slider.slide(350);self.assertTrue(d.cut.get());self.assertEqual(d.cut_z(),-3650)
        self.assertEqual(a.world.__dict__,before)
        a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));s=a.locations.original_editor.scene;before=deepcopy(a.world.__dict__)
        s.plane.set('-500');s.cut_slider.slide(64);self.assertEqual(s.cut_z(),-436);s.cut_height.set('120.25');self.assertAlmostEqual(s.cut_slider.position.get(),120.25)
        self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
    def test_autosave_waits_for_tool_transition(self):
        a=self.a;a.select_workflow('World Builder');a.tool.set('Rotate');a.after_cancel(a.auto_timer);a.auto_timer=None
        with patch.object(a,'recovery_changed',side_effect=AssertionError('Autosave should yield to tool switch')):
            a.autosave_tick()
        self.assertIsNotNone(a.auto_timer)

class TextureDecode(unittest.TestCase):
    def test_common_rgb_masks_with_padded_rows(self):
        for bits,order,alpha,px in [(24,'BGR',0,b'\x03\x02\x01'),(24,'RGB',0,b'\x01\x02\x03'),(32,'BGR',0,b'\x03\x02\x01\x05'),(32,'RGB',0,b'\x01\x02\x03\x05'),(32,'BGR',0xff000000,b'\x03\x02\x01\x05'),(32,'RGB',0xff000000,b'\x01\x02\x03\x05')]:
            masks=(0xff0000,0xff00,0xff) if order=='BGR' else (0xff,0xff00,0xff0000)
            row=px+b'\x00'*(8-len(px));raw=b'\x00'*128+row*2
            self.assertEqual(rgb_dds_rgba(raw,1,2,bits,8,*masks,alpha),bytes([1,2,3,5 if alpha else 255])*2)
    def test_unknown_masks_fallback(self):
        self.assertEqual(rgb_dds_rgba(b'\0'*128+b'\x0f\xf0\x00',1,1,24,3,0xf,0xf000,0xf0,0),bytes([255,255,0,255]))
    def test_height_range_handles_empty_and_negative_scenes(self):
        self.assertLess(height_range([{'offset':-5000}],-4800)[1],0)
        self.assertLess(height_range([],180)[0],180)
