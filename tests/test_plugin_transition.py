import unittest, shutil, json, base64
from pathlib import Path
from core import Master, World, walk
from nvforever_playtest import DirectPlaytest
import test_native_deployment_safety as deployment
import test_npc_design as npc_design_tests

class TransitionTests(unittest.TestCase):
    def setUp(self):
        f=npc_design_tests.NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);self.root=f.root
        self.data=self.root/'game'/'Data';self.data.mkdir(parents=True);shutil.copy2(f.m.path,self.data/'FalloutNV.esm')
        self.m=Master(self.data/'FalloutNV.esm');self.w=World(size=1);self.story=f.w.narrative;self.home=self.root/'settings'/'test';self.b=DirectPlaytest(self.home,self.data,'','')
    files=deployment.DeploymentTests.files
    fail_activation=deployment.DeploymentTests.fail_activation
    def first(self):
        from ftt.materials.global_textures import TITLE
        from ftt.materials.texture_import import encode_dds
        from PIL import Image
        self.w.global_textures={TITLE:base64.b64encode(encode_dds(Image.new('RGBA',(32,32),(20,50,80,255)))).decode()}
        _,folder,plugin=self.b.publish(self.w,self.m);self.assertTrue(plugin.endswith('.esm'))
        save=self.home/'saves'/'first.fos';save.parent.mkdir();save.write_bytes(b'old save');self.w.narrative=self.story
        return folder,plugin,save
    def test_npc_transition_and_sticky_identity(self):
        folder,old,save=self.first();oldbytes=(folder/old).read_bytes();oldmanifest=(folder/'.nvfmt-owner.json').read_bytes();new=old[:-3]+'esp';self.assertEqual(self.b.transition_info(self.w),(old,new));self.w.global_textures={}
        report,folder,plugin=self.b.publish(self.w,self.m);self.assertEqual(plugin,new);self.assertFalse((folder/old).exists());self.assertTrue(any(r.typ=='NPC_' for r in walk((folder/plugin).read_bytes())))
        archive=Path(report['previous_build_archive']);self.assertEqual((archive/old).read_bytes(),oldbytes);self.assertEqual((archive/'.nvfmt-owner.json').read_bytes(),oldmanifest)
        for name in json.loads(oldmanifest)['assets']:self.assertTrue((archive/name).is_file());self.assertFalse((folder/name).exists())
        self.assertIn(old,(archive/'activation/plugins.txt').read_text());self.assertNotIn(old,(self.home/'plugins.txt').read_text());self.assertIn(new,(self.home/'plugins.txt').read_text());self.assertEqual(save.read_bytes(),b'old save');self.assertIsNone(self.b.transition_info(self.w));self.assertEqual(self.b.build_status(self.w,self.m)['plugin'],new)
        self.w.narrative={};self.assertEqual(self.b.publish(self.w,self.m)[2],new);self.assertEqual(len(list((self.home/'ftt-previous-builds').iterdir())),1)
    def test_failed_migration_rolls_back(self):
        self.first();before=self.files();self.fail_activation(lambda:self.b.publish(self.w,self.m));self.assertEqual(self.files(),before);self.assertFalse(list(self.home.glob('nvfmt-rollback-*')))
    def test_unowned_destination_refused(self):
        folder,old,_=self.first();(folder/(old[:-3]+'esp')).write_bytes(b'other');before=self.files()
        with self.assertRaisesRegex(ValueError,'second plugin'):self.b.publish(self.w,self.m)
        self.assertEqual(self.files(),before)
    def test_modified_old_plugin_refused(self):
        folder,old,_=self.first();(folder/old).write_bytes(b'modified');before=self.files()
        with self.assertRaisesRegex(ValueError,'externally'):self.b.publish(self.w,self.m)
        self.assertEqual(self.files(),before)
