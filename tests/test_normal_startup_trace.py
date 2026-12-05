import os, unittest
from unittest.mock import patch
from nvforever_install import NormalInstall, launch_regular, startup_status
import test_alternate_start

class NormalStartupTrace(unittest.TestCase):
    def setUp(self):
        f=test_alternate_start.AlternateStartTests();f.setUp();self.addCleanup(f.doCleanups);f.make('new_game_start');self.f=f.f;self.w=f.w
        self.home=self.f.root/'regular';self.home.mkdir();self.ini=self.home/'NVForever.ini';self.ini.write_text('[Game]\nPath='+str(self.f.data.parent)+'\n[Launcher]\nExe='+str(self.f.exe)+'\n')
        self.b=NormalInstall(self.home,self.f.data,str(self.f.exe),str(self.f.exe));_,self.folder,self.plugin=self.b.publish(self.w,self.f.m)
    def test_trace_both_modes_same_plugin_no_mutation(self):
        before={p.name:p.read_bytes() for p in self.home.iterdir() if p.is_file()}
        for direct in (False,True):
            with patch('nvforever_install.idle'),patch('nvforever_install.subprocess.Popen') as spawn:
                proc=launch_regular(self.f.exe,self.home,direct=direct,configured_engine=self.f.exe)
                self.assertEqual(spawn.call_args.args[0],[str(self.f.exe)]);env=spawn.call_args.kwargs['env'];self.assertEqual(env['NVFOREVER_HOME'],str(self.home));self.assertEqual(env['NVF_PLAY_SCRIPT_TRACE'],str(proc.ftt_startup_log.with_suffix('.script.jsonl')))
                self.assertIn('FTT_Start',proc.ftt_startup_log.read_text());self.assertIn(self.plugin,proc.ftt_startup_log.read_text());self.assertFalse(proc.ftt_startup_warnings)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.home.iterdir() if p.is_file()})
    def test_wrong_ini_disabled_or_changed_plugin_detected(self):
        original=self.ini.read_text();self.ini.write_text(original.replace('sCharGenQuest=FTT_Start','sCharGenQuest=VCG00'))
        self.assertTrue(startup_status(self.home)['errors'])
        with patch('nvforever_install.idle'),patch('nvforever_install.subprocess.Popen') as spawn:
            with self.assertRaisesRegex(ValueError,'not ready'):launch_regular(self.f.exe,self.home,direct=True)
            spawn.assert_not_called();proc=launch_regular(self.f.exe,self.home);self.assertTrue(proc.ftt_startup_warnings)
        self.ini.write_text(original);p=self.home/'plugins.txt';p.write_text(p.read_text().replace('*'+self.plugin,self.plugin));self.assertTrue(any('disabled' in e for e in startup_status(self.home)['errors']))
        (self.folder/self.plugin).write_bytes(b'changed');self.assertTrue(any('changed' in e for e in startup_status(self.home)['errors']))
    def test_disable_clears_trace(self):
        self.b.disable(self.w,self.f.m);self.assertIsNone(startup_status(self.home))
        with patch('nvforever_install.idle'),patch('nvforever_install.subprocess.Popen') as spawn,patch.dict(os.environ,{'NVF_PLAY_SCRIPT_TRACE':'old','NVF_PLAY_TEST_GAME_START':'old'}):
            launch_regular(self.f.exe,self.home);self.assertNotIn('NVF_PLAY_SCRIPT_TRACE',spawn.call_args.kwargs['env']);self.assertNotIn('NVF_PLAY_TEST_GAME_START',spawn.call_args.kwargs['env'])
