import unittest, math
from unittest.mock import patch
from core import *
from world_gates import gates,gate_ids,put
from ftt.travel.door_network import graph,VANILLA
from preview_travel import portals
from vanilla_interior import load_mojave_scene
from types import SimpleNamespace
import test_core

class GateTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=2,relief=0,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30))
    def add_mojave(self):
        p=self.f.m.path;blob=p.read_bytes();rec=next(r for r in walk(blob) if r.typ=='WRLD');old=group(0,'WRLD',record('WRLD',rec.id,rec.data(),rec.flags,rec.version),group(1,rec.id,group(4,0,group(5,0,record('CELL',0x106,[('DATA',b'\0'),('XCLC',P('<iii',0,0,0))]),group(6,0x106,group(9,0x106,record('LAND',0x107,land_parts(World(size=1),0,0,0x100,fid(7)))))))))
        self.assertIn(old,blob)
        terrain=World(size=1,relief=0);terrain.heights=[[80]*33 for _ in range(33)]
        ref=lambda i,x,y:record('REFR',i,[('NAME',fid(0x101)),('DATA',P('<6f',x,y,640,0,0,0))])
        neg=group(4,P('<hh',0,-1),group(5,P('<hh',0,-1),record('CELL',0x111,[('DATA',b'\0'),('XCLC',P('<iii',-1,0,0))]),group(6,0x111,group(9,0x111,record('LAND',0x112,land_parts(terrain,0,0,0x100,fid(7))),ref(0x500,-1000,500)))))
        pc=record('CELL',0x109,[('DATA',b'\0')],PERSIST)
        # keep existing world children
        start=24+24+len(rec.raw);children=old[start+24:]
        new=group(0,'WRLD',record('WRLD',rec.id,rec.data(),rec.flags,rec.version),group(1,rec.id,pc,group(6,0x109,group(8,0x109,ref(0x501,-1500,500),ref(0x502,1000,500))),children,neg))
        p.write_bytes(blob.replace(old,new));self.f.m=Master(p)
    def test_shared_cell_distinct_teleports_and_save(self):
        w=self.w;put(w,1,dict(w.route,x=400,y=700),dict(x=5000,y=5000,angle=90));put(w,3,dict(w.route,x=800,y=900),dict(x=6200,y=6000,angle=0))
        p=self.f.root/'gates.esp';report=export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())};self.assertEqual(report['gate_count'],3)
        for s,q,a in gates(w):
            i,j=gate_ids(s);self.assertEqual(U('<I',rs[i].fields()['XTEL'])[0],j);self.assertEqual(U('<I',rs[j].fields()['XTEL'])[0],i);self.assertEqual(rs[i].path[-2:],((6,fid(0x103)),(8,fid(0x103))))
        self.assertEqual(len([r for r in rs.values() if r.id==0x103]),1);self.assertEqual(len(list(portals(w,-1,self.f.m))),3);self.assertIn(VANILLA-3,graph(w,self.f.m)[0]);w.save(self.f.root/'world.json');self.assertEqual(World.load(self.f.root/'world.json').extra_gates,w.extra_gates)
        put(w,0,None,w.arrival);report=export(w,self.f.m,p);self.assertEqual(report['gate_count'],2);self.assertEqual(report['arrival_marker']['position'][:2],[2048,2048]);self.assertRaises(ValueError,export,w,self.f.m,self.f.root/'bad.esm')
    def test_overlapping_and_conflicting_gates_rejected(self):
        from world_gates import validate_extra
        put(self.w,1,dict(self.w.route,x=500,y=700),dict(self.w.arrival))
        with self.assertRaisesRegex(ValueError,'overlaps'):validate_extra(self.w)
        put(self.w,1,dict(self.w.route),dict(x=5000,y=5000))
        with self.assertRaisesRegex(ValueError,'overlaps'):validate_extra(self.w)
    def test_mojave_scene_and_mixed_export(self):
        self.add_mojave();m=self.f.m;refs,_,mesh,obj=load_mojave_scene(m,(-1,0));self.assertEqual({o['ref'] for o in refs},{0x500,0x501});self.assertTrue(all(not o['movable'] for o in refs));self.assertEqual(mesh.bounds[2],(640,640));self.assertEqual(obj['x'],-4096)
        for s,x in [(1,-1000),(2,-2000)]:put(self.w,s,dict(kind='mojave',cell=0x109,door=0x102,x=x,y=500,z=640,angle=0,landing=dict(x=x+20,y=600,z=648,angle=90)),dict(x=3000+s*1000,y=5000))
        p=self.f.root/'mixed.esp';export(self.w,m,p);rs=list(walk(p.read_bytes()));self.assertEqual(sum(r.id==0x109 for r in rs),1);self.assertEqual(sum(r.typ=='WRLD' for r in rs),2);self.assertFalse(any(r.id in (0x500,0x501,0x502,0x112) for r in rs));self.assertEqual(sum(r.typ=='REFR' and 'XTEL' in r.fields() for r in rs),6)
    def test_ui_create_select_and_undo(self):
        from app import App
        self.add_mojave()
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.f.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=self.f.m;app.world=self.w;app.sync();n=app.open_arrival();app.update();v=n.vanilla;v.new_gate();self.assertEqual(v.slot,1);v.kind.set('Mojave exterior');mapwin=v.open_mojave_map();app.update();mapwin.selected=(-1,0);mapwin.choose();v.labels['door'].set(next(iter(v.ids['door'])));v.dest['x'].set('5000');v.dest['y'].set('5000');self.assertNotIn('disabled',v.place_btn.state());picker=v.open_interior();self.assertIsNotNone(picker);app.update();picker.camera.pitch=90;picker.camera.yaw=0;picker.draw();x,y=picker.camera.project(-2000,2000,640)[:2];picker.place(SimpleNamespace(x=x,y=y));picker.apply();self.assertAlmostEqual(float(v.values['z'].get()),640);self.assertIsNone(v.selected_route())
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.save()
        self.assertEqual(len(app.world.extra_gates),1);self.assertFalse(v.dirty());self.assertEqual(v.ids['cell'][v.labels['cell'].get()],(-1,0));v.choose_slot(0);self.assertEqual(v.values['x'].get(),'100');v.choose_slot(1);self.assertAlmostEqual(float(v.values['x'].get()),-2000);n.history(False);self.assertFalse(app.world.extra_gates);n.history(True);self.assertEqual(len(app.world.extra_gates),1);n.close()
