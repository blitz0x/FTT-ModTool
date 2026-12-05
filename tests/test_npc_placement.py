import math, unittest, sys, time
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from core import World,walk,export,U
from narrative import state
from ftt.actors.npc_placement import set_placement,local_actors
from test_narrative import NarrativeTests
from interiors import new_cell
from multiworld import add,switch

class PlacementTests(unittest.TestCase):
    setUp=NarrativeTests.setUp
    def test_move_export_persistence(self):
        w=self.w;w.interiors.append(new_cell(w,'Shop'));w=add(w,'Other','Other',size=1);w=switch(w,0)
        original=state(w)['npcs'][self.n]['placement'].copy()
        candidate=set_placement(w,self.n,(0,0),(500,800,42),450)
        self.assertEqual(state(w)['npcs'][self.n]['placement'],original)
        w.narrative=candidate;self.assertEqual(len(list(local_actors(w,(0,-1)))),0);self.assertEqual(list(local_actors(w,(0,0)))[0][2]['angle'],90)
        p=self.root/'Interior.esp';export(w,self.m,p);a=next(r for r in walk(p.read_bytes()) if r.typ=='ACHR');self.assertEqual(U('<6f',a.fields()['DATA'])[:3],(500,800,42))
        self.assertAlmostEqual(U('<6f',a.fields()['DATA'])[-1],math.pi/2,places=5)
        w.narrative=set_placement(w,self.n,(1,-1),(100,200,8),180);p=self.root/'Project.json';w.save(p);w=World.load(p);self.assertEqual(list(local_actors(w,(1,-1)))[0][0],self.n)
        w.narrative=set_placement(w,self.n,None);self.assertIn(self.n,state(w)['npcs']);self.assertIsNone(state(w)['npcs'][self.n]['placement']);self.assertEqual(state(w)['quests'][self.q]['topics'][self.t]['speaker'],self.n)
    def test_location_delete_guard(self):
        from narrative import require_empty_location
        from multiworld import remove
        w=add(self.w,"Other","Other",size=1);w.narrative=set_placement(w,self.n,(1,-1),(1,2,3))
        with self.assertRaisesRegex(ValueError,"Merchant"):remove(w,1)
        w.interiors.append(new_cell(w,"Shop"));w.narrative=set_placement(w,self.n,(1,0),(10,20,30))
        with self.assertRaisesRegex(ValueError,"Merchant"):require_empty_location(w,1,0)
        w.narrative=set_placement(w,self.n,None)
        with self.assertRaisesRegex(ValueError,'reserved IDs'):remove(w,1)
        w.interiors.clear();self.assertEqual(remove(w,1).world_slot,0)
    def test_reject_invalid(self):
        for loc,xyz in [((0,-1),(4096,0,0)),((1,-1),(0,0,0)),((0,2),(0,0,0)),((0,-1),(0,0,float('nan')))]:
            with self.assertRaises(ValueError):set_placement(self.w,self.n,loc,xyz)
        self.w.narrative['npcs'][self.n].update(clone=False,placement=None)
        with self.assertRaises(ValueError):set_placement(self.w,self.n,(0,-1),(0,0,0))
    def test_ui(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.world.interiors.append(new_cell(a.world,'Shop'));a.sync();a.geometry('1100x650');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        a.select_workflow('NPCs & Quests');p=a.workflows.narrative_panel;p.trees['npcs'].selection_set(self.n);p.update_actions('npcs');self.assertFalse(p.place_button.instate(['disabled']));p.place_button.invoke();a.update();n=a.locations.npcs;self.assertTrue(n.active());self.assertEqual(n.key,self.n)
        a.mode.set('Map');a.update();a.redraw();self.assertTrue(a.canvas.find_withtag('npc:'+self.n));n.set_mode('Place / Move');x,y,s=a.mapbox;a.click(SimpleNamespace(x=x+s*.5,y=y+s*.5,state=0));a.update();placed=state(a.world)['npcs'][self.n]['placement'];self.assertEqual((placed['x'],placed['y']),(2048,2048));self.assertFalse(a.world.objects)
        a.undo_action();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['x'],100);a.redo_action();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['x'],2048)
        a.mode.set('3D terrain');a.geck_enabled.set(True);a.fit_view();a.update();n.set_mode('Place / Move');cam=a.view.camera;sx,sy=cam.project(1600,1600,a.world.height(1600,1600))[:2];a.geck_left(SimpleNamespace(x=sx,y=sy,state=0));a.update();self.assertAlmostEqual(state(a.world)['npcs'][self.n]['placement']['x'],1600,delta=128);self.assertFalse(a.world.objects)
        a.locations.open((0,0));a.update();d=a.interior_window;self.assertTrue(n.active());n.set_mode('Place / Move');d.plane.set('64');d.grid_snap.set(False);d.edge_snap.set(False);d.camera.x,d.camera.y,d.camera.z=3000,3000,64;d.camera.zoom=4;d.draw();sx,sy=d.camera.project(3000,3000,64)[:2];self.assertTrue(0<sx<d.canvas.winfo_width() and 0<sy<d.canvas.winfo_height());d.click(SimpleNamespace(x=sx,y=sy,state=0));a.update();d.draw();self.assertTrue(d.canvas.find_withtag('npc:'+self.n));placed=state(a.world)['npcs'][self.n]['placement'];self.assertEqual(placed['cell'],0);self.assertAlmostEqual(placed['x'],3000);self.assertEqual(placed['z'],64);self.assertFalse(d.cell()['objects'])
        n.set_mode('Face toward');sx,sy=d.camera.project(4000,3000,64)[:2];d.click(SimpleNamespace(x=sx,y=sy,state=0));self.assertAlmostEqual(state(a.world)['npcs'][self.n]['placement']['angle'],90)
        n.fields['z'].set('75');n.apply();self.assertEqual(state(a.world)['npcs'][self.n]['placement']['z'],75)
        a.update();self.assertTrue(n.frame.winfo_ismapped())
        for b in [n.combo,n.apply_button,n.focus_button,n.unplace_button,a.locations.npc_button]:
            self.assertTrue(b.winfo_ismapped());self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
        with patch('dark_dialogs.messagebox.askyesno',return_value=True):n.unplace()
        self.assertIsNone(state(a.world)['npcs'][self.n]['placement']);self.assertFalse(d.cell()['objects']);self.assertIn(self.n,state(a.world)['npcs']);n.close();self.assertFalse(n.active());self.assertFalse(errors,errors)
