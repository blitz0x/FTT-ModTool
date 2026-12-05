import unittest
from unittest.mock import patch
from core import World,Master,export,walk,U,record,group,fid,PERSIST
from ftt.travel.arrival import landing,anchor
from game_preview import start_camera,EYE_HEIGHT
import test_core

class ArrivalTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=3,relief=0,arrival=dict(x=6200,y=8200,offset=48,angle=90,distance=160))
    def test_marker_moves_to_named_cell_and_preview(self):
        p=self.f.root/'move.esm';report=export(self.w,self.f.m,p);r={x.id:x for x in walk(p.read_bytes())};marker=r[0x01000804];cellid=0x01001000+2*(2*16+1)
        self.assertEqual(marker.path[-2:],((6,fid(cellid)),(9,fid(cellid))));self.assertEqual(r[cellid].fields()['EDID'],b'NVFMT_Dustwater_Arrival\0');self.assertEqual(report['arrival_marker']['position'],[6200,8200,568]);cam=start_camera(self.w);self.assertEqual((cam.x,cam.y,cam.z,cam.yaw),(6200,8200,560+EYE_HEIGHT,90))
        path=self.f.root/'world.json';self.w.save(path);self.assertEqual(World.load(path).arrival,self.w.arrival)
    def test_route_positions_and_reversal(self):
        self.w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);self.w.arrival['distance']=-240
        p=self.f.root/'gate.esp';export(self.w,self.f.m,p);r={x.id:x for x in walk(p.read_bytes())};a,b=r[0x01000802],r[0x01000803]
        self.assertEqual(U('<I',a.fields()['XTEL'])[0],b.id);self.assertEqual(U('<I',b.fields()['XTEL'])[0],a.id);self.assertEqual(U('<6f',a.fields()['XTEL'],4)[:3],landing(self.w)[:3]);self.assertEqual(U('<6f',b.fields()['DATA'])[:3],(6200,8200,560))
    def test_mojave_override(self):
        # Synthetic master includes a canonical exterior persistent cell.
        p=self.f.m.path;blob=p.read_bytes();from core import HEADER,Rec,group,record,walk,P,node_count
        recs=list(walk(blob));original=next(r for r in recs if r.typ=='WRLD')
        # Rebuild fixture with a persistent CELL inserted in the existing world children group.
        head=next(walk(blob));head_size=24+len(head.raw);body=blob[head_size:];offset=0;pieces=[]
        while offset<len(body):
            tag,n=U('<4sI',body,offset);part=body[offset:offset+n]
            if part[8:12]==b'WRLD':
                record_len=24+len(original.raw);group_start=24+record_len;children=part[group_start+24:];pc=record('CELL',0x109,[('DATA',b'\0')],PERSIST);part=group(0,'WRLD',part[24:group_start],group(1,original.id,pc,children))
            pieces.append(part);offset+=n
        p.write_bytes(blob[:head_size]+b''.join(pieces));m=Master(p);self.assertEqual(m.mojave_persistent.id,0x109)
        self.w.route=dict(kind='mojave',cell=0x109,door=0x102,x=-7000,y=9900,z=120,angle=180);out=self.f.root/'mojave.esp';export(self.w,m,out);r={x.id:x for x in walk(out.read_bytes())};self.assertEqual(r[0x01000802].path,((0,b'WRLD'),(1,fid(original.id)),(6,fid(0x109)),(8,fid(0x109))));self.assertEqual(r[original.id].data(),original.data());self.assertEqual(r[0x109].data(),m.mojave_persistent.data());self.assertEqual(U('<6f',r[0x01000802].fields()['DATA'])[:3],(-7000,9900,120));self.assertEqual(sum(x.typ=='LAND' for x in r.values()),9)
    def test_out_of_bounds_rejected(self):
        self.w.arrival['x']=13000
        with self.assertRaises(ValueError):self.w.validate()
        self.w.arrival.update(x=20,angle=270);self.w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        with self.assertRaises(ValueError):self.w.validate()
    def test_ui_save_arrival_undo(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();n=a.open_arrival();a.update();v=n.vanilla;v.dest['x'].set('6100');v.save_arrival();self.assertEqual(a.world.arrival['x'],6100);self.assertFalse(v.dirty());n.history(False);self.assertEqual(a.world.arrival['x'],6200);n.history(True);self.assertEqual(a.world.arrival['x'],6100);n.close()
