from release_check import ROOT
import base64, tempfile, unittest
from pathlib import Path
import numpy as np
from ftt.materials.pbr_creator import PRESETS, LIGHTING, SHAPES, make_maps, render, bake, prepare
from pbr_library import Library, write_pack, read_pack
from ftt.materials.pbr_materials import inspect_dds

class QualityTests(unittest.TestCase):
    def test_all_presets_are_deterministic_finite(self):
        for name, args in PRESETS.items():
            with self.subTest(name=name):
                a=make_maps(96,name,*args); b=make_maps(96,name,*args)
                for key in a:
                    self.assertTrue(np.isfinite(a[key]).all())
                    self.assertTrue(np.array_equal(a[key],b[key]))
                    self.assertTrue(((a[key]>=0)&(a[key]<=1)).all())
    def test_chrome_and_lighting(self):
        m=make_maps(128,'Chrome',*PRESETS['Chrome']);self.assertEqual(float(m['orm'][0,0,2]),1.)
        self.assertLess(float(m['orm'][0,0,1]),.1)
        ims=[render(m,size=128,lighting=light).tobytes() for light in LIGHTING];self.assertEqual(len(set(ims)),len(LIGHTING))
        im=np.asarray(render(m,size=128));self.assertGreater(int(im[32:96,32:96].max())-int(im[32:96,32:96].min()),100)
        shapes=[render(m,size=128,shape=shape).tobytes() for shape in SHAPES];self.assertEqual(len(set(shapes)),len(SHAPES))
        self.assertNotEqual(render(m,size=128,exposure=.4).tobytes(),render(m,size=128,exposure=2).tobytes())
    def test_glass_preview_is_not_exported(self):
        m=make_maps(128,'Tinted glass (opaque)',*PRESETS['Tinted glass (opaque)'])
        self.assertNotEqual(render(m,size=128).tobytes(),render(m,size=128,glass_study=True).tobytes())
        self.assertEqual(render(m,size=128,shape='Plane').tobytes(),render(m,size=128,shape='Plane',glass_study=True).tobytes())
        self.assertTrue(np.all(m['orm'][...,2]==0))
    def test_thumbnail_and_pack_compatibility(self):
        a,m=bake(256,('Chrome',*PRESETS['Chrome']));e={'diffuse':'textures/test.dds','albedo':base64.b64encode(a).decode(),'maps':{k:base64.b64encode(v).decode() for k,v in m.items()},'scalars':{}}
        with tempfile.TemporaryDirectory() as d:
            lib=Library(Path(d));key=lib.save('Chrome',e);self.assertEqual(lib.get(key),('Chrome',e));self.assertEqual(lib.thumbnail(key).size,(44,44))
    def test_bundled_examples(self):
        path=ROOT.joinpath('FTT_PBR_Example_Materials_v2.zip')
        entries=read_pack(path);self.assertEqual(set(n for n,e in entries),set(PRESETS))
        for n,e in entries:
            for k,v in e['maps'].items():self.assertEqual(inspect_dds(base64.b64decode(v),k)[:2],(512,512))
if __name__=='__main__':unittest.main()
