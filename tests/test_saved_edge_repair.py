import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image, ImageChops
import asset_materials as am
from ftt.materials.material_brush import Brush,read
from ftt.materials.material_layers import mask_image
from ftt.materials.mesh_uv_diagnostics import padded_material_passes
from ftt.materials.texture_import import encode_dds
from ftt.materials.pbr_materials import stem,merge_assets
from ftt.materials.reflection_tools import preset
from ftt.materials.material_brush_ui import MaterialPaintStudio

PATH='textures/test.dds'
def dds(color):return encode_dds(Image.new('RGBA',(32,32),color))
class EdgeRepair(unittest.TestCase):
    def setUp(self):
        self.brush=Brush(am.blank(PATH),dds((200,30,20,255)));stamp=preset('Polished metal');stamp['albedo']=am.encoded(dds((20,180,40,255)));self.brush.select(stamp)
        self.mask=Image.new('L',(32,32));self.mask.paste(255,(4,8,12,24));self.occupied=self.mask.copy();self.occupied.paste(255,(16,8,24,24));self.empty=Image.new('L',(32,32));self.entry=self.brush.bake(self.mask,'Painted panel')
    def test_existing_layers_rebake_without_repaint(self):
        old=Brush.restore(self.entry['paint_layers']);old.select(self.brush.stamp_entry)
        rebuilt,active,changed=padded_material_passes(old,self.empty,self.occupied)
        self.assertTrue(changed);self.assertFalse(active.getbbox());self.assertEqual(old.layers,self.entry['paint_layers']['layers']);m=mask_image(rebuilt.layers[0]['mask'],old.size)
        self.assertEqual(m.getpixel((13,12)),255);self.assertEqual(m.getpixel((16,12)),0);self.assertEqual(m.getpixel((4,12)),255)
        self.assertEqual({k:v for k,v in old.layers[0].items() if k!='mask'},{k:v for k,v in rebuilt.layers[0].items() if k!='mask'})
        e=rebuilt.bake(active,'Painted panel');a=read(am.decoded(e['albedo']));o=read(am.decoded(e['maps']['orm']));self.assertGreater(a.getpixel((13,12))[1],150);self.assertGreater(o.getpixel((13,12))[2],200);self.assertGreater(a.getpixel((17,12))[0],150)
        files={};merge_assets(SimpleNamespace(pbr_materials={stem(PATH):e}),files);self.assertEqual(files[PATH],am.decoded(e['albedo']))
        _,_,again=padded_material_passes(rebuilt,active,self.occupied);self.assertFalse(again)
    def test_apply_active_pass_and_preserve_partial_opacity(self):
        self.mask.paste(90,(4,8,12,24));b,m,changed=padded_material_passes(self.brush,self.mask,self.occupied)
        self.assertIs(b,self.brush);self.assertTrue(changed);self.assertEqual(m.getpixel((13,12)),90);self.assertEqual(m.getpixel((16,12)),0);self.assertEqual(m.getpixel((6,12)),90)
    def test_repair_in_actual_encode_path(self):
        old=Brush.restore(self.entry['paint_layers']);old.select(self.brush.stamp_entry);doc=SimpleNamespace(image=self.empty.convert('RGBA'));groups=SimpleNamespace(ids=[1],selection=lambda ids:SimpleNamespace(mask=lambda size:self.occupied))
        s=SimpleNamespace(brush=old,doc=doc,saved_material_entry=self.entry,apply_edge_radius=4,edge_repair_requested=True,face_groups=groups,active_name='Painted panel',reflection_scalars=self.entry['scalars'])
        e,b=MaterialPaintStudio.encode_project_paint(s);self.assertNotEqual(e['albedo'],self.entry['albedo']);self.assertEqual(e['paint_layers']['layers'],b.layers)
        s.edge_repair_requested=False;e2,_=MaterialPaintStudio.encode_project_paint(s);self.assertEqual(e2['albedo'],self.entry['albedo'])
    def test_saved_material_can_launch_native_comparison(self):
        studio=SimpleNamespace(finish_stroke=lambda:None,job=None,paint_jobs=[],doc=SimpleNamespace(revision=0),saved_revision=0,brush=SimpleNamespace(committed_roles={'albedo','orm'}),resource=SimpleNamespace(path=PATH),owner=SimpleNamespace(studio=SimpleNamespace(app=object())))
        with patch('nvforever_playtest_ui.open_playtest') as launch:
            MaterialPaintStudio.native_uv_probe(studio,'current');self.assertEqual(launch.call_args.kwargs['uv_probe'],(PATH,'current'))
