import base64, json, tempfile, unittest, zipfile, os
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from core import World, export_archive
from meshes import MeshLibrary
from multiworld import add,switch
from ftt.materials.texture_import import encode_dds
from ftt.materials.global_textures import catalog, GROUPS, TITLE
import texture_packs as packs
import test_nvforever_playtest
import test_regular_install
import test_location_workspace

P='textures/architecture/test.dds'
Q='textures/architecture/untouched.dds'
def dds(c):return encode_dds(Image.new('RGBA',(16,16),c))

def create_pack(root,library,label,raw,extra=None):
    src=root/(label+'.zip')
    with zipfile.ZipFile(src,'w') as z:
        z.writestr('Wrapper/Data/Textures/Architecture/Test.DDS',raw)
        if extra:z.writestr('Wrapper/Data/'+Q,extra)
        z.writestr('Wrapper/readme.txt','example')
    return packs.import_pack(src,library)

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.lib=self.root/'library';self.a=dds((255,0,0,255));self.b=dds((0,0,255,255))
    def test_layer_resolution_persistence(self):
        x=create_pack(self.root,self.lib,'First',self.a);y=create_pack(self.root,self.lib,'Second',self.b,self.a)
        w=World(size=1,texture_packs=[x,y]);w.validate();p=self.root/'p.ftt';w.save(p);w=World.load(p);self.assertEqual(w.texture_packs,[x,y]);w=add(w,'Other','OtherWorld',1,relief=0);w=switch(w,0);self.assertEqual(w.texture_packs,[x,y]);data=self.root/'Data';data.mkdir()
        with patch('texture_packs.library_root',return_value=self.lib):
            l=MeshLibrary.for_project(data,w);self.assertEqual(l.read_asset(P),self.b);self.assertIn(P,catalog(l,GROUPS[5]));w.global_textures={P:base64.b64encode(self.a).decode()};l=MeshLibrary.for_project(data,w);self.assertEqual(l.read_asset(P),self.a);self.assertEqual((self.lib/y/P).read_bytes(),self.b)
    def test_unsafe_and_duplicate_paths(self):
        for names in [('../textures/a.dds',),('textures/a.dds','Textures/A.DDS'),('a/textures/a.dds','b/textures/b.dds')]:
            f=self.root/'bad.zip'
            with zipfile.ZipFile(f,'w') as z:
                for name in names:z.writestr(name,self.a)
            with self.assertRaises(ValueError):packs.import_pack(f,self.lib)
        self.assertEqual(list(self.lib.iterdir()),[])
    def test_folder_and_hash(self):
        src=self.root/'Textures';f=src/'architecture'/'test.dds';f.parent.mkdir(parents=True);f.write_bytes(self.a);n=packs.import_pack(src,self.lib);self.assertEqual((self.lib/n/P).read_bytes(),self.a);(self.lib/n/P).write_bytes(self.b)
        with self.assertRaisesRegex(ValueError,'modified'):packs.manifest(self.lib/n,verify=True)
    def test_direct_layers_use_live_order_and_data_root(self):
        home=self.root/'home';mods=home/'mods';mods.mkdir(parents=True)
        for n in ('First','Second','Off','Unlisted'):(mods/n).mkdir()
        (mods/'First'/'Data').mkdir();(home/'mod-order.txt').write_text('+Second\n- Off\n+First\n');(home/'modlist.txt').write_text('+Off\n')
        args=packs.engine_layer_args(home);self.assertEqual(args[1::2],[str(mods/'First'/'Data'),str(mods/'Second'),str(mods/'Unlisted')])

class DeploymentTests(unittest.TestCase):
    setUp=test_nvforever_playtest.DirectTests.setUp
    def test_pack_copy_order_and_project_only_export(self):
        lib=self.root/'library';a=dds((255,0,0,255));b=dds((0,255,0,255));x=create_pack(self.root,lib,'One',a);y=create_pack(self.root,lib,'Two',b,a);self.w.texture_packs=[x,y];self.w.global_textures={P:base64.b64encode(a).decode()}
        with patch('texture_packs.library_root',return_value=lib):
            report,folder,plugin=self.b.publish(self.w,self.m)
            self.assertEqual((folder/P).read_bytes(),a);self.assertEqual((folder.parent/y/P).read_bytes(),b);self.assertEqual((folder.parent/y/Q).read_bytes(),a)
            self.assertEqual((self.home/'mod-order.txt').read_text().splitlines(),['+'+folder.name,'+'+y,'+'+x]);self.assertEqual(packs.engine_layer_args(self.home)[1::2],[str(folder.parent/x),str(folder.parent/y),str(folder)])
            self.assertEqual(json.loads((folder/'.nvfmt-owner.json').read_text())['texture_packs'],[x,y]);self.assertEqual(report['texture_pack_dependencies'],[x,y]);self.b.publish(self.w,self.m)
            out=self.root/'out.zip';export_archive(self.w,self.m,out)
            with zipfile.ZipFile(out) as z:self.assertEqual(z.read(P),a);self.assertNotIn(Q,z.namelist())
            self.w.texture_packs=[x];self.b.publish(self.w,self.m);self.assertIn('-'+y,(self.home/'mod-order.txt').read_text());self.assertNotIn(str(folder.parent/y),packs.engine_layer_args(self.home))
            self.b.disable(self.w,self.m);self.assertNotIn(str(folder),packs.engine_layer_args(self.home))
    def test_rollback_pack_files(self):
        lib=self.root/'library';x=create_pack(self.root,lib,'One',dds((255,0,0,255)));self.w.texture_packs=[x];real=os.replace
        def fail(src,dst):
            if Path(dst)==self.home/'plugins.txt':raise OSError('test failure')
            return real(src,dst)
        with patch('texture_packs.library_root',return_value=lib),patch('mo2_resources.os.replace',side_effect=fail),self.assertRaisesRegex(OSError,'test failure'):self.b.publish(self.w,self.m)
        self.assertFalse((self.home/'mods'/x).exists())

class NormalTests(unittest.TestCase):
    setUp=test_regular_install.RegularInstallTests.setUp
    def test_normal_order(self):
        lib=self.root/'library';x=create_pack(self.root,lib,'Pack',dds((255,0,0,255)));self.w.texture_packs=[x];(self.mods/'Unlisted').mkdir();(self.home/'mod-order.txt').write_text('-Other\n+Disabled\n')
        with patch('texture_packs.library_root',return_value=lib):
            _,folder,_=self.b.publish(self.w,self.m)
        rows=(self.home/'mod-order.txt').read_text().splitlines();self.assertEqual(rows[:2],['+'+folder.name,'+'+x]);self.assertIn('-Other',rows);self.assertIn('+Disabled',rows);self.assertIn('+Unlisted',rows);self.assertEqual(packs.engine_layer_args(self.home)[-2:],['--mod-layer',str(folder)])

class EditorTests(unittest.TestCase):
    setUp=test_location_workspace.IntegratedLocations.setUp
    def test_pack_editor_reset_to_pack(self):
        from ftt.materials.global_texture_ui import open_editor
        from ftt.materials.texture_pack_ui import open_packs
        a=self.a;root=a.game_master.path.parent;lib=root/'packs';raw=dds((255,0,0,255));changed=dds((0,0,255,255));n=create_pack(root,lib,'Pack',raw);a.world.texture_packs=[n]
        with patch('texture_packs.library_root',return_value=lib):
            d=open_packs(a);a.update();win=open_editor(a,pack_only=True);a.update();self.assertEqual(win.path,P);self.assertEqual(win.raw,raw);win.save(P,changed,a.world.global_textures);self.assertEqual(win.raw,changed);win.save(P,None,a.world.global_textures);self.assertEqual(win.raw,raw);self.assertEqual((lib/n/P).read_bytes(),raw);win.destroy();d.destroy();self.assertFalse(self.errors)
