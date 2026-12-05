import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from project_store import write, read, compact
from storage_stats import measure, collect, published_size


class StorageStatsTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)

    def sample(self):
        def enc(x):return base64.b64encode(x).decode('ascii')
        both=enc(b'X'*10000)
        return {'project_characters':{'npc':{'assets':{'head.dds':both,'body.nif':enc(b'M'*6000)},'rows':[['kind','file',both]],'face_paint_layers':{'archive':enc(b'paint')}}},'shared_bodies':{'female':{'outfit_assets':{'a.nif':enc(b'G'*7000)}}},'other_worlds':{},'objects':[]}

    def test_exact_partition_no_payload_reads_or_writes(self):
        p=self.root/'sample.ftt';write(p,self.sample());before=p.read_bytes()
        with patch('project_store._get_blob',side_effect=AssertionError('decoded asset')),patch('project_store.read',side_effect=AssertionError('loaded full project')),patch('project_store.write',side_effect=AssertionError('wrote project')):
            s=measure(p)
        self.assertEqual(sum(dict(s.categories).values()),p.stat().st_size)
        self.assertEqual(dict(s.categories)['Shared assets'],10000)
        self.assertEqual(dict(s.categories)['Character assets'],6000)
        self.assertEqual(dict(s.categories)['Texture editing'],5)
        self.assertEqual(dict(s.categories)['Global bodies / outfits'],7000)
        self.assertEqual(s.deduplicated,10000);self.assertEqual(s.unique,4)
        self.assertEqual(before,p.read_bytes())

    def test_free_pages_and_compaction(self):
        p=self.root/'sample.ftt';original=self.sample();write(p,original)
        new={**original,'project_characters':{},'shared_bodies':{}};write(p,new,previous=original)
        s=measure(p);self.assertGreater(dict(s.categories)['Reusable space'],0)
        self.assertEqual(sum(dict(s.categories).values()),s.disk)
        compact(p);s2=measure(p);self.assertEqual(dict(s2.categories)['Reusable space'],0);self.assertLess(s2.disk,s.disk)
        self.assertEqual(read(p),new)

    def test_cached_measurement_and_legacy(self):
        p=self.root/'sample.ftt';write(p,self.sample());prefs=self.root/'settings.json'
        saved,mod=collect(p,None,prefs,'Demo',None)
        with patch('storage_stats.measure',side_effect=AssertionError('unchanged storage scanned')):
            self.assertEqual(collect(p,saved,prefs,'Demo',mod),(saved,mod))
        legacy=self.root/'old.nvfw.json';legacy.write_bytes(b'not loaded or parsed')
        self.assertTrue(measure(legacy).legacy);self.assertEqual(measure(legacy).disk,legacy.stat().st_size)

    def test_published_size_only_owned_files(self):
        import json
        folder=self.root/'NVFMT Dev - Demo';folder.mkdir();(folder/'Demo.esp').write_bytes(b'123');(folder/'meshes').mkdir();(folder/'meshes'/'a.nif').write_bytes(b'4567');(folder/'unrelated.txt').write_bytes(b'ignored')
        marker=folder/'.nvfmt-owner.json';owner={'world':'Demo','plugin':'Demo.esp','assets':{'meshes/a.nif':'a'*64},'scope':'characters'};marker.write_text(json.dumps(owner))
        result=published_size(self.root,'Demo');self.assertEqual(result[1],(7,'characters'))
        self.assertEqual(published_size(self.root,'Demo',result),result)
        owner['assets']['../bad']='b'*64;marker.write_text(json.dumps(owner));self.assertEqual(published_size(self.root,'Demo'),(None,None))

    def test_home_card_layout_and_refresh(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy)
        a.geometry('1100x650');a.update();a.project=self.root/'Demo.ftt';write(a.project,self.sample())
        from session import stamp
        a.project_stamp=stamp(a.project)
        panel=a.workflows.storage_stats
        def wait():
            end=time.monotonic()+4
            while time.monotonic()<end:
                a.update();panel.refresh()
                if panel.saved and panel.saved[1]:return
                time.sleep(.02)
            self.fail('No storage results')
        wait()
        self.assertIs(panel.master,a.workflows.setup.master)
        for size in ('1100x650','1100x850','1100x950','1920x1000'):
            a.geometry(size);a.update()
            self.assertGreaterEqual(panel.winfo_rooty(),a.workflows.setup.winfo_rooty()+a.workflows.setup.winfo_height())
            scroll=a.workflows.home_scroll
            scroll.canvas.yview_moveto(1);a.update()
            self.assertLessEqual(panel.winfo_rooty()+panel.winfo_height(),scroll.canvas.winfo_rooty()+scroll.canvas.winfo_height()+2)
            self.assertTrue(panel.winfo_ismapped());self.assertGreaterEqual(panel.canvas.winfo_height(),panel.canvas.winfo_reqheight())
            self.assertLessEqual(panel.winfo_rooty()+panel.winfo_height(),a.workflows.home_right.winfo_rooty()+a.workflows.home_right.winfo_height()+2)
            labels=[c.itemcget(i,'text') for c in (panel.header,panel.canvas,panel.footer) for i in c.find_all() if c.type(i)=='text']
            self.assertIn('Shared assets',labels);self.assertIn('Saved project',labels)
            self.assertIn('Reusable space',labels);self.assertIn('Data / database overhead',labels)
            bounds=panel.canvas.bbox('all');region=tuple(map(float,panel.canvas.cget('scrollregion').split()))
            self.assertLessEqual(bounds[3],region[3]);self.assertTrue(any('%' in label for label in labels))
            panel.canvas.yview_moveto(1);a.update();self.assertAlmostEqual(panel.canvas.yview()[1],1.)
            panel.toggle_expanded();a.update();panel.toggle_expanded();a.update()
            panel.expanded=None;panel.render();a.update()
            scroll.canvas.yview_moveto(0);a.update()
        a.select_workflow('Characters');a.update();self.assertTrue(panel.closed)

    def test_recovery_container_partition(self):
        p=self.root/'session.ftt';write(p,{'world':self.sample(),'version':1,'project':None},'session')
        with patch('project_store._get_blob',side_effect=AssertionError('decoded asset')):
            s=measure(p,'session')
        self.assertEqual(sum(dict(s.categories).values()),p.stat().st_size)
        self.assertEqual(dict(s.categories)['Shared assets'],10000)
        self.assertEqual(dict(s.categories)['Global bodies / outfits'],7000)
        self.assertEqual(s.deduplicated,10000)

    def test_home_refresh_independent_of_editor_poll_and_recovery(self):
        from app import App
        from session import stamp
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy)
        a.geometry('1100x850');a.update();panel=a.workflows.storage_stats
        def wait(predicate):
            end=time.monotonic()+5
            while time.monotonic()<end:
                a.update()
                if predicate():return
                time.sleep(.025)
            self.fail('No automatic statistics update')
        with patch.object(a.workflows,'refresh',return_value=None):
            # Simulate a project identity restored after Home was constructed.
            a.project=self.root/'Recovered.ftt';write(a.project,self.sample());a.project_stamp=stamp(a.project)
            wait(lambda:panel.saved and panel.saved[1] and panel.context[0]==a.project)
            self.assertEqual(panel.saved[1].disk,a.project.stat().st_size)
            a.project=None;a.project_stamp=None
            data={'world':{**self.sample(),'edid':a.world.edid,'world_slot':0},'version':1,'project':None}
            write(a.session_path,data,'session');a._saved_session_state=data;a._recovery_stamp=stamp(a.session_path)
            wait(lambda:panel.saved and panel.saved[1] and panel.context[2]=='session')
            self.assertEqual(panel.saved[1].disk,a.session_path.stat().st_size)
            labels=[c.itemcget(i,'text') for c in (panel.header,panel.canvas,panel.footer) for i in c.find_all() if c.type(i)=='text']
            self.assertIn('Recovery session',labels)
            a._saved_session_state={'world':{'edid':'Other'},'project':None};a._recovery_stamp=stamp(a.session_path)
            wait(lambda:panel.context[0] is None)
            self.assertFalse(panel.saved and panel.saved[1])
        a.select_workflow('Characters');a.update();self.assertTrue(panel.closed);self.assertIsNone(panel.refresh_job)

    def test_real_startup_restores_named_project_statistics(self):
        from app import App
        from core import World
        from session import stamp,write_recovery
        world=World(size=1);p=self.root/'demo.ftt';write(p,world.__dict__)
        write_recovery(self.root/'session.ftt',{'world':world.__dict__,'version':1,'project':str(p),'project_stamp':stamp(p)})
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy)
        self.assertEqual(a.project,p)
        panel=a.workflows.storage_stats
        end=time.monotonic()+5
        while time.monotonic()<end:
            a.update()
            if panel.saved and panel.saved[1]:break
            time.sleep(.025)
        self.assertTrue(panel.saved and panel.saved[1]);self.assertEqual(panel.saved[1].disk,p.stat().st_size)
        self.assertEqual(panel.context,(p,world.edid,'project'))
