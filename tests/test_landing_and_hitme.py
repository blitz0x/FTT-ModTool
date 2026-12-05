import math,unittest
from unittest.mock import patch
from core import World,export,walk,U,group,record,z
from test_records import plugin
from records import Index,Patch
from test_door_network import door
from interiors import new_cell,object_id,exterior_id
from ftt.travel.door_network import connect,ref_id,endpoint_landing
from ftt.travel.arrival import landing,vanilla_landing
from ftt.travel.travel import set_link
from ftt.travel.landing_visual import transform
import test_core

class LandingAndIndexTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=2,relief=0,objects=[door(0)]);c=new_cell(self.w,'House');c['objects']=[door(0,4000,4000),door(1,4400,4000)];self.w.interiors.append(c)
    def test_hitme_is_inspectable_but_not_exportable(self):
        p=plugin(self.f.root/'GunRunnersArsenal.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x02000801,[('EDID',z('BadSlot'))]),record('MISC',0x01000802,[('EDID',z('GoodSlot')),('FULL',z('Good'))]))]);idx=Index([self.f.m.path,p]);self.assertEqual(len(idx.warnings),1);self.assertIn('02000801',idx.warnings[0]);self.assertIn('01000801',idx.warnings[0]);bad=idx.search('BadSlot')[0];self.assertEqual(idx.read(bad).id,0x02000801);self.assertFalse(idx.editable(bad,True));self.assertNotIn(bad.identity,idx.winners);self.assertNotIn(bad.key,idx.by_key);self.assertRaises(ValueError,Patch().stage,idx,bad,{'EDID':'NewItem'},True);good=idx.search('GoodSlot')[0];p=Patch();p.stage(idx,good,{'FULL':'Better'});self.assertTrue(p.build(idx)[1])
    def test_hitme_collision_does_not_replace_good_row(self):
        p=plugin(self.f.root/'GunRunnersArsenal.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x02000801,[('EDID',z('BadSlot'))]),record('MISC',0x01000801,[('EDID',z('GoodSlot'))]))]);idx=Index([self.f.m.path,p]);self.assertEqual(idx.winners[('gunrunnersarsenal.esm',0x801)].edid,'GoodSlot');self.assertFalse(idx.editable(idx.search('BadSlot')[0]))
    def test_each_placed_end_exports_preview_exactly(self):
        w,m=self.w,self.f.m;connect(w,m,(-1,0),(0,0),distance=240,reverse_a=True,turn_b=180);out=self.f.root/'pair.esm';export(w,m,out);rs={r.id:r for r in walk(out.read_bytes())};a,b=(-1,0),(0,0)
        for src,dst in [(a,b),(b,a)]:
            arr=endpoint_landing(w,dst);actual=U('<6f',rs[ref_id(src)].fields()['XTEL'],4)
            for x,y in zip(arr,actual):self.assertAlmostEqual(x,y,places=4)
        self.assertAlmostEqual(endpoint_landing(w,a)[0],1360);self.assertAlmostEqual(endpoint_landing(w,b)[5],math.radians(270))
    def test_vanilla_both_sides_and_legacy_generated(self):
        w,m=self.w,self.f.m;w.route=dict(cell=0x103,door=0x102,x=100,y=500,z=30,angle=0,distance=-250,turn=180);w.arrival=dict(x=2200,y=2400,offset=12,angle=90,distance=-300,turn=180)
        set_link(w,m,0,1,dict(x=2600,y=2200,offset=0,angle=0,distance=200,reverse_inside=True,turn_outside=180));p=self.f.root/'gates.esp';export(w,m,p);rs={r.id:r for r in walk(p.read_bytes())}
        a,b=rs[0x01000802],rs[0x01000803];self.assertEqual(U('<6f',b.fields()['XTEL'],4)[:3],(100.,750.,38.));self.assertAlmostEqual(U('<6f',b.fields()['XTEL'],4)[5],math.pi,places=5);self.assertEqual(U('<6f',a.fields()['XTEL'],4)[:3],landing(w)[:3]);self.assertAlmostEqual(U('<6f',a.fields()['XTEL'],4)[5],math.radians(270),places=5)
        c=w.interiors[0];o=c['objects'][1];i,e=object_id(c,o),exterior_id(c,o);self.assertAlmostEqual(U('<6f',rs[e].fields()['XTEL'],4)[0],4200);self.assertAlmostEqual(U('<6f',rs[i].fields()['XTEL'],4)[5],math.pi,places=5)
        q=self.f.root/'saved.json';w.save(q);self.assertEqual(World.load(q).route,w.route);self.assertEqual(World.load(q).interiors,w.interiors)
    def test_live_preview_reversal_and_editor_marker(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();a.selected=0;n=a.open_door_network();a.update();n.apply_picked_door(1,(0,0));a.update();n.arrival_editors[1].view.draw();before=n.arrival_editors[1].view.canvas.coords(n.arrival_editors[1].view.canvas.find_withtag('door-landing')[1]);n.reverse[1].set(True);n.turn[1].set(True);a.update();n.arrival_editors[1].view.draw();after=n.arrival_editors[1].view.canvas.coords(n.arrival_editors[1].view.canvas.find_withtag('door-landing')[1]);self.assertNotEqual(before,after);n.save_pair();self.assertTrue(a.world.door_links[0]['reverse_b']);self.assertEqual(a.world.door_links[0]['turn_b'],180);n.close();a.focus_door((0,0));a.update();a.interior_window.draw();self.assertTrue(a.interior_window.canvas.find_withtag('door-landing'))
