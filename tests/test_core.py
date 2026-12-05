import tempfile, unittest, struct
from pathlib import Path
from core import *

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); path=self.root/'FalloutNV.esm'
        world=World(size=1)
        body=group(0,'LTEX',record('LTEX',0x100,[('EDID',z('TestGround'))]))+group(0,'STAT',record('STAT',0x101,[('EDID',z('TestRock')),('MODL',z('rock.nif'))]),record('STAT',0x108,[('EDID',z('COCMarkerHeading'))]))+group(0,'DOOR',record('DOOR',0x102,[('EDID',z('TestDoor'))]))+group(0,'CELL',group(2,0,group(3,0,record('CELL',0x103,[('EDID',z('TestInterior')),('DATA',b'\1')]))))+group(0,'WRLD',record('WRLD',0x104,[('EDID',z('WastelandNV')),('CNAM',fid(0x105))]),group(1,0x104,group(4,0,group(5,0,record('CELL',0x106,[('DATA',b'\0'),('XCLC',P('<iii',0,0,0))]),group(6,0x106,group(9,0x106,record('LAND',0x107,land_parts(world,0,0,0x100,fid(7)))))))))
        path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.m=Master(path)
    def tearDown(self):self.tmp.cleanup()
    def test_world_master(self):
        w=World(); p=self.root/'Test.esm'; report=export(w,self.m,p);self.assertEqual(report['records']['LAND'],64); self.assertEqual(report['records']['CELL'],65); self.assertTrue(list(walk(p.read_bytes()))[0].flags&1)
    def test_route_and_objects(self):
        w=World(size=2,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30),objects=[dict(slot=0,base=0x101,x=100,y=200,scale=1,angle=90,offset=8)]);p=self.root/'Test.esp';export(w,self.m,p); refs=[r for r in walk(p.read_bytes()) if r.typ=='REFR'];self.assertEqual(len(refs),4);doors=[r for r in refs if 'XTEL' in r.fields()];self.assertEqual(len(doors),2);self.assertEqual(U('<I',doors[0].fields()['XTEL'])[0],doors[1].id);self.assertEqual(U('<I',doors[1].fields()['XTEL'])[0],doors[0].id);self.assertEqual([k for k,_ in doors[0].path],[0,2,3,6,8]);self.assertEqual([k for k,_ in doors[1].path],[0,1,6,8]);self.assertRaises(ValueError,export,w,self.m,self.root/'No.esm')
    def test_arrival_marker(self):
        for route in (None,dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)):
            w=World(size=1,route=route); w.heights=[[80]*w.n for _ in range(w.n)]; p=self.root/('Marker.esp' if route else 'Marker.esm')
            report=export(w,self.m,p); recs=list(walk(p.read_bytes())); cell=next(r for r in recs if r.typ=='CELL' and r.fields().get('EDID')==z(w.edid+'_Arrival')); marker=next(r for r in recs if r.typ=='REFR' and r.fields().get('EDID')==z(w.edid+'_ArrivalMarker'))
            self.assertEqual(U('<I',marker.fields()['NAME'])[0],0x108); self.assertEqual(marker.path[-2:],((6,fid(cell.id)),(9,fid(cell.id)))); self.assertEqual(U('<6f',marker.fields()['DATA']),(2048.,1888. if route else 2048.,648.,0.,0.,0.)); self.assertEqual(report['arrival_marker']['position'][2],648.)
    def test_missing_arrival_marker_rejected(self):
        self.m.entries.pop(0x108); p=self.root/'Missing.esm'
        with self.assertRaisesRegex(ValueError,'COCMarkerHeading'): export(World(size=1),self.m,p)
        self.assertFalse(p.exists())
    def test_save_reload(self):
        w=World(size=2,seed=765);p=self.root/'project.json';w.save(p);self.assertEqual(World.load(p).__dict__,w.__dict__)
    def test_seams(self):
        w=World(size=2); a=decode_height(dict(land_parts(w,0,0,0,fid(7)))['VHGT']);b=decode_height(dict(land_parts(w,1,0,0,fid(7)))['VHGT']);c=decode_height(dict(land_parts(w,0,1,0,fid(7)))['VHGT']);self.assertEqual([r[-1] for r in a],[r[0] for r in b]);self.assertEqual(a[-1],c[0])
    def test_invalid_slope(self):
        w=World(size=1);w.heights[0][0]+=500;self.assertRaises(ValueError,export,w,self.m,self.root/'No.esm')
    def test_extended_and_compressed(self):
        blob=b'x'*70000;self.assertEqual(dict(fields(sub('TEST',blob)))['TEST'],blob);raw=sub('EDID',z('Compressed'));r=next(walk(record('STAT',123,P('<I',len(raw))+zlib.compress(raw),COMP)));self.assertEqual(r.fields()['EDID'],z('Compressed'))
    def test_duplicate_slots_rejected(self):
        o=dict(slot=0,base=0x101,x=100,y=200);w=World(size=1,objects=[o,o]);self.assertRaises(ValueError,export,w,self.m,self.root/'No.esm')
    def test_archive_matches_loose_plugin(self):
        w=World(size=2); loose=self.root/'Loose.esm'; archive=self.root/'Custom mod.zip'
        export(w,self.m,loose); report=export_archive(w,self.m,archive)
        with zipfile.ZipFile(archive) as zf:
            self.assertEqual(zf.namelist(),[w.edid+'.esm']); self.assertEqual(zf.read(w.edid+'.esm'),loose.read_bytes()); self.assertIsNone(zf.testzip())
            self.assertEqual(zf.getinfo(w.edid+'.esm').compress_type,zipfile.ZIP_DEFLATED)
        self.assertEqual(report['plugin'],w.edid+'.esm'); self.assertFalse((self.root/(w.edid+'.esm')).exists())
    def test_route_archive_uses_esp(self):
        w=World(size=1,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)); archive=self.root/'Route.zip'
        export_archive(w,self.m,archive)
        with zipfile.ZipFile(archive) as zf:
            self.assertEqual(zf.namelist(),[w.edid+'.esp']); self.assertFalse(next(walk(zf.read(w.edid+'.esp'))).flags&1)
        old=archive.read_bytes(); w.heights[0][0]+=500
        with self.assertRaises(ValueError):export_archive(w,self.m,archive)
        self.assertEqual(archive.read_bytes(),old)
if __name__=='__main__':unittest.main(verbosity=2)
