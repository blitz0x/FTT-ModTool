import unittest
from unittest.mock import patch
import test_picker_visual
from core import Entry

class TerrainPaletteTests(test_picker_visual.PickerRegression):
    def prepare_palette(self):
        a=self.a;a.select_workflow('World Builder');a.world.texture=0x110;a.paint_palette=[0x110,0x111];a.game_master.entries[0x111]=Entry(0x111,'LTEX','Missing texture','');a.paint_material=0x110;a.refresh_paint_panel();a.right_tabs.select(a.paint_panel);a.update();return a.terrain_palette
    def test_inline_texture_selection_and_repeat(self):
        a=self.a;p=self.prepare_palette();self.assertTrue(self.pump(lambda:p.tile(0x110)[0] is not None));p.update_images();self.assertEqual(p.selected_image.photo.width(),96);self.assertEqual(p.base_image.photo.width(),48);self.assertEqual(str(p.row_photos['272']),str(p.tile(0x110)[0][1]));p.repeat.set(True);p.update_images();self.assertEqual(str(p.selected_image.photo),str(p.tile(0x110)[0][2]));p.tree.selection_set('273');a.update();self.assertEqual(a.paint_material,0x111);self.assertEqual(p.selected_info.get(),'Preview unavailable');p.tree.selection_set('272');a.update();p.paint.invoke();self.assertEqual(a.tool.get(),'Paint');self.assertEqual(self.errors,[])
    def test_palette_refresh_and_painted_removal(self):
        a=self.a;p=self.prepare_palette();a.world.paint={'0':{'272':255}};a.refresh_paint_panel();a.update();self.assertIn('painted',p.tree.item('272','text'));self.assertTrue(p.remove.instate(['disabled']));a.world.paint.clear();a.refresh_paint_panel();self.assertFalse(p.remove.instate(['disabled']));p.remove.invoke();a.update();self.assertNotIn(0x110,a.paint_palette);self.assertEqual(a.paint_material,0);self.assertTrue(p.paint.instate(['disabled']));self.assertEqual(self.errors,[])
    def test_minimum_window_layout(self):
        a=self.a;p=self.prepare_palette();a.geometry('1100x650');a.update();self.assertTrue(p.paint.winfo_ismapped());self.assertGreaterEqual(p.paint.winfo_height(),p.paint.winfo_reqheight());self.assertGreaterEqual(p.tree.winfo_height(),52);self.assertGreaterEqual(p.selected_image.winfo_height(),96)
