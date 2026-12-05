import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from mo2 import Connection
from mo2_instance import discover,encode_update,activate,owned_legacy
from core import World,export
import test_core

class InstanceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown);self.root=self.f.root
        self.exe=self.root/'ModOrganizer.exe';self.exe.touch()
        self.ini=self.root/'ModOrganizer'/'NVForever'/'ModOrganizer.ini';self.ini.parent.mkdir(parents=True)
        self.base=self.root/'custom';self.mods=self.base/'my mods';self.mods.mkdir(parents=True)
        self.profile=self.base/'profiles'/'My Profile';self.profile.mkdir(parents=True)
        (self.profile/'modlist.txt').write_bytes(b'# header\r\n+Other\r\n-Disabled\r\n')
        (self.profile/'plugins.txt').write_bytes(b'# plugins\r\nFalloutNV.esm\r\nOther.esp\r\n')
        (self.profile/'loadorder.txt').write_bytes(b'FalloutNV.esm\r\nOther.esp\r\n')
        self.ini.write_text('[General]\nselected_profile=@ByteArray(My Profile)\n[Settings]\nbase_directory='+str(self.base)+'\nmod_directory=%BASE_DIR%/my mods\nprofiles_directory=%BASE_DIR%/profiles\n')
        self.c,_=discover(Connection(str(self.exe),'WRONG','WRONG','NVForever'),self.root)
    def test_named_instance_overrides_stale_paths(self):
        self.assertEqual(Path(self.c.mods),self.mods);self.assertEqual(Path(self.c.profile),self.profile)
        self.assertEqual(self.c.command(),[str(self.exe),'-i','NVForever','-p','My Profile','run','-e','NVForever'])
        with self.assertRaisesRegex(ValueError,'configuration not found'):discover(Connection(str(self.exe),str(self.mods),str(self.profile),'Wrong'),self.root)
    def test_activate_backups_and_idempotent(self):
        w=World(size=1);_,folder,plugin=self.c.publish(w,self.f.m);backup=self.c.activate(w)
        self.assertEqual((backup/'modlist.txt').read_bytes(),b'# header\r\n+Other\r\n-Disabled\r\n')
        self.assertEqual(self.c.status(w)[:2],(True,True));self.assertIn((plugin+'\r\nOther.esp').encode(),(self.profile/'loadorder.txt').read_bytes());self.assertIsNone(self.c.activate(w))
    def test_adopt_old_generated_build(self):
        w=World(size=1);folder=self.mods/'NVFMT_Dustwater';folder.mkdir();plugin=w.edid+'.esm';export(w,self.f.m,folder/plugin);old=(folder/plugin).read_bytes()
        self.assertTrue(owned_legacy(folder/plugin,w.edid));self.assertEqual(self.c.target(w)[0],folder)
        with self.assertRaisesRegex(ValueError,'not owned'):self.c.publish(w,self.f.m)
        w.heights[0][0]+=1;self.c.publish(w,self.f.m,adopt=True);self.c.activate(w)
        self.assertEqual(self.c.status(w)[:2],(True,True));self.assertEqual(next((self.profile/'.nvfmt-backups').glob('legacy-*/*')).read_bytes(),old)
    def test_running_mo2_blocks_activation(self):
        w=World(size=1);_,folder,plugin=self.c.publish(w,self.f.m);before=(self.profile/'modlist.txt').read_bytes()
        with patch('mo2_instance.organizer_pids',return_value=[42]):
            with self.assertRaisesRegex(ValueError,'still running'):self.c.activate(w)
        self.assertEqual(before,(self.profile/'modlist.txt').read_bytes())
    def test_starred_plugin_format_and_comments(self):
        raw=b'# header\n*FalloutNV.esm\nDust.esp\n*Other.esp\n';out=encode_update(raw,'plugin','Dust.esp')
        self.assertEqual(out,b'# header\n*FalloutNV.esm\n*Dust.esp\n*Other.esp\n')
    def test_unrelated_plugin_not_adopted(self):
        w=World(size=1);folder=self.mods/'Another';folder.mkdir();(folder/(w.edid+'.esm')).write_bytes(b'not ours')
        with self.assertRaisesRegex(ValueError,'already exists'):self.c.publish(w,self.f.m,adopt=True)
    def test_launcher_discovery_and_stale_title(self):
        from mo2_instance import configured_executables,select_executable,validate_executable
        with self.ini.open('a') as f:f.write('\n[customExecutables]\nsize=3\n1\\title=New Vegas\n1\\binary=C:/Games/FalloutNV.exe\n2\\title=New Vegas Forever 0.8\n2\\binary="D:/New Vegas Forever/nvforever.exe"\n2\\arguments=--test\n3\\title=GECK\n3\\binary=C:/Games/GECK.exe\n4\\title=Stale entry\n4\\binary=C:/old.exe\n')
        entries=configured_executables(self.ini)
        self.assertEqual(len(entries),3);self.assertEqual(select_executable(entries,'NVForever'),'New Vegas Forever 0.8')
        self.assertEqual(select_executable(entries,'geck'),'GECK')
        self.assertEqual(validate_executable(entries,'New Vegas Forever 0.8')['arguments'],'--test')
        with self.assertRaisesRegex(ValueError,'dropdown'):validate_executable(entries,'NVForever')
        self.c.title=select_executable(entries,'NVForever');self.assertEqual(self.c.command()[-3:],['run','-e','New Vegas Forever 0.8'])
    def test_no_guess_on_ambiguous_or_missing_launcher(self):
        from mo2_instance import select_executable,validate_executable,configured_executables
        self.assertEqual(configured_executables(self.ini),[])
        entries=[{'title':'Play 1','binary':r'C:\Game\nvforever.exe'},{'title':'Play 2','binary':'D:/Game/nvforever.exe'}]
        self.assertEqual(select_executable(entries,'NVForever'),'');self.assertEqual(select_executable(entries,'Play 2'),'Play 2')
        self.assertEqual(select_executable([{'title':'Fallout','binary':'FalloutNV.exe'}],'NVForever'),'')
        with self.assertRaises(ValueError):validate_executable(entries,'')
        self.c.title='';self.c.validate()
        with self.assertRaisesRegex(ValueError,'registered'):self.c.command()
    def test_launcher_dropdown_on_connected_instance(self):
        from app import App
        from preferences import update_settings,read_settings
        from tkinter import ttk
        with self.ini.open('a') as f:f.write('\n[customExecutables]\nsize=2\n1\\title=Fallout\n1\\binary=C:/Games/FalloutNV.exe\n2\\title=Play NVF\n2\\binary=C:/Games/NVForever.exe\n')
        prefs=self.root/'prefs.json';update_settings(prefs,mo2={'executable':str(self.exe),'instance':'NVForever','title':'NVForever'})
        with patch.dict('os.environ',{'LOCALAPPDATA':str(self.root)}):
            app=App(prefs)
            try:
                app.mo2_dialog();app.update()
                def walk(w):
                    for child in w.winfo_children():yield child;yield from walk(child)
                combo=next(w for w in walk(app.mo2_window) if isinstance(w,ttk.Combobox) and str(w['textvariable'])!=str(app.mo2_scope))
                self.assertEqual(tuple(combo['values']),('Fallout','Play NVF'));self.assertEqual(combo.get(),'Play NVF');self.assertEqual(read_settings(prefs)['mo2']['title'],'Play NVF')
            finally:app.destroy()
