import unittest
from unittest.mock import patch
import numpy as np
from ftt.materials.pbr_creator import lifted_base, render

class CalibrationTests(unittest.TestCase):
    def test_metal_lift_preserves_hue_and_caps(self):
        base=np.array([[.12,.06,.03],[.8,.4,.2],[0,0,0]])
        lifted=lifted_base(base,np.ones((3,1)),12)
        np.testing.assert_allclose(lifted,[[1,.5,.25],[1,.5,.25],[0,0,0]])
        np.testing.assert_allclose(lifted_base(base,np.zeros((3,1)),12),base)
        np.testing.assert_allclose(lifted_base(base,np.ones((3,1)),1),base)
        np.testing.assert_allclose(lifted_base(base,np.full((3,1),.5),12),(base+lifted)/2)
    def test_render_gain_only_affects_metal(self):
        maps={'albedo':np.full((16,16,3),.25,np.float32),'orm':np.tile([1,.7,1],(16,16,1)).astype(np.float32)}
        a=np.asarray(render(maps,{'metal_gain':1},size=96,lighting='Outdoor')).astype(float)
        b=np.asarray(render(maps,{'metal_gain':12},size=96,lighting='Outdoor')).astype(float)
        self.assertGreater(b[35:60,35:60].mean(),a[35:60,35:60].mean()+30)
        maps['orm'][...,2]=0
        self.assertEqual(render(maps,{'metal_gain':1},size=96).tobytes(),render(maps,{'metal_gain':40},size=96).tobytes())
    def test_zero_reflectance_dielectric_no_grazing_boost(self):
        maps={'albedo':np.zeros((16,16,3),np.float32),'orm':np.tile([1,.1,0],(16,16,1)).astype(np.float32)}
        img=np.asarray(render(maps,{'reflectance':0},size=96))
        self.assertEqual(img[45,48].max(),0)
        self.assertEqual(img[45,84].max(),0)

class DiagnosticLaunchTests(unittest.TestCase):
    def test_view_scoped_to_direct_launch(self):
        from test_nvforever_playtest import DirectTests
        f=DirectTests();f.setUp();self.addCleanup(f.doCleanups);f.b.publish(f.w,f.m)
        with patch('nvforever_playtest.idle'),patch.dict('os.environ',{'NVF_PBR_VIEW':'height'}),patch('nvforever_playtest.subprocess.Popen') as spawn:
            _,log,_=f.b.launch(f.w,f.m,'engine',pbr_view='metallic')
            self.assertEqual(spawn.call_args.kwargs['env']['NVF_PBR_VIEW'],'metallic')
            self.assertIn('PBR view: metallic',log.read_text())
            f.b.launch(f.w,f.m,'launcher');self.assertNotIn('NVF_PBR_VIEW',spawn.call_args.kwargs['env'])
            with self.assertRaises(ValueError):f.b.launch(f.w,f.m,'launcher',pbr_view='metallic')
            with self.assertRaises(ValueError):f.b.launch(f.w,f.m,'engine',pbr_view='invalid')
