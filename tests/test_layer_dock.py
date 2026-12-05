import unittest,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import asset_materials as am
from ftt.materials.material_brush import Brush,Preview,read
from ftt.materials.material_layers import mask_image
from ftt.materials.pbr_materials import stem,validate_entry,merge_assets
from test_material_brush import material
from test_asset_materials import PATH,color

class LayerDockTests(unittest.TestCase):
    def make_stack(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material());b.settings(['Base Color','Metallic'],1,0)
        low=Image.new('L',b.size);low.paste(255,(0,0,12,32));blue=material();blue['albedo']=am.encoded(color((20,40,220,255)))
        b=b.next_pass(low,blue,'Green');b.settings(['Base Color'],1,0);high=Image.new('L',b.size);high.paste(255,(16,0,32,32));return b.bake(high,'Blue')
    def test_edit_lower_layer_live_preview_and_bake(self):
        from native_gl import LiveTexture
        entry=self.make_stack();b=Brush.restore(entry['paint_layers']);editing=b.begin_edit(0)
        original=mask_image(b.layers[0]['mask'],b.size);mesh=SimpleNamespace(parts=[(0,1,PATH)],asset_pbr={});p=Preview(mesh,PATH,editing);live=LiveTexture(original.convert('RGBA'));p.configure(PATH,live)
        self.assertGreater(p.live['albedo'].image.getpixel((25,5))[2],180)
        edited=Image.new('L',b.size,255);p.update(edited.convert('RGBA'),(0,0,*b.size))
        self.assertGreater(p.live['albedo'].image.getpixel((14,5))[1],150);self.assertGreater(p.live['albedo'].image.getpixel((25,5))[2],180)
        out=editing.bake(edited,'Green');self.assertEqual([l['name'] for l in out['paint_layers']['layers']],['Green','Blue']);self.assertEqual(out['paint_layers']['layers'][1],entry['paint_layers']['layers'][1]);img=read(am.decoded(out['albedo']));self.assertGreater(img.getpixel((10,5))[1],150);self.assertGreater(img.getpixel((25,5))[2],180)
        # Fully erased lower mask remains editable in the same position.
        empty=editing.bake(Image.new('L',b.size),'Green');self.assertEqual(len(empty['paint_layers']['layers']),2);self.assertFalse(mask_image(empty['paint_layers']['layers'][0]['mask'],b.size).getbbox())
    def test_visibility_locks_saved_areas(self):
        e=self.make_stack();b=Brush.restore(e['paint_layers']);b.layers[1]={**b.layers[1],'visible':False,'locked':True};b.work_areas={'Bumper':{'points':[[.1,.1],[.8,.1],[.8,.8]],'mode':'Protect inside'}};b=Brush.restore(b.document(b.layers));b.select(material())
        with self.assertRaises(ValueError):b.begin_edit(1)
        out=b.bake(Image.new('L',b.size),'Empty');validate_entry(stem(PATH),out);self.assertEqual(out['paint_layers']['work_areas'],b.work_areas);self.assertEqual(out['paint_layers']['layers'][1]['visible'],False);self.assertGreater(read(am.decoded(out['albedo'])).getpixel((25,5))[0],150)
        files={};merge_assets(SimpleNamespace(pbr_materials={stem(PATH):out}),files);self.assertFalse(any('Bumper' in k or 'mask' in k for k in files))
    def test_workspace_and_controls(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.world.pbr_materials={stem(PATH):self.make_stack()};a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            p.state('normal');p.geometry('1000x650');a.update();p.update_idletasks();self.assertTrue(p.layer_tree.winfo_viewable());self.assertGreater(p.layer_tree.winfo_height(),60);self.assertGreater(p.canvas.winfo_height(),220);self.assertGreater(p.uv_canvas.winfo_height(),220);self.assertLessEqual(p.apply_btn.winfo_rooty()+p.apply_btn.winfo_height(),p.winfo_rooty()+p.winfo_height());self.assertEqual(tuple(p.layer_tree.get_children()),('active','1','0','base'))
            self.assertEqual([p.paint_tabs.tab(t,'text') for t in p.paint_tabs.tabs()],['Brush','Material','Reflect','Inspect','Mask'])
            p.layer_tree.selection_set('0');a.update();p.layer_action('edit');a.update();self.assertEqual(tuple(p.layer_tree.get_children()),('1','active','base'));self.assertEqual(p.brush.edit_template['name'],'Green');p.fill_mask();a.update();self.assertEqual(p.doc.image.getchannel('R').getextrema(),(255,255));p.layer_action('seal');a.update();self.assertEqual([l['name'] for l in p.brush.layers],['Green','Blue'])
            p.layer_tree.selection_set('1');a.update();p.layer_action('visibility');a.update();self.assertFalse(p.brush.layers[1]['visible']);p.layer_action('lock');a.update();self.assertTrue(p.brush.layers[1]['locked']);p.layer_action('duplicate');a.update();self.assertEqual(len(p.brush.layers),3);self.assertFalse(p.brush.layers[2].get('locked',False));p.layer_action('remove');a.update();self.assertEqual(len(p.brush.layers),2)
            p.polygon_points=[(.1,.1),(.8,.1),(.8,.8)];p.polygon_closed=True;p.refresh_polygon();p.area_name.set('Door');p.save_work_area();p.clear_polygon();p.load_work_area();self.assertEqual(p.polygon_points,[(.1,.1),(.8,.1),(.8,.8)])
            p.layer_tree.selection_set('active');p.layer_action('fill');a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertEqual(p.doc.image.getchannel('R').getpixel((1,1)),0);p.apply();deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);data=a.world.pbr_materials[stem(PATH)]['paint_layers'];self.assertEqual(data['work_areas']['Door']['mode'],'Paint inside');self.assertEqual(len(data['layers']),3);self.assertFalse(data['layers'][1]['visible'])
            p.toggle_paint_tools();a.update();self.assertFalse(p.layer_tree.winfo_viewable());p.toggle_paint_tools();a.update();self.assertTrue(p.layer_tree.winfo_viewable());p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
