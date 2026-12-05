import base64, io, json, tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image
from ftt.materials.pbr_creator import bake, make_maps, prepare, render, PRESETS
from pbr_library import Library, write_pack, read_pack, project_copy
from ftt.materials.pbr_materials import stem, merge_assets, inspect_dds
from core import World,export_archive
from storage_stats import measure

class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args=('Steel',*PRESETS['Steel'])
        cls.albedo,cls.maps=bake(256,args)
        cls.entry={'diffuse':'textures/clutter/metal.dds','albedo':base64.b64encode(cls.albedo).decode(),'maps':{k:base64.b64encode(v).decode() for k,v in cls.maps.items()},'scalars':{'roughness_scale':1.0}}
    def test_generator_and_live_preview(self):
        for k,v in self.maps.items():self.assertEqual(inspect_dds(v,k)[:2],(256,256))
        prepared=prepare(self.albedo,self.maps)
        a=render(prepared,{'roughness_scale':.4},size=128);b=render(prepared,{'roughness_scale':1.8},size=128);c=render(prepared,angle=-70,size=128)
        self.assertNotEqual(a.tobytes(),b.tobytes());self.assertNotEqual(a.tobytes(),c.tobytes())
        self.assertEqual(render(prepared,shape='Plane',size=128).size,(128,128))
    def test_library_and_pack(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);lib=Library(root/'library');a=lib.save('Steel',self.entry);b=lib.save('Stone',self.entry)
            p=root/'share.zip';write_pack(p,[lib.get(a),lib.get(b)])
            self.assertEqual(read_pack(p),[('Steel',self.entry),('Stone',self.entry)])
            with zipfile.ZipFile(p) as z:
                self.assertEqual(len(z.namelist()),11)
                for i in range(2):
                    with Image.open(io.BytesIO(z.read(f'materials/{i:03d}/preview.png'))) as im:self.assertEqual((im.format,im.size),('PNG',(384,384)))
            other=Library(root/'other');self.assertEqual(len(other.import_pack(p)),2);self.assertEqual(len(other.list()[0]),2)
            lib.remove(a);self.assertEqual(len(lib.list()[0]),1)
            with zipfile.ZipFile(p,'a') as z:z.writestr('../bad.exe',b'x')
            with self.assertRaises(ValueError):read_pack(p)
            self.assertFalse((root/'bad.exe').exists())
    def test_project_payload_and_independence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);lib=Library(root/'lib');k=lib.save('Steel',self.entry);name,e=lib.get(k)
            target='textures/architecture/test.dds';copy=project_copy(e,target,True);w=World(size=1,pbr_materials={stem(target):copy});lib.remove(k)
            p=root/'p.ftt';w.save(p);loaded=World.load(p);self.assertEqual(loaded.pbr_materials,w.pbr_materials)
            # Physical dedup may share identical assets; our sample maps are distinct.
            self.assertEqual(dict(measure(p).categories)['PBR materials'],len(self.albedo)+sum(map(len,self.maps.values())))
            assets={};merge_assets(loaded,assets);self.assertEqual(assets[target],self.albedo);self.assertEqual(assets[stem(target)+'_orm.dds'],self.maps['orm'])
            no_color=project_copy(e,'textures/a.tga',False);self.assertNotIn('albedo',no_color);self.assertIn('albedo',e)
            with self.assertRaises(ValueError):project_copy(e,'textures/a.tga',True)
    def test_ui_live_library(self):
        from app import App
        from pbr_materials_ui import open_studio
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json');self.addCleanup(a.destroy);a.update();s=open_studio(a);s.new();s.material_name.set('Custom Steel');s.preset.set('Steel');s.set_preset();s.resolution.set('256');s.redraw_preview();self.assertIsNotNone(s.live_photo)
            s.save_library();self.assertEqual(len(s.library.list()[0]),1);self.assertEqual(a.world.pbr_materials,{})
            s.diffuse.set('textures/clutter/target.dds');s.include_color.set(True);s.save();self.assertIn(stem(s.diffuse.get()),a.world.pbr_materials);s.destroy()

    def test_default_preview_and_spin_cleanup(self):
        from app import App
        from pbr_materials_ui import open_studio
        from unittest.mock import patch
        import time
        with tempfile.TemporaryDirectory() as d,patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);self.assertEqual(s.shape.get(),'Torus');self.assertTrue(s.auto_orbit.get());self.assertIsNotNone(s.spin_job)
                with patch.object(s,'redraw_preview',return_value=None):
                    deadline=time.monotonic()+.25
                    while time.monotonic()<deadline:a.update();time.sleep(.005)
                self.assertGreater(s.orbit_yaw,0);s.auto_orbit.set(False);s.toggle_spin();self.assertIsNone(s.spin_job)
                s.auto_orbit.set(True);s.toggle_spin();s.destroy();self.assertIsNone(s.spin_job)
            finally:a.destroy()
