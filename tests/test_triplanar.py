import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
import asset_materials as am
from ftt.materials.triplanar import project,stamp_entry
from ftt.materials.material_brush import Brush
from ftt.materials.polygon_selection import PolygonSelection
from ftt.materials.pbr_materials import encode,validate_entry,stem,merge_assets
from ftt.materials.texture_import import encode_dds
from test_asset_materials import PATH,color
from test_material_brush import material


def mesh(uv=None,overlap=False,repeat=False):
    # Two perpendicular faces in separate atlas halves, with different UV scaling.
    return SimpleNamespace(vertices=[(0,0,0),(1,0,0),(0,1,0),(0,0,0),(1,0,0),(0,0,1)],faces=[(0,1,2),(3,4,5)],uvs=uv or ([(0,0),(.5,0),(0,1),(.5,0),(1,0),(.5,1)] if not overlap else [(0,0),(.5,0),(0,1)]*2),paint_repeat_uv=repeat)


def stamp():
    a=np.zeros((16,16,4),np.uint8);a[...,0]=np.arange(16)*16;a[...,1]=200;a[...,3]=255
    return {'albedo':Image.fromarray(a),'orm':Image.new('RGBA',(16,16),(255,40,210,255)),'normal':Image.new('RGBA',(16,16),(60,180,240,255))}

class TriplanarTests(unittest.TestCase):
    def test_geometry_not_uv_and_coverage(self):
        images,mask,stats=project(mesh(),[0,1],stamp(),['Base Color','Metallic','Normal'],(64,64))
        self.assertEqual(set(images),{'albedo','orm'});self.assertGreater(stats['pixels'],1900)
        self.assertEqual(mask.getpixel((6,5)),255);self.assertEqual(mask.getpixel((38,5)),255)
        self.assertLess(abs(images['albedo'].getpixel((6,5))[0]-images['albedo'].getpixel((38,5))[0]),2)
        self.assertEqual(mask.getpixel((30,63)),0)
        # Empty gutters carry actual projected values, not a black border.
        self.assertGreater(images['albedo'].getpixel((30,7))[1],150)
    def test_overlap_refuses_without_mutation(self):
        with self.assertRaisesRegex(ValueError,'shared UV pixels'):project(mesh(overlap=True),[0,1],stamp(),['Base Color'],(64,64))
        # Repeat wraps the second face over the first.
        m=mesh(uv=[(0,0),(.5,0),(0,1),(1,0),(1.5,0),(1,1)],repeat=True)
        with self.assertRaisesRegex(ValueError,'shared UV pixels'):project(m,[0,1],stamp(),['Base Color'],(64,64))
    def test_repeat_and_selection(self):
        m=mesh(uv=[(1,0),(1.5,0),(1,1),(.5,0),(1,0),(.5,1)],repeat=True)
        s=PolygonSelection([(0,0),(.45,0),(.45,.45),(0,.45)])
        _,mask,_=project(m,[0,1],stamp(),['Base Color'],(64,64),selection=s)
        self.assertEqual(mask.getpixel((5,5)),255);self.assertEqual(mask.getpixel((38,5)),0);self.assertEqual(mask.getpixel((5,40)),0)
    def test_native_export_and_normal_preservation(self):
        base=am.blank(PATH);normal=encode(Image.new('RGBA',(32,32),(128,128,255,255)),'normal');base['maps']={'normal':am.encoded(normal),'orm':am.encoded(encode(Image.new('RGBA',(32,32),(255,180,0,255)),'orm'))}
        brush=Brush(base,color((200,30,20,255)));images,mask,_=project(mesh(),[0,1],stamp(),['Base Color','Metallic'],brush.size);entry=stamp_entry(images);brush.select(entry);brush.settings(['Base Color','Metallic'],1,0);baked=brush.bake(mask,'Projected');validate_entry(stem(PATH),baked)
        self.assertEqual(baked['maps']['normal'],base['maps']['normal']);restored=Brush.restore(baked['paint_layers']);self.assertGreater(restored.base['orm'].getpixel((2,2))[2],180);self.assertGreater(restored.base['orm'].getpixel((2,2))[1],160);self.assertEqual(restored.layers[0]['stamp'],entry)
        assets={};merge_assets(SimpleNamespace(pbr_materials={stem(PATH):baked}),assets);self.assertIn(PATH,assets);self.assertFalse(any('ftt_sampled_materials' in k for k in assets))
    def test_unsupported_and_limits(self):
        with self.assertRaisesRegex(ValueError,'normal-map'):project(mesh(),[0,1],stamp(),['Normal'],(32,32))
        with self.assertRaisesRegex(ValueError,'4096'):project(mesh(),[0,1],stamp(),['Base Color'],(8192,8192))
    def test_ui_projected_fill(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            # The model fixture is a single UV triangle. Execute the worker synchronously
            # to avoid dependence on window-manager behavior of the progress dialog.
            from background_publish import PublishControl
            with patch('background_publish.run_job',side_effect=lambda owner,app,label,fn:fn(PublishControl())),patch('ftt.materials.material_brush_ui.messagebox.showerror',side_effect=AssertionError):p.projected_fill()
            self.assertTrue(p.active_name.startswith('3D projection'));self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertNotIn('Normal',p.brush.channels);self.assertTrue(p.doc.undo());self.assertFalse(p.doc.image.getchannel('R').getbbox());self.assertTrue(p.doc.redo());p.apply()
            import time
            deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);e=a.world.pbr_materials[stem(PATH)];validate_entry(stem(PATH),e);self.assertTrue(e['paint_layers']['layers']);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
