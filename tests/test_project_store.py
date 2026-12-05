import base64, os, sqlite3, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from core import World
from project_store import read,write,migrate,is_container,compact
from session import stamp,read_session
from multiworld import project_content

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def sample(self):
        import random
        payload=base64.b64encode(random.Random(1).randbytes(3*1024*1024)).decode('ascii')
        return {'name':'Demo','objects':[{'x':1}], 'project_characters':{'npc':{'rows':[['private','sig',payload]],'assets':{'head.dds':payload},'bundle':'YWJj','face_paint_layers':{'archive':'dGVzdA=='}}},'shared_bodies':{'male':{'assets':{'body.nif':payload},'outfit_assets':{'armor.nif':'YWJj'}}}}
    def test_roundtrip_dedup_and_incremental(self):
        d=self.sample();p=self.root/'demo.ftt';stats=write(p,d,expected=None)
        self.assertEqual(stats['binary_bytes_written'],3*1024*1024+7)
        self.assertEqual(stats['hashed'],3)  # same immutable payload aliases hash only once
        self.assertLess(p.stat().st_size,4*1024*1024)
        loaded=read(p);self.assertEqual(loaded,d)
        row=loaded['project_characters']['npc'];self.assertIs(row['rows'][0][2],row['assets']['head.dds'])
        changed={**loaded,'objects':[{'x':2}]}
        with patch('project_store._put_blob',side_effect=AssertionError('Unchanged asset hashed')):
            stats=write(p,changed,previous=loaded,expected=stamp(p))
        self.assertEqual(stats['sections_written'],1);self.assertEqual(stats['binary_bytes_written'],0);self.assertEqual(read(p),changed)
        # Editing sliders or adding character metadata must not rewrite assets.
        updated={**changed,'project_characters':{'npc':{**row,'sliders':{'Chest':20}}}}
        with patch('project_store._put_blob',side_effect=AssertionError('Unchanged asset hashed')):
            stats=write(p,updated,previous=changed,expected=stamp(p))
        self.assertGreater(stats['reused'],0);self.assertEqual(read(p),updated)
    def test_rollback_conflict_and_corruption(self):
        d=self.sample();p=self.root/'demo.ftt';write(p,d)
        changed={**d,'name':'Changed','project_characters':{'npc':{'bundle':'eHl6'}}}
        with patch('project_store._put_blob',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):write(p,changed,previous=d)
        self.assertEqual(read(p),d)
        with self.assertRaises(OSError):write(p,changed,expected=[0,0])
        with closing(sqlite3.connect(p)) as db:
            db.execute('UPDATE chunks SET data=? WHERE digest=(SELECT digest FROM blobs WHERE chars=4)',(b'bad',));db.commit()
        with self.assertRaises(ValueError):read(p)
    def test_migration_preserves_original_and_identity(self):
        p=self.root/'test.nvfw.json';w=World(size=1);w.save(p);before=p.read_bytes()
        t=migrate(p,w.__dict__,expected=stamp(p));self.assertEqual(t.name,'test.ftt');self.assertEqual(p.read_bytes(),before);self.assertEqual(World.load(t),w)
        t2=migrate(p,w.__dict__,expected=stamp(p));self.assertEqual(t2.name,'test-2.ftt');self.assertEqual(World.load(t2),w)
    def test_recovery_and_reclaim(self):
        d=self.sample();p=self.root/'session.ftt';data={'version':1,'world':d,'project':None};write(p,data,'session')
        self.assertEqual(read_session(p)[0],data)
        update={**data,'world':{**d,'project_characters':{},'shared_bodies':{}}};write(p,update,'session',previous=data)
        with closing(sqlite3.connect(p)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM blobs').fetchone()[0],0)
            self.assertGreater(db.execute('PRAGMA freelist_count').fetchone()[0],0)
        before,after=compact(p,'session',expected=stamp(p));self.assertLess(after,before);self.assertEqual(read_session(p)[0],update)
    def test_noncanonical_text_is_lossless(self):
        p=self.root/'file.ftt';d={'project_characters':{'npc':{'assets':{'a':'☃invalid==','b':'YR=='}}}};write(p,d);self.assertEqual(read(p),d)
    def test_recovery_external_replacement_rejected(self):
        from session import write_recovery
        p=self.root/'session.ftt';d={'version':1,'world':self.sample(),'project':None};write_recovery(p,d,expected=None);old=stamp(p)
        external={**d,'project':'external'};write_recovery(p,external,expected=old)
        with self.assertRaises(OSError):write_recovery(p,d,d,expected=old)
        self.assertEqual(read_session(p)[0],external)
    def test_refuse_non_ftt(self):
        p=self.root/'file.ftt';p.write_text('original')
        with self.assertRaises(ValueError):write(p,{'name':'x'})
        self.assertEqual(p.read_text(),'original')
