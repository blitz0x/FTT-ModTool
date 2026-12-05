import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PIL import Image
import asset_materials as am
from ftt.materials.material_brush import Brush, maps
from ftt.materials.material_transfer import capture, visible_brush, GradientSelection
from ftt.materials.material_layers import doc_from_mask
from ftt.materials.material_paint_tools import fill
from ftt.materials.polygon_selection import PolygonSelection
from ftt.materials.pbr_materials import stem,validate_entry,encode
from ftt.materials.texture_import import encode_dds
from test_material_brush import material
from test_asset_materials import color,PATH

class MaterialTransferTests(unittest.TestCase):
    def test_sample_visible_pass_and_lower_layer(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material());mask=Image.new('L',b.size,0);mask.paste(255,(0,0,16,32));visible=visible_brush(b,mask,'First')
        entry=capture(visible,(.25,.5));validate_entry(stem(entry['diffuse']),entry);m=maps(entry)
        self.assertGreater(m['albedo'].getpixel((0,0))[1],150);self.assertGreater(m['orm'].getpixel((0,0))[2],200);self.assertIn('normal',m);self.assertIn('height',m)
        self.assertEqual(b.layers,[]);self.assertGreater(maps(capture(visible,(.75,.5)))['albedo'].getpixel((0,0))[0],180)
        second=material();second['albedo']=am.encoded(color((20,40,220,255)));visible.select(second);visible.settings(['Base Color'],1,0);top=visible.next_pass(mask,second,'Top')
        edit=top.begin_edit(0);sampled=maps(capture(visible_brush(edit,mask,'First'),(.25,.5)));self.assertGreater(sampled['albedo'].getpixel((0,0))[2],180)
    def test_clone_translation_replay_and_bake(self):
        im=Image.new('RGBA',(32,32),(0,0,230,255));im.paste((230,0,0,255),(0,0,16,32));entry=am.blank(PATH);orm=Image.new('RGBA',(16,16),(255,230,0,255));orm.paste((255,25,240,255),(0,0,8,16));entry['maps']['orm']=am.encoded(encode(orm,'orm'))
        b=Brush(entry,encode_dds(im));stamp=capture(b,(.25,.5),(.75,.5));b.select(stamp);mask=Image.new('L',b.size,0);mask.paste(255,(16,0,32,32));e=b.bake(mask,'Clone');validate_entry(stem(PATH),e);restored=Brush.restore(e['paint_layers']);out=restored.base['albedo'];self.assertGreater(out.getpixel((24,16))[0],200);self.assertGreater(restored.base['orm'].getpixel((12,8))[2],200);self.assertEqual(restored.layers[0]['stamp'],stamp)
        self.assertEqual(set(e['maps']),{'orm'});self.assertEqual(e['diffuse'],PATH)
    def test_gradient_clipping_undo_and_resolution(self):
        s=PolygonSelection([(.1,.1),(.9,.1),(.9,.9),(.1,.9)]);g=GradientSelection((.1,.5),(.9,.5),s,(120,80));a=np.asarray(g.mask((120,80)));self.assertEqual(a[40,0],0);self.assertGreater(a[40,20],210);self.assertAlmostEqual(int(a[40,60]),127,delta=3);self.assertLess(a[40,100],40);self.assertFalse(a[0].any());self.assertEqual(g.copy().mask((120,80)).tobytes(),a.tobytes())
        d=doc_from_mask(Image.new('L',(120,80)));self.assertTrue(fill(d,g,None,(255,255,255),1));self.assertEqual(d.image.getchannel('R').tobytes(),a.tobytes());self.assertTrue(d.undo());self.assertFalse(d.image.getchannel('R').getbbox());self.assertTrue(d.redo());self.assertEqual(d.image.getchannel('R').tobytes(),a.tobytes())
        with self.assertRaises(ValueError):GradientSelection((.5,.5),(.5,.5))
    def test_ui_sample_clone_gradient(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            def click(u,v,state=0):
                l,t,r,b=p.uv_rectangle();event=SimpleNamespace(x=round(l+(r-l)*u),y=round(t+(b-t)*v),state=state);p.uv_press(event);p.uv_release(event);a.update()
            p.mode_buttons['Sample material'].invoke();click(.25,.25);self.assertEqual(p.tool.get(),'Paint');self.assertEqual(p.active_name,'Sampled material');self.assertIn('Base Color',p.brush.channels)
            p.mode_buttons['Clone'].invoke();click(.2,.2);self.assertIsNotNone(p.clone_source);click(.65,.65);self.assertTrue(p.clone_aligned);self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertEqual(p.active_name,'Cloned material');self.assertEqual(p.tool.get(),'Clone')
            p.layer_action('seal');p.mode_buttons['Gradient'].invoke();p.polygon_points=[(.1,.1),(.9,.1),(.9,.9),(.1,.9)];p.polygon_closed=True;p.refresh_polygon();click(.15,.5);click(.85,.5);self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertEqual(p.doc.image.getchannel('R').getpixel((0,0)),0);self.assertEqual(p.tool.get(),'Gradient');self.assertGreater(p.doc.image.getchannel('R').getpixel((6,16)),p.doc.image.getchannel('R').getpixel((24,16)));p.apply()
            import time
            deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);e=a.world.pbr_materials[stem(PATH)];validate_entry(stem(PATH),e);self.assertTrue(e['paint_layers']['layers']);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
