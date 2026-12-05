import unittest
from PIL import Image
import numpy as np
import asset_materials as am
from ftt.materials.material_brush import Brush, BLEND_MODES, color_blend
from ftt.materials.material_layers import doc_from_mask
from ftt.materials.weathering import weather_mask,paint_mask,PRESETS
from test_material_brush import material
from test_asset_materials import PATH,color
from ftt.materials.pbr_materials import validate_entry,stem

class WeatheringTests(unittest.TestCase):
    def test_blending_and_channel_protection(self):
        a=Image.new('RGBA',(4,4),(100,150,200,64));b=Image.new('RGBA',(4,4),(200,100,50,255));mask=Image.new('L',(4,4),255)
        brush=Brush(am.blank(PATH),color((100,150,200,255)));brush.select(material())
        expected={'Normal':(200,100,50),'Multiply':(78,58,39),'Screen':(222,192,211),'Darken':(100,100,50),'Lighten':(200,150,200),'Add':(255,250,250),'Subtract':(0,50,150)}
        normal=brush.blend('normal',a,b,mask).tobytes();orm=brush.blend('orm',a,b,mask).tobytes()
        for mode in BLEND_MODES:
            brush.blend_mode=mode;out=brush.blend('albedo',a,b,mask).getpixel((0,0));self.assertEqual(out[3],64)
            if mode in expected:self.assertEqual(out[:3],expected[mode])
            self.assertEqual(normal,brush.blend('normal',a,b,mask).tobytes());self.assertEqual(orm,brush.blend('orm',a,b,mask).tobytes());self.assertEqual(brush.blend('albedo',a,b,Image.new('L',(4,4))).tobytes(),a.tobytes())
    def test_restore_blended_layer(self):
        brush=Brush(am.blank(PATH),color((200,30,20,255)));brush.select(material());brush.blend_mode='Multiply';mask=weather_mask(brush.size,'Patchy rust',50,4,17);out=brush.bake(mask,'Rust');self.assertEqual(out['paint_layers']['layers'][0]['blend'],'Multiply')
        restored=Brush.restore(out['paint_layers']);restored.select(material());self.assertEqual(restored.bake(Image.new('L',brush.size),'Empty'),out)
        out['paint_layers']['layers'][0]['blend']='invalid';self.assertRaises(ValueError,validate_entry,stem(PATH),out)
    def test_weather_deterministic_and_bounded(self):
        size=(173,91);masks=[]
        for k in PRESETS:
            a=weather_mask(size,k,35,8,2);self.assertEqual(a.size,size);self.assertEqual(a.tobytes(),weather_mask(size,k,35,8,2).tobytes());self.assertNotEqual(a.tobytes(),weather_mask(size,k,35,8,3).tobytes());self.assertTrue(0.25<np.asarray(a).mean()/255<.45);masks.append(a.tobytes())
        self.assertEqual(len(set(masks)),4);self.assertEqual(weather_mask(size,PRESETS[0],0).getextrema(),(0,0));self.assertEqual(weather_mask(size,PRESETS[0],100).getextrema(),(255,255));self.assertRaises(ValueError,weather_mask,size,PRESETS[0],101)
    def test_selection_and_undo(self):
        size=(64,32);doc=doc_from_mask(Image.new('L',size));mask=weather_mask(size,'Grime',70,4,3)
        class Left:
            def mask(self,size):
                a=Image.new('L',size);a.paste(255,(0,0,32,32));return a
        self.assertTrue(paint_mask(doc,mask,Left(),.5));a=doc.image.getchannel('R');self.assertIsNotNone(a.getbbox());self.assertEqual(a.crop((32,0,64,32)).getextrema(),(0,0));self.assertLessEqual(a.getextrema()[1],128);self.assertTrue(doc.undo());self.assertIsNone(doc.image.getchannel('R').getbbox());self.assertTrue(doc.redo());self.assertEqual(doc.image.getchannel('R').tobytes(),a.tobytes())
    def test_ui_weather_and_layer_blend(self):
        from unittest.mock import patch
        import time
        from app import App
        from ftt.records.record_ui import RecordStudio
        from test_asset_workshop import WorkshopTests
        from pbr_library import Library
        from pathlib import Path
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            Library(Path(a.preferences_path).parent/'MaterialLibrary').save('Rust',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update();self.assertIsNotNone(p)
            p.blend_var.set('Multiply');p.change_blend();p.open_weathering();a.update();self.assertTrue(p.weather_window.winfo_exists());p.weather_window.destroy();p.apply_weathering('Patchy rust',45,4,6);a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());p.open_layers();p.layer_action('seal');self.assertEqual(p.brush.layers[0]['blend'],'Multiply');p.layer_tree.selection_set('0');p.layer_blend.set('Screen');p.layer_action('blend');self.assertEqual(p.brush.layers[0]['blend'],'Screen');p.apply();deadline=time.monotonic()+15
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);self.assertEqual(a.world.pbr_materials[stem(PATH)]['paint_layers']['layers'][0]['blend'],'Screen');p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
