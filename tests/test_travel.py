import unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from core import World, export, walk, U
from interiors import new_cell, object_id, exterior_id
from ftt.travel.travel import locations, endpoints, set_link, warnings
import test_core

def door(slot=0,base=0x102):return dict(slot=slot,base=base,x=4096,y=4096,offset=0,angle=0,scale=1.)
def link(x=2000,y=1800):return dict(label='Main entrance',x=x,y=y,offset=0,angle=90,distance=160)

class TravelTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f;self.w=World(size=2);self.a=new_cell(self.w,'Trading post');self.w.interiors.append(self.a);self.b=new_cell(self.w,'Bunker');self.w.interiors.append(self.b);self.a['objects']=[door(0),door(1),door(2,0x101)]
    def test_project_only_search_filters(self):
        w,m=self.w,self.f.m
        self.assertEqual([c['name'] for c,n,l in locations(w,m)],['Bunker','Trading post']);self.assertEqual(len(locations(w,m,'TestInterior')),0);self.assertEqual(len(locations(w,m,'TestDoor')),1);self.assertEqual(len(locations(w,m,status='No doors placed')),1)
        set_link(w,m,0,0,link());self.assertEqual(len(locations(w,m,'main entrance')),1);self.assertEqual(len(locations(w,m,status='Connected')),1);self.assertEqual(len(locations(w,m,status='Has unlinked doors')),1)
    def test_edit_stable_export_and_reload(self):
        w,m=self.w,self.f.m;set_link(w,m,0,0,link());set_link(w,m,0,1,link(2100,1800));p=self.f.root/'world.esm';export(w,m,p);before={r.id:r for r in walk(p.read_bytes()) if r.typ=='REFR'};i=object_id(self.a,self.a['objects'][0]);j=exterior_id(self.a,self.a['objects'][0]);self.assertEqual(U('<I',before[i].fields()['XTEL'])[0],j);self.assertEqual(U('<I',before[j].fields()['XTEL'])[0],i)
        set_link(w,m,0,0,link(2200,2000));export(w,m,p);after={r.id:r for r in walk(p.read_bytes()) if r.typ=='REFR'};self.assertEqual(set(before),set(after));self.assertEqual(U('<6f',after[j].fields()['DATA'])[:2],(2200,2000));q=self.f.root/'project.json';w.save(q);self.assertEqual(World.load(q).interiors,w.interiors);set_link(w,m,0,0,None);self.assertEqual(len(endpoints(w)),1);export(w,m,p);self.assertNotIn(j,{r.id for r in walk(p.read_bytes())})
    def test_invalid_is_atomic(self):
        w,m=self.w,self.f.m;set_link(w,m,0,0,link());old=self.a['objects'][0]['link'].copy()
        for x in (-1,float('nan'),8190):
            with self.assertRaises(ValueError):set_link(w,m,0,0,link(x))
            self.assertEqual(self.a['objects'][0]['link'],old)
        with self.assertRaises(ValueError):set_link(w,m,0,2,link())
        set_link(w,m,0,1,link(2001,1801));self.assertTrue(warnings(w,self.a,self.a['objects'][0],old))
    def test_moderate_project(self):
        for i in range(30):
            c=new_cell(self.w,f'Location {i:02}');self.w.interiors.append(c);c['objects']=[door(0),door(1)]
            set_link(self.w,self.f.m,c['slot'],0,link(1000+i*100,1800))
        self.assertEqual(len(locations(self.w,self.f.m)),32);self.assertEqual(len(locations(self.w,self.f.m,status='Connected')),30);self.assertEqual(len(locations(self.w,self.f.m,status='Has unlinked doors')),31)
        out=self.f.root/'large.esm';export(self.w,self.f.m,out);self.assertEqual(len([r for r in walk(out.read_bytes()) if r.typ=='REFR' and 'XTEL' in r.fields()]),60)
    def test_gui_workflow(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();d=a.open_travel(0,0).generated;a.update();d.set_xy(2200,2300);d.values['label'].set('West entrance');d.query.set('Bunker');d.query.set('Trading');a.update();self.assertEqual(d.values['label'].get(),'West entrance');d.apply();self.assertEqual(a.world.interiors[0]['objects'][0]['link']['x'],2200);self.assertEqual(len(a.undo),1);d.history(False);self.assertFalse(endpoints(a.world));d.history(True);self.assertEqual(len(endpoints(a.world)),1);d.query.set('');d.filter.set('Connected');a.update();self.assertEqual(len(d.cells.get_children()),1);d.open_interior();a.update();win=a.interior_window;self.assertEqual(win.cell_slot,0);self.assertEqual(win.obj_slot,0);d=win.link_dialog().generated;a.update();self.assertEqual(d.cell_slot,0);self.assertEqual(d.door_slot,0);d.close();self.assertIsNone(a.grab_current());win.close();self.assertTrue(a._narrative_autosave_pending);self.assertTrue(a.autosave());self.assertTrue(a.session_path.exists());a.locations.open((a.world.world_slot,-1));a.update();a.mode.set('Map');a.tool.set('Select');a.redraw();x,y,side=a.mapbox;self.assertEqual(a.travel_marker_click(E(x=x+2200/8192*side,y=y+side-2300/8192*side)),'break');self.assertEqual(a.travel_window.generated.cell_slot,0);a.travel_window.close()
