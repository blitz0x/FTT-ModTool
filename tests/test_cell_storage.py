"""Regression coverage for the cell-addressed v3/v4 project store."""
import base64
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from core import World,export
from multiworld import add,switch,project_content,remove
from world_capacity import expand_terrain
from edit_history import clone_world
from session import stamp,read_session,write_recovery
from project_store import (read,write,read_cells,compressed_copy,compact,sections,encode,
                           _schema,_pack,_UNSET,CELL_VERSION,CELL_COMPRESSED_VERSION)
from cell_storage import key,TerrainTile
from test_world_capacity import obj


def legacy(path,data,kind='project',compressed=False):
    # Reproduce the preview.92 schema and top-level section packing; this
    # fixture must not go through the new partitioning writer.
    with closing(sqlite3.connect(path)) as db:
        db.execute('PRAGMA foreign_keys=ON');_schema(db,kind,compressed,cell_based=False)
        known=set();stats={'hashed':0,'reused':0,'binary_bytes_written':0};memo={}
        for name,value in sections(data,kind,False).items():
            refs=set();packed=_pack(db,value,_UNSET,_UNSET,(name,),known,refs,stats,memo)
            db.execute('INSERT INTO sections VALUES (?,?)',(name,encode(packed)))
            db.executemany('INSERT INTO refs VALUES (?,?)',((name,digest) for digest in refs))
        db.commit()


class CellStorageTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.path=self.root/'world.ftt'
    def world(self):
        w=World(size=3,size_y=2,relief=0,auto_navigation=False)
        w.heights[32][32]=65;w.heights[-1][-1]=66
        w.objects=[obj(7,x=100,y=100),obj(3,x=5000,y=5000),obj(2,x=200,y=200),obj(5,x=8192,y=200)]
        w.paint={str(32*w.n+32):{'100':80},str(w.n*w.ny-1):{'100':50},'0':{'100':120}}
        return w
    def names(self,path=None):
        with closing(sqlite3.connect(path or self.path)) as db:return {n for n, in db.execute('SELECT name FROM sections')}
    def version(self,path=None):
        with closing(sqlite3.connect(path or self.path)) as db:return db.execute('PRAGMA user_version').fetchone()[0]
    def test_roundtrip_and_shared_edges(self):
        w=self.world();d=vars(w);write(self.path,d)
        self.assertEqual(read(self.path),d);self.assertEqual(self.version(),CELL_VERSION)
        names=self.names();self.assertNotIn('heights',names);self.assertNotIn('objects',names);self.assertNotIn('paint',names)
        self.assertEqual(len([n for n in names if n.startswith('cell:0:h:')]),6)
        cells=read_cells(self.path,0,(0,0,2,1));self.assertEqual(sum(sum(map(len,v['heights'])) for v in cells.values()),w.n*w.ny)
        self.assertEqual(cells[1,1]['heights'][0][0],65);self.assertEqual(cells[2,1]['heights'][-1][-1],66)
        self.assertEqual(cells[1,1]['paint']['0'],{'100':80});self.assertEqual(cells[2,1]['paint']['1088'],{'100':50})
        self.assertEqual([o['slot'] for o in cells[0,0]['objects']],[7,2]);self.assertEqual([o['slot'] for o in read(self.path)['objects']],[7,3,2,5])
    def test_one_vertex_and_paint_save_only_changed_cell(self):
        w=self.world();write(self.path,vars(w));prior=clone_world(vars(w));w.heights[32][32]+=1
        with patch.object(TerrainTile,'materialize',autospec=True,side_effect=TerrainTile.materialize) as materialize:
            stats=write(self.path,vars(w),previous_content=project_content(prior),expected=stamp(self.path))
        self.assertEqual(stats['sections_written'],1);self.assertEqual(stats['cell_sections_encoded'],1);self.assertEqual(materialize.call_count,1)
        self.assertEqual(read(self.path),vars(w));prior=clone_world(vars(w));w.paint[str(32*w.n+32)]={'100':90}
        stats=write(self.path,vars(w),previous=prior);self.assertEqual(stats['sections_written'],1);self.assertEqual(stats['cell_sections_written'],1)
        prior=clone_world(vars(w));w.name='Renamed';stats=write(self.path,vars(w),previous=prior);self.assertEqual(stats['cell_sections_encoded'],0);self.assertEqual(stats['sections_written'],1)
    def test_object_move_delete_reorder(self):
        w=self.world();write(self.path,vars(w));prior=clone_world(vars(w));w.objects[1]['x']=9000
        stats=write(self.path,vars(w),previous=prior);self.assertEqual(stats['cell_sections_written'],1);self.assertEqual(stats['cell_sections_deleted'],1)
        self.assertEqual(read_cells(self.path,0,(1,1,1,1))[1,1]['objects'],[]);self.assertEqual(read_cells(self.path,0,(2,1,2,1))[2,1]['objects'][0]['slot'],3)
        prior=clone_world(vars(w));w.objects.reverse();write(self.path,vars(w),previous=prior);self.assertEqual(read(self.path),vars(w))
        prior=clone_world(vars(w));w.objects=[];w.paint={};write(self.path,vars(w),previous=prior);self.assertEqual(read(self.path),vars(w));self.assertFalse(any(':o:' in n or ':p:' in n for n in self.names()))
    def test_world_switch_expansion_and_removal(self):
        w=add(self.world(),'Next','Next',2,relief=0,size_y=3);w.objects=[obj(9,x=5000,y=7000)];write(self.path,vars(w));prior=clone_world(vars(w));w=switch(w,0)
        stats=write(self.path,vars(w),previous_content=project_content(prior),expected=stamp(self.path));self.assertEqual(stats['cell_sections_written'],0);self.assertEqual(stats['cell_sections_deleted'],0)
        prior=clone_world(vars(w));w=expand_terrain(w,5,4);write(self.path,vars(w),previous_content=project_content(prior),expected=stamp(self.path));self.assertEqual(read(self.path),vars(w));self.assertEqual(read_cells(self.path,0,(2,1,2,1))[2,1]['heights'][-1][-1],w.heights[63][95])
        prior=clone_world(vars(w));w=remove(w,1);write(self.path,vars(w),previous=prior);self.assertFalse(any(n.startswith('cell:1:') for n in self.names()));self.assertEqual(read(self.path),vars(w))
    def test_legacy_and_compressed_migration(self):
        for compressed in (False,True):
            with self.subTest(compressed=compressed):
                p=self.root/f'legacy-{compressed}.ftt';w=add(self.world(),'Next','Next',1,relief=0);w.global_textures={'textures/a.dds':base64.b64encode(b'a'*8000).decode()};d=vars(w)
                legacy(p,d,compressed=compressed);self.assertEqual(self.version(p),2 if compressed else 1);self.assertEqual(read(p),d)
                with self.assertRaises(ValueError):read_cells(p,0,(0,0,0,0))
                with patch('project_store._put_blob',side_effect=AssertionError('Existing asset rewritten')):
                    stats=write(p,d,previous_content=project_content(d),expected=stamp(p))
                self.assertEqual(stats['binary_bytes_written'],0);self.assertEqual(read(p),d);self.assertEqual(self.version(p),CELL_COMPRESSED_VERSION if compressed else CELL_VERSION)
                with closing(sqlite3.connect(p)) as db:self.assertEqual(db.execute('SELECT codec FROM blobs').fetchone()[0],'base64-packed' if compressed else 'base64')
                dest=self.root/f'copy-{compressed}.ftt';compressed_copy(p,dest);compact(dest);self.assertEqual(read(dest),d)
    def test_rollback_during_migration_and_cell_write(self):
        w=self.world();d=vars(w);legacy(self.path,d);before=self.path.read_bytes();prior=clone_world(d);w.heights[32][32]+=1
        with patch.object(TerrainTile,'materialize',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):write(self.path,d,previous=prior,expected=stamp(self.path))
        self.assertEqual(self.version(),1);self.assertEqual(read(self.path),prior);self.assertEqual(self.path.read_bytes(),before)
        write(self.path,prior);before=self.path.read_bytes()
        with patch.object(TerrainTile,'materialize',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):write(self.path,d,previous=prior)
        self.assertEqual(read(self.path),prior);self.assertEqual(self.path.read_bytes(),before)
        with self.assertRaises(OSError):write(self.path,d,previous=prior,expected=[0,0])
    def test_recovery_upgrade_and_incremental(self):
        w=self.world();d={'world':vars(w),'version':1,'project':None};legacy(self.path,d,'session');self.assertEqual(read_session(self.path)[0],d)
        prior=deepcopy(d);w.heights[0][0]+=1;write_recovery(self.path,d,prior,expected=stamp(self.path));self.assertEqual(read_session(self.path)[0],d)
        prior=deepcopy(d);w.heights[0][0]+=1;stats=write_recovery(self.path,d,prior,expected=stamp(self.path));self.assertEqual(stats['sections_written'],1);self.assertEqual(read_cells(self.path,0,(0,0,0,0),'session')[0,0]['heights'][0][0],w.heights[0][0])
    def test_partial_reader_does_not_decode_unselected_data(self):
        w=self.world();write(self.path,vars(w))
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('UPDATE sections SET metadata=? WHERE name=?',('INVALID JSON',key(0,'h',2,1)));db.commit()
        self.assertEqual(read_cells(self.path,0,(0,0,0,0))[0,0]['heights'][0][0],w.heights[0][0])
        with self.assertRaises(ValueError):read_cells(self.path,0,(2,1,2,1))
        with self.assertRaises(ValueError):read(self.path)
    def test_corruption_missing_cell_data_is_rejected(self):
        for condition in ("name='cell:0:h:1:1'","name='cell:0:p:1:1'","name='cell:0:o:1:1'","name LIKE 'cell:%'"):
            with self.subTest(condition=condition):
                self.path.unlink(missing_ok=True);write(self.path,vars(self.world()))
                with closing(sqlite3.connect(self.path)) as db:db.execute('DELETE FROM sections WHERE '+condition);db.commit()
                with self.assertRaises(ValueError):read(self.path)
    def test_native_export_bytes_identical_after_save(self):
        import test_core
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=self.world();w.paint={};w.validate();a=self.root/'a.esm';b=self.root/'b.esm';export(w,f.m,a);write(self.path,vars(w));export(World.load(self.path),f.m,b);self.assertEqual(a.read_bytes(),b.read_bytes())
