import unittest, json, math
from unittest.mock import patch
from types import SimpleNamespace as E
from core import World,export,walk,U,fid,z,fields,record,group,P
from interiors import new_cell,cell_id,marker_id,object_id,exterior_id
import test_core
class Interiors(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def sample(self):
        w=World(size=1);c=new_cell(w,'Test Bunker');w.interiors.append(c);c['objects']=[dict(slot=0,base=0x101,x=4000,y=4100,offset=-128,scale=1.,angle=45),dict(slot=1,base=0x102,x=4096,y=4096,offset=0,scale=1.,angle=0,link=dict(x=1200,y=1500,offset=8,angle=90,distance=160))];return w,c
    def test_cell_and_link(self):
        w,c=self.sample();p=self.f.root/'test.esm';report=export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())};cell=rs[cell_id(c)];self.assertEqual(cell.fields()['DATA'],b'\1');self.assertEqual(len(cell.fields()['XCLL']),40);self.assertNotIn('XCLC',cell.fields());self.assertEqual([k for k,_ in cell.path],[0,2,3]);self.assertEqual(U('<I',cell.path[1][1])[0],(cell.id&0xffffff)%10)
        self.assertEqual(rs[marker_id(c)].path[-2:],((6,fid(cell.id)),(9,fid(cell.id))));self.assertEqual(U('<6f',rs[object_id(c,c['objects'][0])].fields()['DATA'])[2],-128)
        a=rs[object_id(c,c['objects'][1])];b=rs[exterior_id(c,c['objects'][1])];self.assertEqual(U('<I',a.fields()['XTEL'])[0],b.id);self.assertEqual(U('<I',b.fields()['XTEL'])[0],a.id);self.assertEqual(a.path[-1],(8,fid(cell.id)));self.assertEqual(b.path[-1],(8,fid(0x01000801)));self.assertEqual(report['records']['CELL'],3);self.assertGreater(U('<I',rs[0].fields()['HEDR'],8)[0],b.id&0xffffff)
        q=self.f.root/'project.json';w.save(q);self.assertEqual(World.load(q).interiors,w.interiors)
    def test_existing_route_combined(self):
        w,c=self.sample();w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);p=self.f.root/'test.esp';export(w,self.f.m,p);self.assertEqual(len([r for r in walk(p.read_bytes()) if r.typ=='CELL']),4)
    def test_dlc(self):
        from dlc import load_data
        body=group(0,'STAT',record('STAT',0x01000123,[('EDID',z('DLCWall'))]));(self.f.root/'DeadMoney.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body);m=load_data(self.f.root);w,c=self.sample();c['objects'][0]['base']=0x10000123;p=self.f.root/'dlc.esm';export(w,m,p);rs={r.id:r for r in walk(p.read_bytes())};self.assertEqual(rs[0x02010000].fields()['NAME'],fid(0x01000123));self.assertEqual(U('<I',rs[0x02010001].fields()['XTEL'])[0],0x02020001)
    def test_invalid(self):
        w,c=self.sample();c['objects'][1]['link']['y']=-1;self.assertRaises(ValueError,w.validate);c['objects'][1]['link']['y']=1500;c['objects'][1]['base']=0x101;self.assertRaises(ValueError,export,w,self.f.m,self.f.root/'bad.esm')
    def test_gui(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=World(size=1);a.sync();d=a.open_interiors();a.update()
        with patch('interior_ui.simpledialog.askstring',return_value='Test room'):d.create_cell()
        d.asset=self.f.m.entries[0x101];d.tool.set('Place');a.update();d.draw();x,y,_=d.camera.project(4096,4096,0);d.click(E(x=x,y=y));self.assertEqual(len(d.cell()['objects']),1);d.vars['offset'].set('128');d.apply_transform();self.assertEqual(d.obj()['offset'],128);d.history(False);self.assertEqual(d.obj()['offset'],0);d.history(True);self.assertEqual(d.obj()['offset'],128);d.duplicate();self.assertEqual(len(d.cell()['objects']),2);d.close();self.assertTrue(a.autosave());self.assertEqual(__import__('session').load_session(a.session_path)['world']['interiors'][0]['name'],'Test room')
