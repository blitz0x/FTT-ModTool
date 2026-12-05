import json
import os
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from background_publish import PublishControl, PublishCancelled
from core import World, export_archive
from portable_release import export_bundle, verify_report, verify_archive, manifest
import test_core


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=1);self.p=self.f.root/'Release.zip'

    def build(self, control=None, **kw):
        return export_bundle(self.w,self.f.m,self.p,True,control or PublishControl(),**kw)

    def test_distribution_sidecars_and_verification(self):
        report=self.build();m=report['package_manifest']
        self.assertEqual(m['required_masters'],['FalloutNV.esm'])
        self.assertEqual(verify_report(self.p),1)
        self.assertEqual(list(m['files']),[report['plugin']])
        notes=Path(str(self.p)+'.README.txt').read_text(encoding='utf-8')
        self.assertIn(m['archive_sha256'],notes);self.assertIn('not certified',notes)
        with zipfile.ZipFile(self.p) as z:self.assertEqual(z.namelist(),[report['plugin']])
        with zipfile.ZipFile(self.p,'w') as z:z.writestr(report['plugin'],b'bad')
        with self.assertRaises(ValueError):verify_report(self.p)

    def test_reject_unsafe_paths_and_reserved_names(self):
        self.build();before=self.p.read_bytes()
        self.w.edid='CON'
        with self.assertRaisesRegex(ValueError,'reserved plugin'):export_archive(self.w,self.f.m,self.p)
        self.assertEqual(self.p.read_bytes(),before)
        from core import export
        plugin=self.f.root/'Allowed.esm';export(World(size=1),self.f.m,plugin)
        for name in ('textures/../x.dds','textures/con.dds','textures\\x.dds','FalloutNV.esm','textures/Bad.dds'):
            with self.subTest(name=name),self.assertRaises(ValueError):manifest(plugin,{name:b'bad'})

    def test_reserved_names_rejected_before_any_staging(self):
        self.build();before=self.p.read_bytes()
        from core import build_mod_files
        for name in ('CON','con','PRN','AUX','NUL','COM1','COM9','LPT1','LPT9'):
            self.w.edid=name
            with self.subTest(name=name):
                with patch('core.tempfile.TemporaryDirectory', side_effect=AssertionError('staging must not begin')), patch('core.build_mod_files', side_effect=AssertionError('plugin must not be built')):
                    with self.assertRaisesRegex(ValueError,'reserved plugin'):
                        export_archive(self.w,self.f.m,self.p)
                with patch('core.export', side_effect=AssertionError('plugin must not be written')):
                    with self.assertRaisesRegex(ValueError,'reserved plugin'):
                        build_mod_files(self.w,self.f.m,self.f.root/(name+'.esm'))
                self.assertEqual(self.p.read_bytes(),before)
        self.w.edid='CONSOLE'
        self.assertEqual(self.build()['plugin'],'CONSOLE.esm')

    def test_rollback_preserves_previous_outputs(self):
        self.build();paths=[self.p,Path(str(self.p)+'.report.json'),Path(str(self.p)+'.README.txt')]
        before={p:p.read_bytes() for p in paths};self.w.name='Changed'
        real=os.replace
        def fail(src,dst):
            if Path(dst)==paths[2] and Path(src).parent.name.startswith('.ftt-export-'):
                raise OSError('synthetic sidecar failure')
            return real(src,dst)
        with patch('mo2_resources.os.replace',side_effect=fail),self.assertRaisesRegex(OSError,'synthetic sidecar failure'):self.build()
        self.assertEqual(before,{p:p.read_bytes() for p in paths})
        self.assertEqual(verify_report(self.p),1)
        self.assertFalse(list(self.p.parent.glob('nvfmt-rollback-*')))

    def test_cancel_and_unowned_sidecar(self):
        control=PublishControl();control.cancel()
        with self.assertRaises(PublishCancelled):self.build(control)
        self.assertFalse(self.p.exists())
        notes=Path(str(self.p)+'.README.txt');notes.write_text('User notes')
        with self.assertRaisesRegex(ValueError,'not an FTT'):self.build()
        self.assertEqual(notes.read_text(),'User notes');self.assertFalse(self.p.exists())

    def test_protected_output_and_duplicate_members(self):
        sidecar=Path(str(self.p)+'.report.json')
        with self.assertRaisesRegex(ValueError,'protected'):self.build(protected=[sidecar])
        r=self.build();m=r['package_manifest'];plugin=r['plugin']
        with zipfile.ZipFile(self.p) as z:raw=z.read(plugin)
        with zipfile.ZipFile(self.p,'w') as z:
            z.writestr(plugin,raw);z.writestr(plugin.lower(),raw)
        with self.assertRaisesRegex(ValueError,'inventory'):verify_archive(self.p,m)
        from core import export
        plugin_file=self.f.root/'Allowed.esm';export(World(size=1),self.f.m,plugin_file)
        with self.assertRaisesRegex(ValueError,'file/directory collision'):
            manifest(plugin_file,{'textures/a.dds':b'a','textures/a.dds/b.dds':b'b'})

    def test_quest_reward_remains_in_guarded_dialogue_for_object_event(self):
        from ftt.narrative.quest_builder import build
        from ftt.narrative.quest_rewards import plan
        import test_narrative
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        s,key=build(f.w,'Reward test',f.n,'Speak','Help?','Yes','Done','Thanks',125,master=f.m)
        q=s['quests'][key]
        self.assertIn(100,plan(q,key,s)[0])
        s['object_events']={'123':{'events':{'OnActivate':[{'kind':'Set stage','quest':key,'index':100}]}}}
        stages,topics=plan(q,key,s);self.assertFalse(stages);self.assertEqual(next(iter(topics.values()))['actions'][-2]['kind'],'Award XP')
