import unittest
from unittest.mock import patch
from core import World,export,walk
from interiors import new_cell
from ftt.travel.door_network import graph,VANILLA,connect
from test_door_network import door
import test_core

class UnifiedTravelTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        self.w=World(size=1,objects=[door(0)]);c=new_cell(self.w,'House');c['objects']=[door(0,4000,4000),door(1,4500,4000)];self.w.interiors.append(c)
    def test_existing_route_graph_and_export(self):
        w=self.w;m=self.f.m;w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        connect(w,m,(-1,0),(0,0));n,e,d=graph(w,m);self.assertEqual(n[VANILLA],'TestInterior (vanilla)');self.assertEqual(d[VANILLA],1);self.assertEqual(len(e),2)
        out=self.f.root/'both.esp';export(w,m,out);self.assertEqual(sum(r.typ=='REFR' and 'XTEL' in r.fields() for r in walk(out.read_bytes())),4)
        path=self.f.root/'project.json';w.save(path);self.assertEqual(World.load(path).route,w.route)
    def test_single_window_and_vanilla_lifecycle(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();n=a.open_door_network();a.update();self.assertEqual(n.tabs.index(n.tabs.select()),0);self.assertIsNone(n.vanilla);self.assertIsNone(n.generated)
        n.show_vanilla();a.update();v=n.vanilla
        for k in ('cell','door'):v.labels[k].set(next(iter(v.ids[k])))
        for k,value in [('x','100'),('y','200'),('z','10'),('angle','30')]:v.values[k].set(value)
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.save()
        self.assertEqual(a.world.route['cell'],0x103);self.assertIn('ESP',a.route_text.get());self.assertFalse(v.dirty());self.assertTrue(n.map.find_withtag('location'+str(VANILLA)))
        n.history(False);self.assertIsNone(a.world.route);n.history(True);self.assertEqual(a.world.route['door'],0x102)
        self.assertIs(a.open_travel(0,1),n);a.update();self.assertIsNotNone(n.generated);self.assertEqual(n.generated.door_slot,1)
        n.browse_node(VANILLA);a.update();self.assertIs(n.vanilla,v);self.assertEqual(n.tabs.select(),str(n.vanilla_tab))
        v.values['x'].set('nan');v.save();self.assertEqual(a.world.route['x'],100)
        with patch('ftt.travel.door_network_ui.messagebox.askyesno',return_value=False):self.assertFalse(n.close())
        v.load()
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.remove()
        self.assertIsNone(a.world.route);self.assertFalse(n.map.find_withtag('location'+str(VANILLA)));self.assertTrue(n.close())
    def test_saved_route_reopens(self):
        from app import App
        self.w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();n=a.open_door_network();n.show_vanilla();a.update();self.assertEqual(n.vanilla.values['x'].get(),'100');self.assertFalse(n.vanilla.dirty());self.assertEqual(n.vanilla.ids['cell'][n.vanilla.labels['cell'].get()],0x103);n.close()
