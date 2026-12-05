import unittest
from unittest.mock import patch
from core import World,export,walk,U
from interiors import new_cell
from multiworld import add,worlds,switch,STRIDE,remove
from ftt.travel.door_network import ref_id,pairs
from ftt.projects.project_door_links import connect_project
from preview_travel import portals
from export_selection import excluded
from test_door_network import door
import test_core

class ProjectDoorTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown);self.m=self.f.m
        w=World(size=1);c=new_cell(w,'House');c['objects']=[door(0,4000,4000),door(1,4500,4500),door(2,4800,4800)];w.interiors.append(c)
        w=add(w,'Remote','RemoteExterior',1);c=new_cell(w,'Cellar');c['objects']=[door(0,4000,4000),door(1,4500,4500)];w.interiors.append(c);self.w=w
    def test_local_inactive_and_remote_link_and_save(self):
        w=self.w;connect_project(w,self.m,(0,0,0),(0,0,1));connect_project(w,self.m,(0,0,2),(1,0,0));self.assertEqual(w.world_slot,1);self.assertEqual(pairs(worlds(w)[0])[(0,0)][0],(0,1));p=self.f.root/'project.json';w.save(p);r=World.load(p);r.validate();self.assertEqual(r.cross_links,w.cross_links)
        f=self.f.root/'doors.esp';export(r,self.m,f);rs={a.id:a for a in walk(f.read_bytes())};a=ref_id((0,2));b=ref_id((0,0))+STRIDE;self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertEqual({(p.slot,p.destination,p.world_slot) for p in portals(worlds(w)[0],0,self.m,w)}, {(0,0,None),(1,0,None),(2,0,1)})
        with self.assertRaises(ValueError):connect_project(w,self.m,(0,0,2),(1,0,1))
    def test_independent_export_both_exteriors_off(self):
        w=self.w;connect_project(w,self.m,(0,0,0),(1,0,0));w.export_exclusions=['location:0','location:1'];self.assertFalse(excluded(w,'location:0:0'));self.assertFalse(excluded(w,'location:1:0'));f=self.f.root/'doors.esp';report=export(w,self.m,f);rs={r.id:r for r in walk(f.read_bytes())};self.assertFalse(any(r.typ in ('WRLD','LAND') for r in rs.values()));self.assertEqual(report['world_count'],0);self.assertIsNone(report['arrival']);self.assertEqual(U('<I',rs[ref_id((0,0))].fields()['XTEL'])[0],ref_id((0,0))+STRIDE);self.assertIn(0x01004000,rs);self.assertIn(0x01004000+STRIDE,rs)
        with self.assertRaises(ValueError):remove(w,1)
    def test_duplicate_and_self_rejection(self):
        w=self.w
        with self.assertRaises(ValueError):connect_project(w,self.m,(0,0,0),(0,0,0))
        connect_project(w,self.m,(0,0,0),(1,0,0));old=list(w.cross_links)
        with self.assertRaises(ValueError):connect_project(w,self.m,(0,0,0),(0,0,1))
        self.assertEqual(w.cross_links,old)

from test_location_workspace import IntegratedLocations
class PickerTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_flat_and_project_picker(self):
        from ftt.projects.project_explorer import CrossPicker,CrossSettings
        a=self.a;w=a.world;w=add(w,'Other','OtherExterior',1);c=new_cell(w,'Remote Room');c['objects']=[door(0,4000,4000)];w.interiors.append(c);a.world=switch(w,0);a.sync();a.update();a.workflows.explorer('Contents');e=a.workflows.explorer('Connections');a.update()
        self.assertEqual(a.workflows.home_explorer.tree.parent('0:0'),'');self.assertEqual(a.workflows.home_explorer.tree.parent('1:0'),'');p=e.new_link();a.update();p.tree.selection_set('0:0:0');p.accept();a.update();self.assertIn('0:1:0',p.items);self.assertIn('1:0:0',p.items);p.tree.selection_set('1:0:0');p.accept();a.update();settings=next(x for x in p.winfo_children() if isinstance(x,CrossSettings));settings.save();a.update();self.assertEqual(len(a.world.cross_links),1);a.undo_action();self.assertFalse(a.world.cross_links);a.redo_action();self.assertEqual(len(a.world.cross_links),1);self.assertFalse(self.errors)
