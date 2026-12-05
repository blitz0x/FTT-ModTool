import tempfile
import unittest
from pathlib import Path
from core import record,group,P,fid
from ftt.navigation.native_nav_evidence import collect,candidate_grid,candidate_connections


def mesh(form,cell,neighbor=None):
    vertices=P('<9f',0,0,0,1,0,0,0,1,0)
    ext=P('<IIH',0,neighbor,0) if neighbor else b''
    grid=P('<I8f',1,1,1,0,0,0,1,1,0)+P('<HH',1,0)
    return record('NAVM',form,[('NVER',P('<I',12)),('DATA',P('<6I',cell,3,1,bool(neighbor),0,0)),('NVVX',vertices),('NVTR',P('<6hI',0,1,2,-1,-1,-1,0)),('NVEX',ext),('NVGD',grid)])

class EvidenceTests(unittest.TestCase):
    def test_candidate_grid(self):
        h=P('<I8f',2,1,1,0,0,0,2,2,0)
        g=h+P('<6H',1,0,1,1,0,0)
        a=candidate_grid(g,2);self.assertTrue(a['decoded']);self.assertEqual(a['unique_triangles'],2)
        self.assertFalse(candidate_grid(g[:-1],2)['decoded']);self.assertFalse(candidate_grid(g,1)['decoded']);self.assertFalse(candidate_grid(g+b'\0',2)['decoded'])
    def test_candidate_connections(self):
        raw=P('<6I',5,1,6,0,1,7)
        a=candidate_connections(raw);self.assertTrue(a['decoded']);self.assertEqual(a['arrays'],[['00000006'],[],['00000007']]);self.assertFalse(candidate_connections(raw[:-1])['decoded']);self.assertFalse(candidate_connections(raw+b'\0')['decoded'])
    def test_matched_evidence_and_readonly(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'FalloutNV.esm'
            external=group(1,10,group(6,20,group(9,20,mesh(30,20,31))),group(6,21,group(9,21,mesh(31,21,30))))
            interior=group(6,22,group(9,22,mesh(32,22)))
            navi=record('NAVI',40,[('NVER',P('<I',12)),('NVMI',P('<IIIhh',0,30,10,0,0)+b'opaque'),('NVMI',P('<IIIhh',0,31,10,1,0)),('NVMI',P('<IIIhh',0,32,22,0,0)),('NVMI',P('<IIIhh',0,99,22,0,0)),('NVCI',P('<5I',30,1,31,0,0))])
            raw=record('TES4',0,[])+group(0,'WRLD',external)+group(0,'CELL',interior)+group(0,'NAVI',navi)
            p.write_bytes(raw);out=collect(p)
            self.assertEqual(out['summary'],{'samples':3,'exterior':2,'interior':1,'matched_maps':3,'candidate_grids':3})
            self.assertEqual(out['source'],'FalloutNV.esm');self.assertNotIn(root,str(out));self.assertEqual(out['missing_neighbors'],[])
            byid={s['form']:s for s in out['samples']};self.assertEqual(byid['0000001E']['map_entries'][0]['grid'],[0,0]);self.assertTrue(byid['0000001E']['connection_entries'][0]['hypothesis']['decoded']);self.assertEqual(p.read_bytes(),raw);self.assertEqual(out["masters"],[]);self.assertEqual(out["navi_records"][0]["map_ownership"],{"local":4});self.assertEqual(out["navi_records"][0]["nonempty_connection_arrays"],[1,0,0])
            self.assertRaises(InterruptedError,collect,p,lambda:True)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'FalloutNV.esm';p.write_bytes(record('TES4',0,[]));self.assertEqual(collect(p)['summary']['samples'],0)

if __name__=='__main__':unittest.main()
