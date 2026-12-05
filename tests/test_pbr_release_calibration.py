import unittest, io, base64
from pathlib import Path
import numpy as np
from PIL import Image
from ftt.materials.pbr_creator import weathered_channels, weathered_orm, make_maps, PRESETS
from ftt.materials.pbr_materials import NEW_SCALARS, SCALARS, inspect_dds, stem, encode
from ftt.materials.texture_import import encode_dds
from asset_materials import blank, paint_result
from native_pbr_validation import inspect, cli_path

class WeatheredTests(unittest.TestCase):
    def test_mixed_colors(self):
        pixels=np.array([[[.58,.57,.56],[.62,.29,.12],[.2,.36,.55],[.24,.14,.08]]],np.float32)
        r,m=weathered_channels(pixels)
        self.assertGreater(m[0,0],.15);self.assertLess(m[0,1:].max(),.04)
        self.assertGreater(r[0,1],r[0,0]);self.assertGreater(r[0,2],r[0,0]);self.assertTrue(np.all(r<=1))
        rgb=np.repeat(np.repeat(pixels,64,axis=0),16,axis=1)
        raw=encode_dds(Image.fromarray(np.uint8(rgb*255),'RGB'))
        dds=weathered_orm(raw,256);self.assertEqual(inspect_dds(dds,'orm')[:2],(256,256))
        with Image.open(io.BytesIO(dds)) as im:
            a=np.asarray(im.convert('RGB'));self.assertGreater(a[...,0].min(),245);self.assertGreater(int(a[128,24,2]),int(a[128,90,2])+20)
    def test_existing_defaults_preserved(self):
        self.assertEqual(SCALARS['metal_gain'][2],12.)
        raw=encode_dds(Image.new('RGB',(32,32),'white'))
        p=blank('textures/test.dds');e=paint_result(p,'Roughness',raw);self.assertEqual(e['scalars'],NEW_SCALARS)
        e['scalars']={'metal_gain':9};after=paint_result(e,'Metallic',raw);self.assertEqual(after['scalars'],{'metal_gain':9})
        self.assertEqual(p['scalars'],{})
    def test_source_inference_optional(self):
        source=np.zeros((16,16,3),np.float32);source[:]=[.5,.2,.1]
        a=make_maps(16,'Steel',*PRESETS['Steel'],source=source,infer=True)
        b=make_maps(16,'Steel',*PRESETS['Steel'],source=source,infer=False)
        self.assertLess(a['orm'][...,2].max(),.01);self.assertGreater(b['orm'][...,2].min(),.9)

class NativeTests(unittest.TestCase):
    def test_native_check_and_listing(self):
        from test_nvforever_playtest import DirectTests
        f=DirectTests();f.setUp();self.addCleanup(f.doCleanups)
        path='textures/test.dds';f.w.pbr_materials={stem(path):{'diffuse':path,'maps':{'orm':base64.b64encode(encode(Image.new('RGB',(4,4),(255,200,0)),'orm')).decode()},'scalars':dict(NEW_SCALARS)}}
        _,folder,_=f.b.publish(f.w,f.m)
        cli=f.root/'fake fnvtool';cli.write_text('''#!/usr/bin/env python3
import sys,json
if '--help' in sys.argv:print('Usage: pbr check <folder> or pbr list --data <Data>');sys.exit(0)
if sys.argv[2]=='check':
 print(json.dumps({'schema':'fnv.pbr.check/1','ok':False,'totals':{'errors':1,'warnings':0,'gpu_bytes_estimate':4096},'findings':[{'level':'error','path':'test','message':'test finding'}]}));sys.exit(1)
print(json.dumps({'schema':'fnv.pbr.listing/1','mount':{},'sets':[{}]}))
''');cli.chmod(0o755)
        r=inspect(f.b,f.w,f.m,str(cli),listing=True);self.assertFalse(r['ok']);self.assertIn('1 errors',r['status']);self.assertIn('1 sets',r['status']);self.assertIn('test finding',Path(r['log']).read_text());self.assertTrue(folder.exists())
        skipped=inspect(f.b,f.w,f.m,None);self.assertIsNone(skipped['ok']);self.assertIn('skipped',skipped['status'])
        self.assertEqual(cli_path({'nvforever_cli':str(cli)}),str(cli))

class StudioCalibrationTests(unittest.TestCase):
    def test_draft_calibration_preserves_existing_maps(self):
        from app import App
        from pbr_materials_ui import open_studio
        from unittest.mock import patch
        import tempfile
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            app=App(Path(d)/'settings.json')
            try:
                s=open_studio(app);s.new();s.diffuse.set('textures/vehicle/test.dds');s.resolution.set('256');s.auto_orbit.set(False)
                normal=encode(Image.new('RGB',(32,32),(128,128,255)),'normal');height=encode(Image.new('RGB',(32,32),(128,128,128)),'height');orm=encode(Image.new('RGB',(32,32),(125,50,200)),'orm')
                s.albedo=encode_dds(Image.new('RGB',(32,32),(130,70,30)));s.procedural_source=False;s.include_color.set(True);s.maps={'normal':normal,'height':height,'orm':orm};s.update_labels()
                with patch('pbr_materials_ui.messagebox.askyesno',return_value=True):s.calibrate_weathered()
                self.assertEqual(s.maps['normal'],normal);self.assertEqual(s.maps['height'],height);self.assertNotEqual(s.maps['orm'],orm);self.assertFalse(s.generate.get());self.assertEqual(s.scalar['metal_gain'].get(),1.);self.assertEqual(s.scalar['parallax_depth'].get(),0.);self.assertFalse(app.world.pbr_materials)
                with Image.open(io.BytesIO(s.maps['orm'])) as im:self.assertLess(abs(im.convert('RGB').getpixel((20,20))[0]-125),12)
                s.save();self.assertIn(stem(s.diffuse.get()),app.world.pbr_materials)
            finally:app.destroy()
