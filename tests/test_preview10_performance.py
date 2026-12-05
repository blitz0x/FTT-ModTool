import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from core import World
from multiworld import add,switch,project_content
from edit_history import clone_world
from project_store import write,read
from session import stamp
from scene_mesh_cache import SceneMeshCache
from meshes import Mesh

class IncrementalPerformanceTests(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory();self.addCleanup(td.cleanup);self.path=Path(td.name)/'world.ftt'
        self.w=add(World(size=3,relief=0),'Second','Second',3,relief=0)
        self.w.global_textures={'textures/ftt/a.dds':base64.b64encode(b'x'*20000).decode()}
        write(self.path,vars(self.w),expected=None)
        self.previous=clone_world(vars(self.w));self.baseline=project_content(self.previous)
    def test_named_save_does_not_encode_unchanged_terrain_or_assets(self):
        self.w.name='Renamed';self.w.objects.append({'slot':3,'x':200,'y':200})
        with patch('project_store._pack',side_effect=AssertionError('Unchanged asset packed')):
            stats=write(self.path,vars(self.w),expected=stamp(self.path),previous_content=self.baseline)
        # Name + new cell reference payload + persistent object order.
        self.assertEqual(stats['sections_encoded'],3);self.assertEqual(stats['metadata_reads'],2)
        self.assertEqual(stats['cell_sections_written'],2)
        self.assertEqual(stats['binary_bytes_written'],0);self.assertEqual(read(self.path),vars(self.w))
    def test_switch_and_edit_uses_disk_slot_not_current_slot(self):
        switched=switch(self.w,0);switched.name='First changed';switched.heights[1][1]+=1
        stats=write(self.path,vars(switched),expected=stamp(self.path),previous_content=self.baseline)
        self.assertEqual(stats['binary_bytes_written'],0);self.assertEqual(read(self.path),vars(switched))
        self.assertEqual(read(self.path)['other_worlds']['1']['name'],'Second')
    def test_changed_asset_and_external_conflict(self):
        self.w.global_textures['textures/ftt/a.dds']='YWJj'
        stats=write(self.path,vars(self.w),expected=stamp(self.path),previous_content=self.baseline)
        self.assertEqual(stats['binary_bytes_written'],3);self.assertEqual(read(self.path),vars(self.w))
        with self.assertRaises(OSError):write(self.path,self.previous,expected=[0,0],previous_content=self.baseline)
        self.assertEqual(read(self.path),vars(self.w))
    def test_recovery_reads_only_changed_metadata(self):
        path=self.path.with_name('session.ftt');d={'version':1,'world':self.previous,'project':None}
        write(path,d,'session');new={**d,'project':'example.ftt'}
        stats=write(path,new,'session',previous=d,expected=stamp(path))
        self.assertEqual(stats['metadata_reads'],1);self.assertEqual(stats['sections_encoded'],1);self.assertEqual(read(path,'session'),new)

    def test_worker_uses_full_baseline_for_background_and_manual_save(self):
        from narrative_persistence import write_snapshot,write_explicit
        from session import write_project,read_session
        # The other tests intentionally exercise raw storage with synthetic bytes.
        # The worker validates actual project content, so remove that fake DDS.
        self.w.global_textures={};write(self.path,vars(self.w),expected=stamp(self.path));self.baseline=project_content(clone_world(vars(self.w)))
        recovery=self.path.with_name('session.ftt');self.w.name='Worker edited'
        snapshot={'version':1,'world':vars(self.w),'project':str(self.path),'project_stamp':stamp(self.path)}
        stats=[]
        def observed(*args,**kwargs):
            result=write_project(*args,**kwargs);stats.append(result);return result
        with patch('narrative_persistence.write_project',side_effect=observed):
            saved,recovery_stamp,written,note,error=write_snapshot(snapshot,recovery,self.baseline,None,None)
            self.assertTrue(written);self.assertIsNone(error)
            self.assertEqual(stats[-1]['sections_encoded'],1)
            updated={**saved,'world':clone_world(saved['world'])};updated['world']['name']='Manual edited'
            result,_,error=write_explicit(updated,self.path,stamp(self.path),project_content(saved['world']),recovery,saved,recovery_stamp)
            self.assertIsNone(error);self.assertEqual(stats[-1]['sections_encoded'],1)
            self.assertEqual(read(self.path),result['world']);self.assertEqual(read_session(recovery)[0],result)

class MeshBudgetTests(unittest.TestCase):
    def test_replacement_eviction_and_clear(self):
        c=SceneMeshCache();m=Mesh([(0,0,0)]*4,[(0,1,2)]*2,textures={'x':b'1234'})
        c[1]=(m,'');c[2]=(None,'missing');c[3]=(m,'')
        self.assertEqual((c.geometry,c.texture_bytes),(12,8));c.move_to_end(1)
        self.assertEqual(c.popitem(last=False)[0],2);c[3]=(None,'new')
        self.assertEqual((c.geometry,c.texture_bytes),(6,4));del c[1]
        self.assertEqual((c.geometry,c.texture_bytes),(0,0));c[4]=(m,'');c.clear()
        self.assertEqual((len(c),c.geometry,c.texture_bytes),(0,0,0))
    def test_existing_eviction_policy(self):
        from types import SimpleNamespace
        from app import App
        a=SimpleNamespace(mesh_cache=SceneMeshCache(),mesh_deferred=set())
        m=Mesh([(0,0,0)]*400001,[])
        for key in range(4):App.store_mesh(a,key,m,'')
        self.assertEqual(list(a.mesh_cache),[2,3]);self.assertEqual(a.mesh_deferred,{0,1})
        self.assertEqual(a.mesh_cache.geometry,800002)
