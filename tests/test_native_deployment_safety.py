import json, os, unittest
from pathlib import Path
from unittest.mock import patch
from nvforever_playtest import launch_identity
import test_nvforever_playtest

class DeploymentTests(unittest.TestCase):
    setUp=test_nvforever_playtest.DirectTests.setUp

    def files(self):
        return {p.relative_to(self.home).as_posix():p.read_bytes() for p in self.home.rglob('*') if p.is_file()}

    def fail_activation(self, function):
        real=os.replace
        def fail(src,dst):
            if Path(dst)==self.home/'plugins.txt' and Path(src).name.startswith('activation-'):
                raise OSError('synthetic activation failure')
            return real(src,dst)
        with patch('mo2_resources.os.replace',side_effect=fail),self.assertRaisesRegex(OSError,'synthetic activation failure'):
            function()

    def test_update_rolls_back_plugin_assets_and_lists(self):
        from ftt.materials.global_textures import TITLE
        from ftt.materials.texture_import import encode_dds
        from PIL import Image
        import base64
        self.b.publish(self.w,self.m);before=self.files();self.w.name='Updated'
        self.w.global_textures={TITLE:base64.b64encode(encode_dds(Image.new('RGBA',(32,32),(20,50,80,255)))).decode()}
        self.fail_activation(lambda:self.b.publish(self.w,self.m))
        self.assertEqual(before,self.files());self.assertFalse(list(self.home.glob('nvfmt-rollback-*')))
        report,folder,plugin=self.b.publish(self.w,self.m);self.assertTrue((folder/TITLE).is_file())
        self.assertEqual(report['published_resources'],1)

    def test_first_publish_failure_leaves_no_deployed_files(self):
        self.fail_activation(lambda:self.b.publish(self.w,self.m))
        self.assertEqual(set(self.files()),{'.ftt-playtest-home.json'})
        self.b.publish(self.w,self.m)

    def test_disable_and_launch_preserve_saves_and_build(self):
        _,folder,plugin=self.b.publish(self.w,self.m);data=(folder/plugin).read_bytes()
        save=self.home/'saves'/'test.fos';save.parent.mkdir();save.write_bytes(b'save')
        self.b.disable(self.w,self.m)
        self.assertEqual((self.home/'modlist.txt').read_text(),'-'+folder.name+'\n')
        self.assertEqual((self.home/'plugins.txt').read_text(),'*FalloutNV.esm\n')
        self.assertNotIn(plugin,(self.home/'loadorder.txt').read_text())
        self.assertEqual((folder/plugin).read_bytes(),data);self.assertEqual(save.read_bytes(),b'save')
        with patch('nvforever_playtest.subprocess.Popen'),patch('nvforever_playtest.idle'):
            _,log,_=self.b.launch(self.w,self.m)
        self.assertEqual(launch_identity(log)['Revision matches'],'True');self.assertIn(plugin,(self.home/'plugins.txt').read_text())
        self.assertEqual(save.read_bytes(),b'save')

    def test_disable_refuses_foreign_and_pending_recovery(self):
        _,folder,plugin=self.b.publish(self.w,self.m);(folder.parent/'other').mkdir()
        with self.assertRaisesRegex(ValueError,'Additional mod'):self.b.disable(self.w,self.m)
        (folder.parent/'other').rmdir();pending=self.home/'nvfmt-rollback-interrupted';pending.mkdir()
        for action in (self.b.disable,self.b.publish,self.b.launch):
            with self.assertRaisesRegex(ValueError,'Unresolved deployment recovery'):action(self.w,self.m)

    def test_build_status_detects_edits(self):
        self.b.publish(self.w,self.m);status=self.b.build_status(self.w,self.m);self.assertEqual(status['built'],status['current'])
        self.w.name='Later edit';status=self.b.build_status(self.w,self.m);self.assertNotEqual(status['built'],status['current'])

    def test_disable_rollback_on_write_error(self):
        self.b.publish(self.w,self.m);before=self.files();real=os.replace
        def fail(src,dst):
            if Path(dst)==self.home/'plugins.txt' and Path(src).parent.name.startswith('ftt-activation-'):
                raise OSError('disable failed')
            return real(src,dst)
        with patch('mo2_resources.os.replace',side_effect=fail),self.assertRaisesRegex(OSError,'disable failed'):
            self.b.disable(self.w,self.m)
        self.assertEqual(before,self.files())
