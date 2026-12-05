import os, unittest, shutil
from pathlib import Path
from unittest.mock import patch
from core import World, Master
from nvforever_playtest import DirectPlaytest, test_home as project_test_home
import test_core

class DirectTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root
        self.data=self.root/'game'/'Data';self.data.mkdir(parents=True);shutil.copy2(f.m.path,self.data/'FalloutNV.esm')
        self.m=Master(self.data/'FalloutNV.esm');self.w=World(size=1);self.home=self.root/'settings'/'native test';self.exe=self.root/'fake launcher';self.exe.write_text('#!/usr/bin/env python3\nimport os,pathlib\np=pathlib.Path(os.environ["NVFOREVER_HOME"])\nprint((p/"plugins.txt").read_text())\n');self.exe.chmod(0o755)
        self.b=DirectPlaytest(self.home,self.data,str(self.exe),str(self.exe))
    def test_full_publish_launch_update(self):
        original=(self.data/'FalloutNV.esm').read_bytes();r,folder,plugin=self.b.publish(self.w,self.m)
        self.assertEqual(r['plugins'],['FalloutNV.esm',plugin]);self.assertTrue((folder/plugin).is_file());self.assertEqual((self.home/'modlist.txt').read_text(),'+'+folder.name+'\n');self.assertEqual((self.home/'plugins.txt').read_text(),f'*FalloutNV.esm\n*{plugin}\n')
        self.assertIn(str(self.data.parent),(self.home/'NVForever.ini').read_text());self.assertEqual((self.data/'FalloutNV.esm').read_bytes(),original);self.assertEqual(list(self.data.iterdir()),[self.data/'FalloutNV.esm'])
        (self.home/'NVForever.ini').write_text((self.home/'NVForever.ini').read_text()+'\n[Settings]\nfoo=1\n');self.b.publish(self.w,self.m);self.assertIn('foo=1',(self.home/'NVForever.ini').read_text())
        with patch('nvforever_playtest.subprocess.Popen') as spawn,patch('nvforever_playtest.idle'):
            proc,log,plugins=self.b.launch(self.w,self.m);args=spawn.call_args
            self.assertEqual(args.args[0],[str(self.exe)]);self.assertEqual(args.kwargs['env']['NVFOREVER_HOME'],str(self.home));self.assertNotIn('NVFOREVER_DATA',args.kwargs['env']);self.assertFalse(args.kwargs['shell']);self.assertTrue(log.is_file())
        if os.name!='nt':
            proc,log,_=self.b.launch(self.w,self.m);self.assertEqual(proc.wait(timeout=5),0);self.assertIn('*'+plugin,log.read_text())
    def test_modified_plugin(self):
        _,folder,plugin=self.b.publish(self.w,self.m);(folder/plugin).write_bytes(b'foreign')
        with self.assertRaisesRegex(ValueError,'externally'):self.b.publish(self.w,self.m)
        with self.assertRaisesRegex(ValueError,'externally'):self.b.launch(self.w,self.m)
    def test_foreign_home(self):
        self.home.mkdir(parents=True);(self.home/'foreign.txt').touch()
        with self.assertRaisesRegex(ValueError,'not owned'):self.b.publish(self.w,self.m)
    def test_game_root_protection(self):
        with self.assertRaisesRegex(ValueError,'separate'):DirectPlaytest(self.data/'test',self.data,'','').prepare()
        self.assertFalse((self.data/'test').exists())
    def test_process_guard_and_missing_exe(self):
        with patch('nvforever_playtest.idle',side_effect=ValueError('running')):
            with self.assertRaisesRegex(ValueError,'running'):self.b.publish(self.w,self.m)
        with self.assertRaisesRegex(ValueError,'executable'):DirectPlaytest(self.home,self.data,'','').executable('launcher')
        self.assertFalse(self.home.exists())
    def test_project_home_stability(self):
        p=self.root/'settings.json';a=self.root/'a.ftt';b=self.root/'b.ftt';self.assertNotEqual(project_test_home(p,a),project_test_home(p,b));self.assertEqual(project_test_home(p,a),project_test_home(p,a.resolve()))
    def test_additional_mod_not_silently_activated(self):
        _,folder,plugin=self.b.publish(self.w,self.m);(folder.parent/'Other').mkdir()
        with self.assertRaisesRegex(ValueError,'Additional mod'):self.b.launch(self.w,self.m)
    def test_full_resource_install_and_cleanup(self):
        import base64
        from PIL import Image
        from ftt.materials.texture_import import encode_dds
        from ftt.materials.global_textures import TITLE
        raw=encode_dds(Image.new('RGBA',(32,32),(20,50,80,255)))
        self.w.global_textures={TITLE:base64.b64encode(raw).decode()}
        r,folder,plugin=self.b.publish(self.w,self.m)
        self.assertEqual(r['published_resources'],1);self.assertEqual((folder/TITLE).read_bytes(),raw)
        self.assertFalse((self.data/TITLE).exists())
        self.w.global_textures={};r,folder,plugin=self.b.publish(self.w,self.m)
        self.assertEqual(r['removed_resources'],1);self.assertFalse((folder/TITLE).exists())
    def test_native_gui(self):
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(self.root/'settings.json')
            try:
                a.geometry('1100x650');a.update();a.shell.publish_button.invoke();a.update();d=a.native_playtest_window;self.assertTrue(d.winfo_ismapped());self.assertIs(a.playtest_dialog(),d)
            finally:a.destroy()
