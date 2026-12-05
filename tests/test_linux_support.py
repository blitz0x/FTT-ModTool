from release_check import ROOT
import io, os, sys, tempfile, unittest, zipfile, subprocess
from pathlib import Path
from unittest.mock import patch
from linux_support import steam_data_candidates
import ai_upscale as ai

class LinuxSupportTests(unittest.TestCase):
    def test_steam_common_and_secondary_library(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);root=home/'.local/share/Steam';other=home/'Other drive';paths=[]
            for base in (root,other):
                data=base/'steamapps/common/Fallout New Vegas/Data';data.mkdir(parents=True);(data/'falloutnv.esm').touch();paths.append(data)
            (root/'steamapps/libraryfolders.vdf').write_text('"libraryfolders" { "1" { "path" "'+str(other)+'" } }')
            self.assertEqual(list(steam_data_candidates(home)),paths)
    def test_missing_master_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            home=Path(t);(home/'.steam/steam/steamapps/common/Fallout New Vegas/Data').mkdir(parents=True)
            self.assertEqual(list(steam_data_candidates(home)),[])
    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux only')
    def test_linux_portable_package(self):
        with tempfile.TemporaryDirectory() as t:
            exe=Path(t)/'installed/realesrgan-ncnn-vulkan';archive=io.BytesIO()
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr(exe.name,b'#!/bin/sh\nexit 0\n');z.writestr('models/'+ai.MODEL+'.param',b'p');z.writestr('models/'+ai.MODEL+'.bin',b'b')
            with patch.object(ai,'managed_engine',return_value=exe),patch('ai_upscale.platform.machine',return_value='x86_64'),patch('ai_upscale.urllib.request.urlopen',return_value=io.BytesIO(archive.getvalue())) as download:
                self.assertEqual(ai.install_engine(),str(exe));self.assertTrue(os.access(exe,os.X_OK));self.assertTrue(download.call_args.args[0].endswith('-ubuntu.zip'));self.assertEqual(subprocess.run([str(exe)],check=True).returncode,0)
                self.assertEqual(ai.install_engine(),str(exe));self.assertEqual(download.call_count,1)
    def test_platform_package_choice(self):
        with patch.object(ai.sys,'platform','win32'):self.assertTrue(ai.download_url().endswith('-windows.zip'))
        with patch.object(ai.sys,'platform','linux'),patch('ai_upscale.platform.machine',return_value='aarch64'):
            with self.assertRaises(ValueError):ai.download_url()
    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux only')
    def test_launcher_dependency_check(self):
        env=dict(os.environ,NVF_PYTHON=sys.executable)
        p=subprocess.run(['bash',str(ROOT.joinpath('Launch.sh')),'--check'],env=env,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn('DDS image support OK',p.stdout)
