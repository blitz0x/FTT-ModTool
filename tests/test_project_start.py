import unittest, os, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.projects.project_start import blank_world,default_folder,project_path
from core import World,walk,export,export_archive
from multiworld import add,switch,root_world
from interiors import new_cell
from preferences import update_settings
from test_core import Tests as Fixture

class NamedProjectTests(unittest.TestCase):
    def test_paths_and_default(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);prefs=root/'settings.json';folder=root/'Projects';update_settings(prefs,project_saves_folder=str(folder))
            self.assertEqual(default_folder(prefs),folder)
            self.assertEqual(project_path('My mod',folder),folder/'My mod.ftt')
            for name in ('','../escape','bad:name','CON','a.','NUL.txt','bad/name'):
                with self.assertRaises(ValueError):project_path(name,folder)
    def test_blank_identity_roundtrip_and_export(self):
        f=Fixture();f.setUp();self.addCleanup(f.tearDown)
        w=blank_world('My Mod');w.validate();p=f.root/'My Mod.ftt';w.save(p)
        w=World.load(p);self.assertTrue(w.draft_anchor);self.assertEqual(w.export_exclusions,['location:0']);self.assertNotEqual(w.edid,blank_world('My Mod').edid)
        from export_selection import plan
        self.assertFalse(plan(w,f.m)[1]);self.assertFalse(plan(w,f.m)[2])
        w.interiors.append(new_cell(w,'Home'));p=f.root/'mod.esp';export(w,f.m,p)
        types=[r.typ for r in walk(p.read_bytes())];self.assertIn('CELL',types);self.assertNotIn('WRLD',types);self.assertNotIn('LAND',types)
        w=add(w,'Outside','MyOutside',1,relief=0);self.assertFalse(w.draft_anchor);self.assertTrue(root_world(w).draft_anchor)
        self.assertEqual(w.export_exclusions,['location:0']);self.assertEqual(switch(w,0).interiors[0]['name'],'Home')
        archive=f.root/'mod.zip';report=export_archive(w,f.m,archive)
        with zipfile.ZipFile(archive) as z:types=[r.typ for r in walk(z.read(report['plugin']))]
        self.assertEqual(types.count('WRLD'),1);self.assertEqual(types.count('LAND'),1)
    def test_named_ui_and_task_flow(self):
        from app import App
        from workflow_wizards import open_task,TASKS,NewProjectDialog
        from game_setup_ui import open_setup
        f=Fixture();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);errors=[];a.report_callback_exception=lambda *e:errors.append(e);a.update()
        self.assertTrue(a.world.draft_anchor);self.assertEqual(a.workflows.home_explorer.tree.get_children(),())
        self.assertEqual(len(TASKS),10);a.select_workflow('World Builder');a.update();self.assertTrue(a.locations.empty.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());a.select_workflow('Home')
        from core import Master
        import shutil
        data=f.root/'Game'/'Data';data.mkdir(parents=True);shutil.copy2(f.m.path,data/'FalloutNV.esm')
        a.game_master=Master(data/'FalloutNV.esm');a.sync();d=open_setup(a);d.saves_var.set(str(f.root/'Projects'));self.assertTrue(d.apply())
        d=NewProjectDialog.open(a,'interior');self.assertEqual(d.folder.get(),str(f.root/'Projects'));d.name.set('My Project');d.submit();a.update();p=a.project;self.assertTrue(p.is_file());self.assertTrue(World.load(p).draft_anchor)
        dialog=a.task_guide;self.assertTrue(dialog.new_room);dialog.blank.set(True);dialog.toggle_blank();dialog.name.set('Room');dialog.submit();a.update();self.assertTrue(a.locations.visible_interior());a.select_workflow('Home');a.update();self.assertEqual(a.workflows.home_explorer.tree.get_children(),('0:0',))
        dialog=open_task(a,'exterior');a.update();self.assertFalse(dialog.extra.winfo_ismapped());dialog.name.set('Outside');dialog.size.set('1');dialog.submit();a.update();self.assertEqual(a.locations.active,(1,-1));self.assertEqual(a.project,p);self.assertTrue(a.save())
        a.select_workflow('Home');a.update();self.assertEqual(set(a.workflows.home_explorer.tree.get_children()),{'0:0','1'});self.assertFalse(errors)
        d=a.new();d.name.set('My Project');self.assertTrue(d.create.instate(['disabled']));d.destroy();self.assertEqual(a.project,p)
    def test_undo_first_exterior(self):
        from app import App
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(tmp)/'settings.json')
            try:
                self.assertTrue(a.new_named_project('New',tmp));self.assertTrue(a.locations.create_exterior('First','FirstOutdoor',1,42,0));a.update();self.assertTrue(a.canvas.winfo_ismapped());a.undo_action();a.update();self.assertTrue(a.world.draft_anchor);self.assertTrue(a.locations.empty.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());a.redo_action();a.update();self.assertFalse(a.world.draft_anchor);self.assertTrue(a.canvas.winfo_ismapped())
            finally:a.destroy()

if __name__=='__main__':unittest.main()
