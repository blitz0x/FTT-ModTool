import unittest, zipfile
from copy import deepcopy
from PIL import Image
import asset_materials as am
from ftt.materials.material_brush import Brush,read
from ftt.materials.material_layers import mask_image,doc_from_mask
from ftt.materials.pbr_materials import stem,validate_entry
from test_material_brush import material
from test_asset_materials import PATH,color

class MaterialLayersTests(unittest.TestCase):
    def create(self):
        b=Brush(am.blank(PATH),color((200,30,20,255)));b.select(material());left=Image.new('L',(32,32));left.paste(255,(0,0,20,32));second=material();second['albedo']=am.encoded(color((20,40,220,255)));b=b.next_pass(left,second,'Green');b.settings(['Base Color'],1,0);right=Image.new('L',(32,32));right.paste(255,(12,0,32,32));return b.bake(right,'Blue')
    def test_persistent_stack(self):
        import test_core
        from core import World,export_archive
        from storage_stats import measure
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        e=self.create();key=stem(PATH);w=World(size=1,pbr_materials={key:e});p=f.root/'layers.ftt';w.save(p);saved=World.load(p).pbr_materials[key];self.assertEqual(saved,e)
        self.assertGreater(dict(measure(p).categories)['Material paint layers'],0)
        b=Brush.restore(saved['paint_layers']);b.select(material());rebake=b.bake(Image.new('L',b.size),'Empty');self.assertEqual(rebake,e)
        z=f.root/'layers.zip';export_archive(w,f.m,z)
        with zipfile.ZipFile(z) as a:
            self.assertEqual(a.read(PATH),am.decoded(e['albedo']));self.assertFalse(any('mask' in n or 'library' in n or 'paint_layers' in n for n in a.namelist()))
    def test_reorder_opacity_and_remove(self):
        e=self.create();d=e['paint_layers'];b=Brush.restore(d);self.assertGreater(b.base['albedo'].getpixel((15,8))[2],180)
        d=deepcopy(d);d['layers'].reverse();b=Brush.restore(d);self.assertGreater(b.base['albedo'].getpixel((15,8))[1],150)
        d['layers'][-1]['opacity']=0;b=Brush.restore(d);self.assertGreater(b.base['albedo'].getpixel((15,8))[2],180)
        d['layers']=[];b=Brush.restore(d);b.select(material());out=b.bake(Image.new('L',b.size),'Empty');self.assertEqual(out['albedo'],d['source']);self.assertEqual(out['maps'],{})
    def test_mask_is_lossless_and_editable(self):
        l=self.create()['paint_layers']['layers'][0];m=mask_image(l['mask'],(32,32));d=doc_from_mask(m);self.assertEqual(d.image.getchannel('R').tobytes(),m.tobytes());self.assertTrue(d.keys());before=d.state();keys=d.keys();d.layer().paint.clear();d.composite(keys);self.assertFalse(d.image.getchannel('R').getbbox());d.commit(before,keys);d.undo();self.assertEqual(d.image.getchannel('R').tobytes(),m.tobytes())
    def test_reject_bad_data(self):
        for field,value in [('opacity',101),('rotation',float('nan')),('mask','bad')]:
            e=self.create();e['paint_layers']['layers'][0][field]=value
            with self.assertRaises(ValueError):validate_entry(stem(PATH),e)
    def test_editor_reopens_without_library_and_edits_saved_mask(self):
        import time
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from test_asset_workshop import WorkshopTests
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.world.pbr_materials={stem(PATH):self.create()};a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();self.assertIsNotNone(p);a.update()
            self.assertEqual(len(p.brush.layers),2);p.open_layers();a.update();p.layer_tree.selection_set('1');p.layer_opacity.set('50');p.layer_action('opacity');self.assertEqual(p.brush.layers[1]['opacity'],50)
            p.layer_tree.selection_set('1');p.layer_action('edit');self.assertEqual(len(p.brush.layers),1);self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertEqual(p.brush.active_opacity,50)
            p.fill_mask();a.update();self.assertEqual(p.doc.image.getchannel('R').getextrema(),(255,255));p.undo();a.update();self.assertEqual(p.doc.image.getchannel('R').getextrema(),(0,255));p.apply();deadline=time.monotonic()+15
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);self.assertEqual(a.world.pbr_materials[stem(PATH)]['paint_layers']['layers'][1]['opacity'],50);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
