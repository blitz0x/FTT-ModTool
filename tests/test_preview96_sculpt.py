import os, unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import World, export, walk
from terrain_sculpt import dab, ADVANCED_TOOLS
from paged_terrain import page_world
from multiworld import root_world
import test_core

class SculptTests(unittest.TestCase):
    def test_noise_deterministic_and_bounded(self):
        w=World(size=2,size_y=1,relief=0);v=World(size=2,size_y=1,relief=0)
        before=[r[:] for r in w.heights];p=(4096,2048)
        self.assertGreater(dab(w,p,'Noise',8,20),0);dab(v,p,'Noise',8,20)
        self.assertEqual(w.heights,v.heights);self.assertEqual(w.heights[0],before[0]);w.validate()
    def test_erosion_peak_and_flat(self):
        w=World(size=1,relief=0);self.assertEqual(dab(w,(2048,2048),'Erosion',8,20),0)
        old=w.heights[16][16];w.heights[16][16]=old+100
        self.assertGreater(dab(w,(2048,2048),'Erosion',8,20),0);self.assertLess(w.heights[16][16],old+100);w.validate()
    def test_ramp_heading_and_anchor(self):
        w=World(size=1,relief=0);z=w.heights[16][16];a=(2048,2048,z)
        dab(w,(2048,2048),'Ramp',8,20,anchor=a,heading=90,grade=25)
        self.assertGreater(w.heights[16][18],z);self.assertLess(w.heights[16][14],z);self.assertEqual(w.heights[18][16],z)
        dab(w,(2560,2048),'Ramp',8,20,anchor=a,heading=90,grade=25);self.assertGreater(w.heights[16][20],z);w.validate()
    def test_terrace(self):
        w=World(size=1,relief=0);w.heights=[[21]*w.n for _ in range(w.ny)]
        dab(w,(2048,2048),'Terrace',8,20,terrace=128);self.assertEqual(w.heights[16][16],16);self.assertEqual(w.heights[0][0],21);w.validate()
    def test_paged_rectangular_export_and_sparse_history(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=16,size_y=4,relief=0);w.texture=0x100;page_world(w)
        edits={};p=(4096,4096)
        for name in ADVANCED_TOOLS:
            dab(w,p,name,4,20,heading=45,grade=100,remember=lambda key,val:edits.setdefault(key,val))
        self.assertGreater(len(edits),0);self.assertLess(len(edits),100);w.heights.release_cache();w.validate()
        out=f.root/'sculpt.esp';export(w,f.m,out);self.assertEqual(sum(r.typ=='LAND' for r in walk(out.read_bytes())),64)

class RouteTests(unittest.TestCase):
    def setUp(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.update();self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e);self.a.game_master=f.m;self.a.sync();self.a.update()
    def test_home_outdoor_in_unnamed_project(self):
        from location_creation import NewLocation
        a=self.a;root=root_world(a.world).edid
        with patch('workflow_wizards.NewProjectDialog.open') as new,patch.object(a,'save') as save:
            a.workflows.creation_buttons['exterior'].invoke();a.update();d=a.task_guide;self.assertIsInstance(d,NewLocation);self.assertEqual(d.title(),'Create an outdoor area');d.name.set('First area');d.size.set('1');d.submit();a.update()
            new.assert_not_called();save.assert_not_called()
        self.assertIsNone(a.project);self.assertEqual(root_world(a.world).edid,root);self.assertEqual(a.world.name,'First area');self.assertFalse(self.errors,self.errors)
    def test_empty_world_builder_button_and_existing_content(self):
        from location_creation import NewLocation
        a=self.a;a.select_workflow('World Builder');a.update();root=root_world(a.world).edid
        b=next(c for c in a.locations.empty.winfo_children() if getattr(c,'cget',None) and c.cget('text')=='Create an outdoor area…')
        with patch('workflow_wizards.NewProjectDialog.open') as new,patch.object(a,'save') as save:
            b.invoke();a.update();d=a.task_guide;self.assertIsInstance(d,NewLocation);d.destroy();a.update();self.assertTrue(a.world.draft_anchor)
            a.locations.create_interior('Existing room');a.select_workflow('Home');a.update();a.workflows.creation_buttons['exterior'].invoke();d=a.task_guide;d.name.set('Outside');d.size.set('1');d.submit();a.update()
            new.assert_not_called();save.assert_not_called()
        self.assertIsNone(a.project);self.assertEqual(root_world(a.world).edid,root);self.assertEqual(root_world(a.world).interiors[0]['name'],'Existing room');self.assertFalse(self.errors,self.errors)
    def test_named_project_and_explicit_new(self):
        from workflow_wizards import NewProjectDialog
        a=self.a;self.assertTrue(a.new_named_project('Named',self.f.root));p=a.project;a.workflows.creation_buttons['exterior'].invoke();d=a.task_guide;d.name.set('Outside');d.size.set('1');d.submit();a.update();self.assertEqual(a.project,p)
        d=a.new();self.assertIsInstance(d,NewProjectDialog);d.destroy();self.assertEqual(a.project,p);self.assertFalse(self.errors,self.errors)
    def test_unnamed_tutorial_survives_first_save(self):
        from workflow_wizards import open_task
        a=self.a;g=open_task(a,'exterior',tutorial=True);a.update();d=g.creation_editor;d.name.set('Tutorial area');d.size.set('1');d.submit();a.update();g.refresh(force=True);self.assertIsNotNone(g.route);self.assertIsNone(a.project)
        with patch('app.filedialog.asksaveasfilename',return_value=str(self.f.root/'Tutorial.ftt')):self.assertTrue(a.save())
        a.update();g.refresh(force=True);self.assertTrue(g.winfo_exists());self.assertTrue(g.same_project());self.assertIsNotNone(g.scope);self.assertFalse(self.errors,self.errors)
    def test_brush_ui_undo_redo(self):
        a=self.a;a.locations.create_exterior('Outdoor','SculptOutdoor',1,42,0);a.update();a.brush.set('8');a.strength.set('20')
        a.coords=lambda e:(2048,2048)
        for tool in ('Noise','Ramp','Terrace','Erosion'):
            a.focus_view.brush.terrain_drawer.set_open(True);a.update();combo=a.focus_view.brush.advanced_sculpt;combo.set(tool);combo.event_generate('<<ComboboxSelected>>');a.update();self.assertEqual(a.tool.get(),tool);self.assertTrue(a.radius_slider.winfo_ismapped());self.assertEqual(combo.get(),tool)
            before=[r[:] for r in a.world.heights];a.click(SimpleNamespace(x=100,y=100,state=0));a.drag(SimpleNamespace(x=101,y=101,state=0));a.end_stroke();a.update();after=[r[:] for r in a.world.heights]
            if before!=after:
                a.undo_action();a.update();self.assertEqual(a.world.heights,before);a.redo_action();a.update();self.assertEqual(a.world.heights,after)
            a.world.validate()
        self.assertFalse(self.errors,self.errors)
