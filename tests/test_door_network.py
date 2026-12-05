import unittest
from unittest.mock import patch
from core import World,export,walk,U,fid
from interiors import new_cell
from ftt.travel.door_network import connect,disconnect,pairs,graph,prune,ref_id,arrival
import test_core

def door(slot,x=1600,y=1800):return dict(slot=slot,base=0x102,x=x,y=y,offset=32,angle=90,scale=1.)
class NetworkTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f;self.w=World(size=1);self.w.objects=[door(0),door(1,2300)]
        for n in ('House','Basement','Isolated'):
            c=new_cell(self.w,n);c['objects']=[door(0,4000,4000),door(1,4400,4000)];self.w.interiors.append(c)
    def test_chain_and_export(self):
        w,m=self.w,self.f.m;connect(w,m,(-1,0),(0,0),'Front');connect(w,m,(0,1),(1,0),'Stairs',reverse_b=True)
        n,e,d=graph(w);self.assertEqual(d,{-1:0,0:1,1:2});self.assertNotIn(2,d)
        p=self.f.root/'test.esm';export(w,m,p);refs={r.id:r for r in walk(p.read_bytes()) if r.typ=='REFR'}
        self.assertEqual(sum('XTEL' in r.fields() for r in refs.values()),4)
        for k,(other,l) in pairs(w).items():self.assertEqual(U('<I',refs[ref_id(k)].fields()['XTEL'])[0],ref_id(other))
        self.assertEqual(U('<6f',refs[ref_id((-1,0))].fields()['DATA'])[:2],(1600.,1800.));self.assertEqual(U('<6f',refs[ref_id((0,1))].fields()['XTEL'],4)[:3],arrival(w,(1,0),-160)[:3])
        w.objects[0]['x']=1700;export(w,m,p);rs={r.id:r for r in walk(p.read_bytes())};self.assertEqual(U('<6f',rs[ref_id((0,0))].fields()['XTEL'],4)[0],1860.)
        q=self.f.root/'project.json';w.save(q);self.assertEqual(World.load(q).door_links,w.door_links)
    def test_replacement_and_delete(self):
        w,m=self.w,self.f.m;connect(w,m,(-1,0),(0,0));old=w.door_links.copy()
        with self.assertRaises(ValueError):connect(w,m,(-1,0),(1,0))
        self.assertEqual(w.door_links,old)
        with self.assertRaises(ValueError):connect(w,m,(-1,0),(-1,0),replace=True)
        self.assertEqual(w.door_links,old);connect(w,m,(-1,0),(1,0),replace=True);self.assertNotIn((0,0),pairs(w));w.objects.pop(0);self.assertEqual(prune(w),1);w.objects.append(door(0));self.assertFalse(w.door_links)
    def test_legacy_unchanged_and_adoption(self):
        from ftt.travel.travel import set_link
        w,m=self.w,self.f.m;set_link(w,m,0,0,dict(x=2400,y=2400,angle=0,offset=0,distance=160));self.assertIn((-1,0),graph(w)[1]);connect(w,m,(-1,0),(0,0),replace=True);self.assertNotIn('link',w.interiors[0]['objects'][0]);disconnect(w,(-1,0));self.assertFalse(w.door_links);self.assertEqual(len(w.objects),2)
    def test_dlc_remapped_teleports(self):
        from core import group,record,z
        from dlc import load_data,SLOTS
        from test_records import plugin
        plugin(self.f.root/'HonestHearts.esm',['FalloutNV.esm'],[group(0,'DOOR',record('DOOR',0x01000800,[('EDID',z('DLCEntrance'))]))])
        m=load_data(self.f.root);w=self.w;w.objects[0]['base']=(SLOTS['honesthearts.esm']<<24)|0x800;connect(w,m,(-1,0),(0,0));out=self.f.root/'Mixed.esm';export(w,m,out);rs={r.id:r for r in walk(out.read_bytes())};self.assertEqual(rs[0x02003000].fields()['NAME'],fid(0x01000800));self.assertEqual(U('<I',rs[0x02003000].fields()['XTEL'])[0],0x02010000);self.assertEqual(U('<I',rs[0x02010000].fields()['XTEL'])[0],0x02003000)
    def test_moderate_chain(self):
        w,m=self.w,self.f.m
        for i in range(29):
            c=new_cell(w,f'Room {i}');c['objects']=[door(0,4000,4000),door(1,4400,4000)];w.interiors.append(c)
        connect(w,m,(-1,0),(0,0))
        for i in range(31):connect(w,m,(i,1),(i+1,0))
        self.assertEqual(graph(w)[2][31],32);out=self.f.root/'Large.esm';export(w,m,out);self.assertEqual(sum(r.typ=='REFR' and 'XTEL' in r.fields() for r in walk(out.read_bytes())),64)
    def test_ui_pair_graph_and_focus(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();a.selected=0;n=a.open_door_network();a.update();self.assertEqual(n.keys[0],(-1,0));n.apply_picked_door(1,(0,0));n.save_pair();a.update();self.assertEqual(len(a.world.door_links),1);self.assertIn('2 unreachable',n.map_summary.get());n.history(False);self.assertFalse(a.world.door_links);n.history(True);self.assertEqual(len(a.world.door_links),1);n.close();a.focus_door((0,0));a.update();win=a.interior_window;self.assertEqual(win.obj_slot,0);win.draw();self.assertTrue(win.canvas.find_withtag('door-index:0'));win.close();a.focus_door((-1,0));a.update();self.assertTrue(a.canvas.find_withtag('door-slot:0'));a.delete_object();self.assertFalse(a.world.door_links);a.undo_action();self.assertEqual(len(a.world.door_links),1)
