import unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_location_workspace import IntegratedLocations
from test_global_textures import image,PIP
from test_material_brush import material
from test_gpu import textured_nif
from asset_workshop import ModelCopy
from pbr_library import Library
from ftt.materials.pbr_materials import stem
from ftt.materials.global_textures import TITLE,GROUPS,commit
from ftt.materials.global_material_paint import find_model,saved_material
from meshes import MeshLibrary
from core import World,export_archive

class GlobalMaterialTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def fixture(self,path,model=None):
        a=self.a;root=a.game_master.path.parent;raw=image((180,35,20,128));p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        if model:
            f=root/model;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(ModelCopy(textured_nif()).build({(3,0):path}))
        Library(Path(a.preferences_path).parent/'MaterialLibrary').save('Example',material())
        return root,raw
    def stamp(self,p):
        # Use actual material mask document and UI Apply completion.
        from ftt.materials.material_layers import doc_from_mask
        p.doc=doc_from_mask(Image.new('L',p.brush.size,255));p.live_doc=p.doc;p.saved_revision=-1
        p.rebind();p.apply();p.job.result(timeout=15);p.finish_apply();self.a.update()
    def test_pipboy_compatibility_and_model(self):
        root,raw=self.fixture(PIP,'meshes/devices/pipboy.nif');self.assertEqual(find_model(MeshLibrary(root),PIP)[0],'meshes/devices/pipboy.nif')
        w=self.a.workflows.explorer('Globals').open_global_texture(group=GROUPS[0]);self.a.update()
        with patch('ftt.materials.global_texture_ui.messagebox.showerror',side_effect=AssertionError('open failed')):p=w.paint_material()
        self.assertIsNotNone(p);self.assertIn('pipboy.nif',p.resource.path);self.assertEqual(p.apply_btn.cget('text'),'Apply Base Color');self.stamp(p)
        self.assertIn(PIP,self.a.world.global_textures);self.assertFalse(self.a.world.pbr_materials);self.assertIn('Base Color saved',p.status.get());self.assertFalse(self.errors)
        out=root/'pip.zip';export_archive(self.a.world,self.a.game_master,out)
        with zipfile.ZipFile(out) as z:
            self.assertIn(PIP,z.namelist());self.assertFalse(any(n.startswith('textures/pbr/') for n in z.namelist()))
        self.assertEqual((root/PIP).read_bytes(),raw);p.destroy();w.destroy()
    def test_eligible_migration_and_layers(self):
        path='textures/clutter/testrock.dds';root,raw=self.fixture(path,'meshes/testrock.nif');a=self.a
        replacement=image((80,90,120,128));commit(a,path,replacement,a.world.global_textures)
        w=a.workflows.explorer('Globals').open_global_texture(path=path);a.update();p=w.paint_material();self.assertIsNotNone(p);self.assertEqual(p.brush.source,replacement);self.stamp(p)
        self.assertNotIn(path,a.world.global_textures);entry=saved_material(a.world.pbr_materials,path);self.assertEqual(set(entry['maps']),{'orm','height','normal'});self.assertTrue(entry['paint_layers']);self.assertEqual(w.tree.set(path,'state'),'PBR')
        save=root/'pbr.ftt';a.world.save(save);loaded=World.load(save);loaded.validate();self.assertEqual(loaded.pbr_materials,a.world.pbr_materials)
        out=root/'pbr.zip';export_archive(loaded,a.game_master,out)
        with zipfile.ZipFile(out) as z:
            self.assertIn(path,z.namelist());self.assertIn(stem(path)+'_orm.dds',z.namelist());self.assertFalse(any('library/example' in n for n in z.namelist()))
        p.destroy();w.destroy();a.undo_action();self.assertIn(path,a.world.global_textures);self.assertFalse(a.world.pbr_materials);a.redo_action()
        w=a.workflows.explorer('Globals').open_global_texture(path=path);p=w.paint_material();self.assertEqual(len(p.brush.layers),1);p.destroy()
        with patch('ftt.materials.global_texture_ui.messagebox.askyesno',return_value=True):w.reset()
        self.assertIsNone(saved_material(a.world.pbr_materials,path));self.assertNotIn(path,a.world.global_textures);w.destroy();self.assertFalse(self.errors)
    def test_logo_flat_compatibility(self):
        root,raw=self.fixture(TITLE);w=self.a.workflows.explorer('Globals').open_global_texture(path=TITLE);p=w.paint_material();self.assertIsNotNone(p);self.assertIn('flat UV preview',p.resource.path);self.stamp(p);self.assertIn(TITLE,self.a.world.global_textures);self.assertFalse(self.a.world.pbr_materials);p.destroy();w.destroy();self.assertFalse(self.errors)

    def test_pc_alias(self):
        pc=PIP.replace('/xbox/','/pc/');root,raw=self.fixture(pc)
        f=root/'meshes/pipboy.nif';f.parent.mkdir(exist_ok=True);f.write_bytes(ModelCopy(textured_nif()).build({(3,0):PIP}))
        found=find_model(MeshLibrary(root),pc);self.assertIsNotNone(found);self.assertEqual(found[1].parts[0][2],pc)
