import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from background_publish import PublishControl, PublishCancelled
from core import World
from debug_dump import write_dump, summarize, workshop_snapshot, capture
from edit_history import clone_world

class DumpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.world=World(size=1).__dict__
        self.world['project_characters']={'test':{'sliders':{'Waist':25},'bundle':'secret-bundle','assets':{'meshes/foo.nif':'raw-mesh'},'rows':[['private','head','raw-texture']]}}
        self.logs=self.root/'logs';self.logs.mkdir();(self.logs/'events.log').write_text('example');(self.logs/'settings.json').write_text('not collected')
    def test_light_and_full(self):
        before=clone_world(self.world)
        for full in (False,True):
            p=write_dump(self.root,self.world,{'application_version':'test'},self.logs,PublishControl(),full=full)
            with zipfile.ZipFile(p) as z:
                self.assertIsNone(z.testzip());self.assertEqual('project.json' in z.namelist(),full)
                summary=json.loads(z.read('project-summary.json'));self.assertEqual(summary['project_characters']['test']['sliders'],{'Waist':25})
                self.assertNotIn(b'raw-mesh',z.read('project-summary.json'));self.assertNotIn(b'secret-bundle',z.read('project-summary.json'))
                self.assertNotIn('logs/settings.json',z.namelist());self.assertEqual(z.read('logs/events.log'),b'example')
                if full:self.assertEqual(json.loads(z.read('project.json')),json.loads(json.dumps(before)))
        self.assertEqual(before,self.world)
    def test_cancel_and_error_cleanup(self):
        c=PublishControl();c.cancel()
        with self.assertRaises(PublishCancelled):write_dump(self.root,self.world,{},self.logs,c)
        self.assertFalse(list(self.root.glob('FTT-Debug-*')))
        with patch('debug_dump.compact_member',side_effect=ValueError('test')):
            with self.assertRaises(ValueError):write_dump(self.root,self.world,{},self.logs,PublishControl())
        self.assertFalse(list(self.root.glob('FTT-Debug-*')))
    def test_large_project_compact_and_size_report(self):
        import base64, os
        payload=base64.b64encode(os.urandom(2*1024*1024)).decode('ascii')
        self.world['project_characters']['test']['assets']['textures/a.dds']=payload
        self.world['project_characters']['test']['rows'].append(['private','head',payload])
        self.world['shared_bodies']={'female':{'outfit_assets':{'meshes/a.nif':payload}}}
        p=write_dump(self.root,self.world,{},self.logs,PublishControl())
        self.assertLess(p.stat().st_size,100000)
        with zipfile.ZipFile(p) as z:
            self.assertNotIn('project.json',z.namelist())
            size=json.loads(z.read('project-size.json'))
            self.assertGreaterEqual(size['duplicate_payload_characters'],2*len(payload))
            self.assertEqual(size['by_kind']['outfit_assets'],len(payload))
            self.assertNotIn(payload.encode(),z.read('project-summary.json'))
    def test_bounded_geometry(self):
        from debug_dump import compact_geometry
        verts=[(i,i*2,i*3) for i in range(10000)]
        p=self.root/'sample.zip'
        with zipfile.ZipFile(p,'w') as z, patch('debug_dump.COMPACT_GEOMETRY_BYTES',150000):
            compact_geometry(z,{'displayed':{'edited':{'vertices':verts,'deformed_vertices':[(x,y,z+1) for x,y,z in verts],'faces':[(0,1,2)]*10000}},'workshop':{}})
        with zipfile.ZipFile(p) as z:
            data=json.loads(z.read('character-geometry.json'))['displayed']['edited']
            self.assertTrue(data['geometry_sampled']);self.assertEqual(data['original_vertex_count'],len(verts))
            for i,v,d in zip(data['vertex_indices'],data['vertices'],data['deformed_vertices']):
                self.assertEqual(v,list(verts[i]));self.assertEqual(d[2],v[2]+1)
    def test_profile(self):
        p=self.root/'profile';p.mkdir();(p/'modlist.txt').write_text('+Example\n-Disabled\n');(p/'plugins.txt').write_text('*FalloutNV.esm\n')
        zpath=write_dump(self.root,self.world,{},self.logs,PublishControl(),profile=p)
        with zipfile.ZipFile(zpath) as z:self.assertEqual(json.loads(z.read('mo2-profile.json'))['mods'],[['Example',True],['Disabled',False]])

class WorkshopDumpTest(unittest.TestCase):
    def test_geometry_and_ui(self):
        import time, test_project_characters as fixture
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=f.m
        win=CharacterWorkshop(SimpleNamespace(app=a,index=f.idx,root=f.root),f.c.row,parent=a)
        end=time.monotonic()+10
        while win.model_future and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNone(win.model_future)
        from ftt.projects.project_characters import capture as bake
        f.c.shape_values['Waist']=15
        a.world.project_characters[win.project_key]=bake(f.c)
        before=clone_world(a.world.__dict__)
        win.character.shape_values['Waist']=25
        with patch('dark_dialogs.messagebox.askyesnocancel',return_value=True),patch('dark_dialogs.messagebox.showinfo'),patch('dark_dialogs.messagebox.showerror') as error,patch('debug_dump.reveal') as reveal,patch('diagnostics.root',return_value=f.root/'Diagnostics'):
            result=win.create_debug_dump()
            self.assertIsNotNone(result, error.call_args);reveal.assert_called_once_with(result.parent)
        with zipfile.ZipFile(result) as z:
            neck=json.loads(z.read('neck-boundary.json'));self.assertIn('bare_original',neck['cases']);self.assertIn('bare_facegen',neck['cases']);self.assertIn('outfit_facegen',neck['cases']);self.assertTrue(neck['saved_cases']);d=json.loads(z.read('character-geometry.json'));self.assertEqual(d['workshop']['settings']['shape_values']['Waist'],25)
            self.assertIn('bare_reference',d['reference_cases'],d['errors']);self.assertTrue(d['reference_cases']['bare_reference']['pieces']);self.assertIn('edited',d['displayed']);self.assertIsNone(z.testzip());self.assertTrue(any(m.get('geometry',{}).get('vertices') for m in d['saved_meshes']),d['saved_meshes']);self.assertIn('body_top',d['reference_cases']['bare_reference']['frames']['body'])
        self.assertEqual(before,a.world.__dict__)
    def test_neck_repro(self):
        import time, test_project_characters as fixture
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from ftt.projects.project_characters import capture as bake
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=f.m
        win=CharacterWorkshop(SimpleNamespace(app=a,index=f.idx,root=f.root),f.c.row,parent=a)
        end=time.monotonic()+10
        while win.model_future and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNone(win.model_future)
        a.world.project_characters[win.project_key]=bake(f.c)
        win.character.shape_values['Waist']=25
        before=clone_world(a.world.__dict__)
        with patch('dark_dialogs.messagebox.askyesno',return_value=True),patch('dark_dialogs.messagebox.showinfo'),patch('dark_dialogs.messagebox.showerror') as error,patch('debug_dump.reveal'),patch('diagnostics.root',return_value=f.root/'Diagnostics'):
            result=win.share_neck_repro()
            self.assertIsNotNone(result,error.call_args)
        with zipfile.ZipFile(result) as z:
            self.assertIsNone(z.testzip());self.assertEqual(json.loads(z.read('workshop-draft.json'))['sliders']['Waist'],25)
            self.assertIn(win.project_key,json.loads(z.read('project-fragment.json'))['project_characters'])
            self.assertTrue(any(n.startswith('source-assets/') for n in z.namelist()));self.assertNotIn('project.json',z.namelist());self.assertFalse(any(n.startswith('logs/') for n in z.namelist()))
            self.assertIn('bare_reference',json.loads(z.read('character-geometry.json'))['reference_cases'])
        self.assertEqual(before,a.world.__dict__)
