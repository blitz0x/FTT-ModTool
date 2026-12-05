import unittest, time
from dataclasses import replace
from unittest.mock import patch
from core import World, export, walk, fields, sub, P, U, record, group
from ftt.navigation.nav_finalize import audit_plugin,audit_records,audit_world,master_evidence
from ftt.navigation.navigation import nav_id
import test_core

class FinalizationTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=2,relief=0);self.w.navigation={'export':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}}
    def export(self):
        p=self.f.root/'Nav.esm';report=export(self.w,self.f.m,p);return p.read_bytes(),report
    def records(self):return [r for r in walk(self.export()[0]) if r.typ=='NAVM']
    def modify(self,r,change):
        f=r.fields();change(f);return replace(r,raw=b''.join(sub(k,v) for k,v in f.items()))
    def test_audit_geometry_and_export_report(self):
        b,r=self.export();a=audit_world(self.w);self.assertEqual(a,audit_plugin(b));self.assertEqual(r['navigation_preflight'],a);self.assertEqual(a['triangles'],1024);self.assertEqual(a['border_edges'],16);self.assertEqual(a['regions'],1);self.assertEqual(a['nvgd'],0);self.assertFalse(a['navi_written']);self.assertFalse(any(r.typ=='NAVI' for r in walk(b)))
    def test_bad_indices(self):
        rs=self.records();rs[0]=self.modify(rs[0],lambda f:f.update(NVTR=P('<h',32767)+f['NVTR'][2:]));self.assertRaisesRegex(ValueError,'vertex index',audit_records,rs)
    def test_missing_both_sides(self):
        def remove(f):
            ts=list(__import__('struct').iter_unpack('<6hI',f['NVTR']));out=[]
            for t in ts:
                t=list(t)
                for i in range(3):
                    if t[6]&(1<<i):t[3+i]=-1;t[6]&=~(1<<i)
                out.append(P('<6hI',*t))
            d=list(U('<6I',f['DATA']));d[3]=0;f.update(DATA=P('<6I',*d),NVTR=b''.join(out));f.pop('NVEX')
        rs=[self.modify(r,remove) for r in self.records()];self.assertRaisesRegex(ValueError,'missing shared cell-border link',audit_records,rs)
    def test_missing_destination(self):
        self.assertRaisesRegex(ValueError,'external mesh missing',audit_records,self.records()[:1])
    def test_bad_triangle(self):
        rs=self.records();rs[0]=self.modify(rs[0],lambda f:f.update(NVTR=f['NVTR'][2:4]+f['NVTR'][:2]+f['NVTR'][4:]));self.assertRaisesRegex(ValueError,'inverted triangle',audit_records,rs)
    def test_bad_record_count(self):
        rs=self.records();rs[0]=self.modify(rs[0],lambda f:f.update(NVEX=f['NVEX'][:-10]));self.assertRaisesRegex(ValueError,'count mismatch',audit_records,rs)
    def test_cancel(self):self.assertRaises(InterruptedError,audit_world,self.w,lambda:True)
    def test_master_evidence(self):
        p=self.f.root/'FalloutNV.esm';original=p.read_bytes();grid=P('<I8f',2,*range(8))+b'abcdef';navi=record('NAVI',0x300,[('NVER',P('<I',12)),('NVMI',P('<IIIhh',3,0x400,0x500,-1,2)+b'a'),('NVMI',P('<IIIhh',3,0x401,0x500,-2,3)+b'bc'),('NVCI',b'\0'*12)]);data=original+group(0,'NAVI',navi)+record('NAVM',0x400,[('NVGD',grid)]);p.write_bytes(data);out=master_evidence(p);self.assertEqual(len(out['map_entries']),2);self.assertEqual(out['map_entries'][0]['grid'],[-1,2]);self.assertEqual(out['map_entries'][1]['tail_bytes'],2);self.assertEqual(out['grids'][0]['divisor'],2);self.assertEqual(out['grids'][0]['tail_bytes'],6);self.assertEqual(out['connection_lengths'],[12]);self.assertEqual(p.read_bytes(),data)
    def test_ui(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;a.sync();d=a.open_navigation();a.update()
        def wait():
            until=time.monotonic()+10
            while d.generation and time.monotonic()<until:a.update();time.sleep(.02)
            self.assertIsNone(d.generation)
        d.check_finalization();wait();self.assertIn('1,024 triangles',d.status.get());d.check_master_examples();wait();self.assertIn('Observed 0 NVGD',d.status.get())
        dest=self.f.root/'evidence.json';sample={'summary':{'samples':1,'exterior':1,'interior':0,'matched_maps':1},'samples':[{'form':'00000001'}]}
        with patch('ftt.navigation.native_nav_evidence.collect',return_value=sample),patch('ftt.navigation.navigation_ui.filedialog.asksaveasfilename',return_value=str(dest)):
            d.share_native_evidence();wait()
        self.assertEqual(__import__('json').loads(dest.read_text()),sample);self.assertIn('Saved 1 matched navigation samples',d.status.get());d.close()

if __name__=='__main__':unittest.main()
