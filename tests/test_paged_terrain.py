"""Selective terrain residency, history and full publication regression tests."""
import copy,json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from core import World,export,land_parts,fid
from cell_storage import STEP,key
from paged_terrain import PagedTerrain,PackedCell,page_world,release_world_caches
from edit_history import clone_world,FieldHistory,TerrainStrokeHistory
from project_store import read,write,read_cells,CELL_VERSION
from session import stamp,write_recovery,read_session
from multiworld import project_content,add,switch
from world_capacity import expand_terrain
from test_world_capacity import obj
import test_core

class PagedTerrainTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
    def small(self,capacity=2):
        w=World(size=3,size_y=2,relief=150,auto_navigation=False)
        w.heights[32][32]+=1;w.heights[-1][-1]+=1
        dense=copy.deepcopy(w.heights)
        w.heights=PagedTerrain.from_dense(w.heights,3,2,capacity)
        return w,dense
    def test_read_write_edges_and_eviction(self):
        w,dense=self.small(1);h=w.heights
        self.assertEqual(h.stats()['resident'],0);self.assertEqual(h[32][32],dense[32][32]);h[32][32]+=3;dense[32][32]+=3
        self.assertEqual(h[-1][-1],dense[-1][-1]);self.assertEqual(h.stats()['resident'],1);self.assertGreater(h.stats()['evictions'],0)
        self.assertEqual(h[32][32],dense[32][32]);self.assertEqual(h,dense);self.assertEqual(dense,h)
        self.assertEqual(h[31][31:35],dense[31][31:35]);self.assertEqual(h[-1][::-3],dense[-1][::-3]);self.assertEqual(json.loads(json.dumps(h)),dense)
        self.assertEqual(h.bounds(),(min(map(min,dense)),max(map(max,dense))))
        with self.assertRaises(TypeError):h[0].append(1)
        with self.assertRaises(IndexError):_ = h[0][w.n]
    def test_snapshot_copy_on_write_and_sparse_undo(self):
        w,dense=self.small();h=w.heights;old=clone_world(vars(w))['heights'];self.assertEqual(old.stats()['resident'],0)
        self.assertIs(old.page((0,0)),h.page((0,0)))
        journal=TerrainStrokeHistory(0,'heights',{});journal.remember((32,32),h[32][32]);h[32][32]+=5;h.release_cache()
        self.assertTrue(journal.finish(w));self.assertEqual(old[32][32],dense[32][32]);redo=journal.swap(w);self.assertEqual(h[32][32],dense[32][32]);redo.swap(w);self.assertEqual(h[32][32],dense[32][32]+5)
        history=FieldHistory.capture(w,0,['heights']);h[32][32]+=2;reverse=history.swap(w);self.assertEqual(w.heights[32][32],dense[32][32]+5);reverse.swap(w);self.assertEqual(w.heights[32][32],dense[32][32]+7)
        detached=copy.deepcopy(w);detached.heights[0][0]+=1;self.assertNotEqual(detached.heights[0][0],w.heights[0][0])
    def test_paged_project_incremental_save_and_recovery(self):
        w=World(size=12,size_y=6,relief=0,auto_navigation=False);w.objects=[obj(0,x=100,y=200),obj(2,x=4096*11+100,y=4096*5+100)]
        w.paint={'0':{'100':80},str(w.n*w.ny-1):{'100':20}}
        p=self.root/'world.ftt';write(p,vars(w));data=read(p,paged_terrain=True);h=data['heights'];self.assertIsInstance(h,PagedTerrain);self.assertEqual(h.stats()['resident'],0)
        old=clone_world(data);h[32][32]+=1;h.release_cache();data['objects'][0]['x']=8192+100
        stats=write(p,data,previous_content=project_content(old),expected=stamp(p));self.assertEqual(stats['cell_sections_encoded'],2);self.assertEqual(stats['cell_sections_deleted'],1)
        self.assertEqual(read(p),data);self.assertEqual(read_cells(p,0,(1,1,1,1))[1,1]['heights'][0][0],65);self.assertEqual(read_cells(p,0,(11,5,11,5))[11,5]['objects'][0]['slot'],2)
        prior=clone_world(data);data['name']='Renamed';h.release_cache()
        with patch.object(PackedCell,'decode',side_effect=AssertionError('Unchanged terrain decoded')):
            stats=write(p,data,previous=prior);self.assertEqual(stats['cell_sections_encoded'],0)
        session=self.root/'session.ftt';write_recovery(session,{'version':1,'world':data});r,_=read_session(session,paged_terrain=True);self.assertEqual(r['world'],data);self.assertIsInstance(r['world']['heights'],PagedTerrain)
        with closing(sqlite3.connect(p)) as db:self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],CELL_VERSION)
    def test_backing_is_detached_from_project_file(self):
        p=self.root/'a.ftt';w=World(size=8,relief=0);write(p,vars(w));v=World.load(p,paged_terrain=True);p.unlink()
        v.heights[0][0]+=2;v.heights.release_cache();self.assertEqual(v.heights[-1][-1],64);self.assertEqual(v.heights[0][0],66)
        new=self.root/'new.ftt';v.save(new);self.assertEqual(read(new),vars(v))
    def test_prefetch_and_world_switch(self):
        w=World(size=16,size_y=12,relief=0);page_world(w);h=w.heights
        self.assertEqual(h.prefetch((2,2,2,2)),9);h[64][64]+=1
        self.assertEqual(h.prefetch((13,9,13,9)),9);self.assertNotIn((2,2),h.cache);self.assertEqual(h[64][64],65)
        self.assertEqual(h.prefetch((0,0,15,11)),0);self.assertLessEqual(h.stats()['resident'],128)
        w=add(w,'Next','Next',8,relief=0);page_world(w);release_world_caches(w);self.assertEqual(w.other_worlds['0']['heights'].stats()['resident'],0)
        w=switch(w,0);self.assertEqual(w.heights[64][64],65)
    def test_expansion_and_land_normals_byte_identical(self):
        w,dense=self.small();v=World(**dict(vars(w),heights=dense));
        for y in range(2):
            for x in range(3):self.assertEqual(land_parts(w,x,y,0,fid(7)),land_parts(v,x,y,0,fid(7)))
        bigger=expand_terrain(w,4,3);self.assertEqual([r[:w.n] for r in bigger.heights[:w.ny]],dense);page_world(bigger,minimum=1);self.assertEqual(bigger.heights[32][32],dense[32][32])
        bigger.validate()
    def test_complete_native_export_after_eviction(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);w,dense=self.small(3);w.objects=[obj(0,x=100,y=200),obj(1,x=10000,y=7000)]
        w.paint={str(w.n*32+32):{'256':80}};w.heights[32][32]+=1;dense[32][32]+=1;w.heights.release_cache()
        plain=World(**dict(vars(w),heights=dense));a=self.root/'a.esm';b=self.root/'b.esm';export(plain,f.m,a);export(w,f.m,b);self.assertEqual(a.read_bytes(),b.read_bytes())
    def test_snapshot_saved_from_worker_while_live_edits_continue(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        w=World(size=12,size_y=8,relief=0,auto_navigation=False);page_world(w)
        w.heights[32][32]=65;snapshot=clone_world(vars(w));begin=Event();p=self.root/'worker.ftt'
        def worker():
            begin.wait(5);write(p,snapshot)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(worker);begin.set()
            w.heights[32][32]=66;w.heights[-1][-1]=67;w.heights.release_cache();future.result(10)
        saved=read(p);self.assertEqual(saved['heights'][32][32],65);self.assertEqual(saved['heights'][-1][-1],64)
        self.assertEqual(w.heights[32][32],66);self.assertEqual(w.heights[-1][-1],67)
    def test_corrupt_cell_rejected_and_temp_failure_falls_back(self):
        p=self.root/'world.ftt';w=World(size=8,relief=0);write(p,vars(w))
        with patch('paged_terrain.TemporaryFile',side_effect=OSError('temp unavailable')):
            with self.assertLogs('FTTModTool',level='WARNING'):
                data=read(p,paged_terrain=True)
            self.assertEqual(data,vars(w));self.assertNotIsInstance(data['heights'],PagedTerrain)
        with closing(sqlite3.connect(p)) as db:
            with db:db.execute('UPDATE sections SET metadata=? WHERE name=?', ('[[64]]',key(0,'h',7,7)))
        with self.assertRaises(ValueError):read(p,paged_terrain=True)
    def test_large_project_open_does_not_leave_dense_saved_baselines(self):
        from app import App
        p=self.root/'large.ftt';w=World(size=16,size_y=9,relief=0,auto_navigation=False);write(p,vars(w))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy)
        with patch('app.messagebox.askyesno',return_value=True):a.open_project(p)
        self.assertIsInstance(a.world.heights,PagedTerrain)
        self.assertIsInstance(a._saved_project_content['locations']['0']['heights'],PagedTerrain)
        self.assertIsInstance(a._saved_session_state['world']['heights'],PagedTerrain)
        a.world.heights[100][100]=65;a.world.heights.release_cache();self.assertTrue(a.autosave());self.assertEqual(read(p)['heights'][100][100],65)
    def test_gui_planner_sculpt_undo_save(self):
        from app import App
        from unittest.mock import patch
        from test_door_network import door
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=16,size_y=12,relief=0,auto_navigation=False);a.world.objects=[door(0,1000,1000),door(3,6*4096+100,6*4096+100)];a.sync();a.update()
        self.assertIsInstance(a.world.heights,PagedTerrain);p=a.open_cell_planner();a.update();p.area=(6,6,6,6);p.update_area();p.isolate_area();a.update();a.redraw();self.assertTrue(a.view.region.active(a.world));self.assertEqual([i for i,_ in a.view.frame_rows],[1])
        a.tool.set('Raise');a.brush.set('2');a.strength.set('4');a.snapshot_terrain_stroke('Raise','heights');a.sculpt((6*4096,6*4096));a.finish_edit();a.world.heights.release_cache();self.assertGreater(a.world.heights[192][192],64);a.undo_action();self.assertEqual(a.world.heights[192][192],64);a.redo_action();self.assertGreater(a.world.heights[192][192],64)
        self.assertTrue(a.autosave());r=read_session(a.session_path)[0]['world'];self.assertEqual(r['heights'],a.world.heights);self.assertEqual(len(r['objects']),2)

if __name__=='__main__':unittest.main(verbosity=2)
