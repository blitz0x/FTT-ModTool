import unittest, shutil, os
from pathlib import Path
from unittest.mock import patch
from nvforever_install import NormalInstall,normal_home
from core import World,Master
import test_core

class RegularInstallTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.root=f.root
        self.data=self.root/'game'/'Data';self.data.mkdir(parents=True);shutil.copy2(f.m.path,self.data/'FalloutNV.esm')
        self.m=Master(self.data/'FalloutNV.esm');self.w=World(size=1,edid='TestInstall');self.home=self.root/'regular';self.home.mkdir();self.mods=self.home/'mods';self.mods.mkdir()
        self.ini=self.home/'NVForever.ini';self.ini.write_text('[Game]\nPath='+str(self.data.parent)+'\n[Settings]\nfoo=1\n')
        (self.home/'modlist.txt').write_text('# mods\n+Other\n-Disabled\n');(self.mods/'Other').mkdir();(self.mods/'Disabled').mkdir()
        (self.home/'plugins.txt').write_text('# plugins\n*FalloutNV.esm\n*Other.esp\nDisabled.esp\n');(self.home/'loadorder.txt').write_text('FalloutNV.esm\nOther.esp\nDisabled.esp\n')
        (self.home/'saves').mkdir();(self.home/'saves'/'save.ess').write_bytes(b'keep')
        self.b=NormalInstall(self.home,self.data,'','')
    def test_install_update_disable(self):
        ini=self.ini.read_bytes();data=(self.data/'FalloutNV.esm').read_bytes();r,folder,plugin=self.b.publish(self.w,self.m)
        self.assertEqual(plugin,'TestInstall.esm');self.assertTrue((folder/plugin).exists());self.assertEqual((self.home/'plugins.txt').read_text(),'# plugins\n*FalloutNV.esm\n*TestInstall.esm\n*Other.esp\nDisabled.esp\n');self.assertEqual((self.home/'modlist.txt').read_text(),'# mods\n+Other\n-Disabled\n+'+folder.name+'\n')
        self.b.publish(self.w,self.m);self.assertEqual((self.home/'plugins.txt').read_text().count('*TestInstall.esm'),1)
        self.b.disable(self.w,self.m);self.assertIn('\nTestInstall.esm\n',(self.home/'plugins.txt').read_text());self.assertIn('-'+folder.name,(self.home/'modlist.txt').read_text());self.assertTrue((folder/plugin).is_file())
        self.b.publish(self.w,self.m);self.assertIn('*TestInstall.esm',(self.home/'plugins.txt').read_text());self.assertEqual(self.ini.read_bytes(),ini);self.assertEqual((self.data/'FalloutNV.esm').read_bytes(),data);self.assertEqual((self.home/'saves'/'save.ess').read_bytes(),b'keep');self.assertFalse((self.home/'.ftt-playtest-home.json').exists())
    def test_collision_and_game_guard(self):
        (self.mods/'Other'/'TestInstall.esp').write_bytes(b'foreign')
        with self.assertRaisesRegex(ValueError,'Another installed'):self.b.publish(self.w,self.m)
        self.assertEqual((self.mods/'Other'/'TestInstall.esp').read_bytes(),b'foreign');self.assertFalse((self.mods/'FTT Dev - TestInstall').exists())
        with self.assertRaisesRegex(ValueError,'separate'):NormalInstall(self.data,self.data,'','').prepare()
        self.ini.write_text('[Game]\nPath=/somewhere/else\n')
        with self.assertRaisesRegex(ValueError,'different game'):self.b.prepare()
    def test_override(self):
        with patch.dict(os.environ,{'NVFOREVER_HOME':str(self.home)}):self.assertEqual(normal_home(),self.home)

    def test_rollback_normal_update(self):
        self.b.publish(self.w,self.m)
        def files():return {p.relative_to(self.home).as_posix():p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        before=files();self.w.name='New name';real=os.replace
        def fail(src,dst):
            if Path(dst)==self.home/'plugins.txt' and Path(src).name.startswith('activation-'):raise OSError('synthetic activation failure')
            return real(src,dst)
        with patch('mo2_resources.os.replace',side_effect=fail),self.assertRaisesRegex(OSError,'synthetic activation failure'):self.b.publish(self.w,self.m)
        self.assertEqual(files(),before)
