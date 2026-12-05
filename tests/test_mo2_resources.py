import json, unittest, zipfile, os
from unittest.mock import patch
from core import World, export_archive
from mo2 import Connection
from ftt.projects.project_characters import capture, key, enc
import test_project_characters

class ResourcePublishTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        root=f.root;mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch()
        (profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n')
        self.c=Connection(str(exe),str(mods),str(profile));self.w=World(size=1)
        f.c.shape_values={'Waist':40};self.w.project_characters[key(f.c)]=capture(f.c)
        self.assertFalse(self.w.project_characters[key(f.c)]['error'])
    def publish(self):return self.c.publish(self.w,self.f.m)
    def contents(self,folder):return {str(p.relative_to(folder)):p.read_bytes() for p in folder.rglob('*') if p.is_file()}
    def test_archive_parity_and_cleanup(self):
        report,folder,plugin=self.publish();self.assertGreater(report['published_resources'],0)
        archive=self.f.root/'mod.zip';export_archive(self.w,self.f.m,archive)
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():self.assertEqual((folder/name).read_bytes(),z.read(name))
        marker=folder/'.nvfmt-owner.json';old=json.loads(marker.read_text())['assets'];self.assertTrue(old)
        (folder/'meta.ini').write_text('keep me');self.c.activate(self.w)
        self.f.c.shape_values={};self.f.c.individual_body=False;self.f.c.replace(next(r for r in self.f.c.resources if r.editable),self.f.raw)
        self.w.project_characters[key(self.f.c)]=capture(self.f.c);r,_,_=self.publish();new=json.loads(marker.read_text())['assets']
        self.assertGreater(r['removed_resources'],0)
        for name in old.keys()-new.keys():self.assertFalse((folder/name).exists())
        self.assertEqual((folder/'meta.ini').read_text(),'keep me');self.assertEqual(self.c.status(self.w)[:2],(True,True))
    def test_unchanged_resources_not_rewritten(self):
        _,folder,_=self.publish();manifest=json.loads((folder/'.nvfmt-owner.json').read_text());paths=[folder/name for name in manifest['assets']]
        for p in paths:os.utime(p,ns=(1000000000,1000000000))
        self.publish();self.assertTrue(paths);self.assertTrue(all(p.stat().st_mtime_ns==1000000000 for p in paths))
        p=paths[0];raw=p.read_bytes();p.unlink();self.publish();self.assertEqual(p.read_bytes(),raw)
    def test_external_change_and_activation(self):
        _,folder,plugin=self.publish();p=next(iter(json.loads((folder/'.nvfmt-owner.json').read_text())['assets']));(folder/p).write_bytes(b'external');old=(folder/plugin).read_bytes()
        with self.assertRaisesRegex(ValueError,'changed externally'):self.publish()
        with self.assertRaisesRegex(ValueError,'changed externally'):self.c.activate(self.w)
        self.assertEqual((folder/plugin).read_bytes(),old);self.assertEqual((folder/p).read_bytes(),b'external')
    def test_failed_build_retains_files(self):
        _,folder,plugin=self.publish();before=self.contents(folder);self.w.project_characters[key(self.f.c)]['error']='bad mesh'
        with self.assertRaisesRegex(ValueError,'bad mesh'):self.publish()
        self.assertEqual(before,self.contents(folder))
    def test_unowned_collision(self):
        _,folder,_=self.publish();name='textures/unowned.dds';p=folder/name;p.parent.mkdir(exist_ok=True);p.write_bytes(b'keep')
        self.w.project_characters[key(self.f.c)]['assets'][name]=enc(b'new')
        with self.assertRaisesRegex(ValueError,'Unowned resource'):self.publish()
        self.assertEqual(p.read_bytes(),b'keep')
    def test_rollback(self):
        _,folder,plugin=self.publish();before=self.contents(folder);original=os.replace
        self.w.project_characters[key(self.f.c)]['assets']['textures/new.dds']=enc(b'new')
        def fail(src,dst):
            if str(src).endswith('/owner.json'):raise OSError('simulated disk failure')
            return original(src,dst)
        with patch('mo2_resources.os.replace',side_effect=fail):
            with self.assertRaisesRegex(OSError,'simulated disk failure'):self.publish()
        self.assertEqual(before,self.contents(folder))
    def test_unsafe_path(self):
        self.publish();self.w.project_characters[key(self.f.c)]['assets']['textures/con.dds']=enc(b'unsafe')
        with self.assertRaisesRegex(ValueError,'Unsafe resource path'):self.publish()
    def test_symlink_guard(self):
        _,folder,_=self.publish();outside=self.f.root/'outside';outside.mkdir();(folder/'textures').mkdir(exist_ok=True)
        (folder/'textures/link').symlink_to(outside,target_is_directory=True)
        self.w.project_characters[key(self.f.c)]['assets']['textures/link/new.dds']=enc(b'new')
        with self.assertRaisesRegex(ValueError,'Unsafe mod file path'):self.publish()
        self.assertFalse((outside/'new.dds').exists())
    def test_previous_plugin_only_manifest(self):
        from core import export
        self.w.project_characters={};self.w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        _,folder,plugin=self.publish();self.assertTrue(plugin.endswith('.esp'))
        marker=folder/'.nvfmt-owner.json';owner=json.loads(marker.read_text());owner.pop('assets');marker.write_text(json.dumps(owner))
        self.w.project_characters[key(self.f.c)]=capture(self.f.c);report,new_folder,new_plugin=self.publish()
        self.assertEqual((folder,plugin),(new_folder,new_plugin));self.assertGreater(report['published_resources'],0)
    def test_multiworld_and_missing_resource_repair(self):
        from multiworld import add
        self.w=add(self.w,'Other','OtherWorld',1);_,folder,plugin=self.publish()
        manifest=json.loads((folder/'.nvfmt-owner.json').read_text());name=next(iter(manifest['assets']));p=folder/name;data=p.read_bytes();p.unlink()
        self.publish();self.assertEqual(p.read_bytes(),data)
        from core import walk
        self.assertEqual(sum(r.typ=='WRLD' for r in walk((folder/plugin).read_bytes())),2)
