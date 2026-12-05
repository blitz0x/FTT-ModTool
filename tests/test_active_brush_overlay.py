import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from ftt.materials.active_brush_overlay import stamp_preview
from ftt.materials.material_brush import Brush
from ftt.materials.material_paint_tools import Pattern
from test_material_brush import material
from test_asset_materials import color, PATH
import asset_materials as am
import numpy as np

class ActiveBrushOverlayTests(unittest.TestCase):
    def test_preview_reads_selected_stamp_and_channel(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material())
        for c,i in [('Ambient Occlusion','R'),('Roughness','G'),('Metallic','B')]:
            result=stamp_preview(b,c)
            self.assertEqual(result.size,(88,88));self.assertEqual(result.getpixel((40,40)),(b.stamp['orm'].getpixel((0,0))['RGB'.index(i)],)*3)
        b.stamp['albedo']=Image.new('RGBA',(16,16),'red');b.stamp['albedo'].paste((0,255,0,255),(0,0,8,16))
        first=stamp_preview(b,'Base Color').tobytes();b.settings(b.channels,2,45);self.assertNotEqual(first,stamp_preview(b,'Base Color').tobytes())

    def test_overlay_persistent_and_follows_real_brush(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update();o=p.active_brush_overlay
            self.assertTrue(o.winfo_viewable());self.assertEqual(o.material_label.cget('text'),'Example');self.assertIsNotNone(o.texture_photo);self.assertEqual(o.preview_channel,'Base Color')
            p.radius.set(62);p.opacity.set(73);p.hardness.set(18);p.symmetry.set(True);self.assertIn('Radius 62 px',o.settings_label.cget('text'));self.assertIn('Opacity 73%',o.settings_label.cget('text'));self.assertIn('Hardness 18%',o.settings_label.cget('text'));self.assertIn('Mirror',o.mapping_label.cget('text'))
            original=o.texture_photo;p.paint_tabs.select(0);a.update();p.toggle_paint_tools();a.update();self.assertTrue(o.winfo_viewable());self.assertIs(o.texture_photo,original)
            p.canvas.delete('all');p.view.draw();a.update();self.assertTrue(o.winfo_viewable());self.assertIs(o.texture_photo,original)
            p.toggle_paint_tools();p.tool.set('Select Island');p.change_tool();self.assertEqual(o.tool_label.cget('text'),'Tool: Select Island')
            p.pattern=Pattern(np.eye(4));p.pattern_name='Custom';p.refresh_brush_overlay();self.assertTrue(o.pattern_name.cget('text').startswith('Custom'));self.assertIs(o.pattern_key,p.pattern)
            p.material_choice.current(next(i for i,k in enumerate(p.items) if k=='reflection:Polish only'));p.choose_material();a.update();self.assertEqual(o.preview_channel,'Roughness');self.assertIn('Polish only',o.material_label.cget('text'));self.assertIsNot(o.texture_photo,original)
            p.capture_material((.25,.25));a.update();self.assertEqual(o.material_label.cget('text'),'Sampled material');self.assertIs(o.preview_source,p.brush.stamp['albedo'])
            o.start_drag(SimpleNamespace(x_root=100,y_root=100));o.move_drag(SimpleNamespace(x_root=-1000,y_root=10000));o.end_drag(None);a.update();self.assertEqual(o.anchor_fraction[0],0);self.assertGreaterEqual(o.winfo_x(),0);self.assertTrue(o.winfo_viewable())
            p.toggle_paint_fullscreen();a.update();self.assertTrue(o.winfo_viewable());p.toggle_paint_fullscreen();a.update()
            p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
