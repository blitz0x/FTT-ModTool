import unittest
from unittest.mock import patch
from core import export,walk,fid,U,World
import test_narrative
import test_location_workspace
from original_locations import modified,validate_position
from multiworld import add,switch

class OriginalExport(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def place(self,cid,x,y,z):
        self.w.narrative['npcs'][self.n]['placement']=dict(world=-1,cell=cid,x=x,y=y,z=z,angle=90)
    def test_interior_with_gate_and_npc(self):
        self.place(0x103,-180,40,16);self.w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        rows=modified(self.w,self.m);self.assertEqual(list(rows),[('cell',0x103)]);self.assertEqual(rows[('cell',0x103)]['npcs'],[self.n]);self.assertEqual(rows[('cell',0x103)]['gates'],[(0,0)])
        p=self.root/'Original.esp';export(self.w,self.m,p);recs=list(walk(p.read_bytes()));self.assertEqual(sum(r.id==0x103 for r in recs),1);a=next(r for r in recs if r.typ=='ACHR');self.assertEqual(a.path[-2:],((6,fid(0x103)),(9,fid(0x103))));self.assertEqual(U('<6f',a.fields()['DATA'])[:3],(-180,40,16))
    def test_mojave_and_roundtrip(self):
        self.place(0x106,180,40,88);self.w.narrative['npcs'][self.n]['placement']['grid']=[0,0];w=add(self.w,'Other','OtherWorld',1);p=self.root/'Original.json';w.save(p);w=World.load(p);self.assertEqual(modified(w,self.m),modified(switch(w,0),self.m));self.assertIn(('mojave',0,0),modified(w,None));p=self.root/'Mojave.esp';export(w,self.m,p);recs=list(walk(p.read_bytes()));a=next(r for r in recs if r.typ=='ACHR');self.assertEqual(a.path,((0,b'WRLD'),(1,fid(0x104)),(4,fid(0)),(5,fid(0)),(6,fid(0x106)),(9,fid(0x106))));self.assertEqual(U('<6f',a.fields()['DATA'])[:3],(180,40,88))
    def test_invalid_and_atomic(self):
        self.place(0x103,0,0,0);p=self.root/'Original.esp';export(self.w,self.m,p);old=p.read_bytes();self.place(0x106,-1,40,88)
        with self.assertRaisesRegex(ValueError,'inside'):export(self.w,self.m,p)
        self.assertEqual(p.read_bytes(),old);self.m.location_contexts={0x103:[0,16]}
        with self.assertRaisesRegex(ValueError,'missing master'):validate_position(self.m,0x103,0,0,0,0)

class OriginalUI(unittest.TestCase):
    setUp=test_location_workspace.IntegratedLocations.setUp
    def test_home_and_browse(self):
        a=self.a;e=a.workflows.explorer('Contents');a.update();a.world.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);e.refresh();key='original:cell:259';self.assertTrue(e.tree.exists(key));e.tree.selection_set(key);a.update();self.assertTrue(e.remove_btn.instate(['disabled']));view=e.open();a.update();self.assertEqual(view.cid,0x103);self.assertIs(view.winfo_toplevel(),a);self.assertTrue(view.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());a.select_workflow('Home');e=a.workflows.explorer('Contents');dlg=e.browse_original(0x103);a.update();self.assertEqual(dlg.selected(),0x103);self.assertEqual(dlg.changes.get_children(),('gate:0:0',));dlg.search.set('no such location');a.update();self.assertFalse(dlg.tree.get_children());dlg.search.set('TestInterior');a.update();self.assertEqual(dlg.tree.get_children(),('259',));dlg.destroy();a.world.route=None;e.refresh();self.assertFalse(e.tree.exists(key));self.assertFalse(self.errors)

class OriginalVisual(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def test_visual_placement_draft_and_save(self):
        from app import App
        from narrative_ui import EditDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow('NPCs & Quests');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.n,location=(-1,0x103));dlg.npc_tabs.select(2);a.update();self.assertTrue(dlg.visual_original_btn.instate(['!disabled']));v=dlg.visual_original();a.update();v.draw();self.assertTrue(v.npc_mode);self.assertNotIn('Arrival',v.tool_buttons);self.assertTrue(all(not r['movable'] for r in v.refs));self.assertEqual(v.apply_btn['text'],'Use NPC position');v.update_target(dict(x=-123,y=56,offset=24,angle=180));v.apply();a.update();self.assertEqual(float(dlg.get('x')),-123);self.assertEqual(self.w.narrative['npcs'][self.n]['placement']['world'],0);dlg.save();a.update();p=self.w.narrative['npcs'][self.n]['placement'];self.assertEqual((p['world'],p['cell'],p['x'],p['z']),(-1,0x103,-123,24));self.assertFalse(errors)

class IncludedOriginalAreas(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def test_inclusion_is_project_metadata_only(self):
        from original_locations import include,exclude,has_changes
        import copy
        baseline=copy.deepcopy(self.w)
        self.assertTrue(include(self.w,self.m,0x103));self.assertTrue(include(self.w,self.m,0x106));self.assertFalse(include(self.w,self.m,0x103))
        rows=modified(self.w,self.m);self.assertTrue(rows['cell',0x103]['included']);self.assertFalse(has_changes(rows['cell',0x103]));self.assertIn(('mojave',0,0),modified(self.w,None))
        p=self.root/'Project.json';w=add(self.w,'Other','OtherWorld',1);w.save(p);w=World.load(p);w.validate();self.assertEqual(w.original_areas,self.w.original_areas);self.assertEqual(switch(w,0).original_areas,w.original_areas)
        a=self.root/'Before.esp';b=self.root/'After.esp';export(baseline,self.m,a);export(self.w,self.m,b);self.assertEqual(a.read_bytes(),b.read_bytes())
        self.w.narrative['npcs'][self.n]['placement']=dict(world=-1,cell=0x103,x=0,y=0,z=0,angle=0)
        self.assertTrue(exclude(self.w,0x103));row=modified(self.w,self.m)['cell',0x103];self.assertFalse(row['included']);self.assertTrue(has_changes(row));self.assertEqual(row['npcs'],[self.n])
