import os,time,unittest,zipfile,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from core import World,walk
from preferences import read_settings,update_settings
from test_project_characters import ProjectCharacterTests
from ftt.projects.project_characters import capture,key
from ftt.characters.character_package import export_characters
from workflows import HOME,CHARACTERS,ASSETS,WORLD,PROJECT_FLOW,PROJECT_SUBTITLE

class WorkflowTests(unittest.TestCase):
    def setup_app(self,path):
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(path)
        def cleanup():
            import tkinter as tk
            try:
                if a.winfo_exists():a.destroy()
            except tk.TclError:pass
        self.addCleanup(cleanup)
        return a
    def test_home_project_flow(self):
        with TemporaryDirectory() as d:
            a=self.setup_app(Path(d)/'settings.json');a.geometry('1100x650');a.update()
            def flow_labels():
                return [w for frame in a.workflows.panel.winfo_children() for w in frame.winfo_children() if w.winfo_class()=='TLabel' and w.cget('style')=='ProjectFlow.TLabel']
            labels=flow_labels();self.assertEqual([w.cget('text') for w in labels],['Create & Edit','Publish Seamlessly','Play'])
            self.assertEqual(PROJECT_FLOW.split('  →  '),[w.cget('text') for w in labels])
            subtitle=next(w for w in a.workflows.panel.winfo_children() if w.winfo_class()=='TLabel' and w.cget('text')==PROJECT_SUBTITLE)
            self.assertEqual(subtitle.cget('text'),'One Project = One Mod * Currently Supporting: Fallout: New Vegas / NVForever')
            self.assertTrue(subtitle.winfo_ismapped());self.assertLessEqual(subtitle.winfo_reqwidth(),subtitle.winfo_width())
            for w in labels:
                self.assertTrue(w.winfo_ismapped());self.assertTrue(w.cget('image'));self.assertLessEqual(w.winfo_reqwidth(),w.winfo_width())
            self.assertLessEqual(a.workflows.panel.winfo_reqheight(),a.workflows.panel.winfo_height())
            a.select_workflow(CHARACTERS);a.select_workflow(HOME);a.update()
            self.assertEqual(len(flow_labels()),3)
            a.destroy()
    def test_home_has_single_game_setup_button(self):
        with TemporaryDirectory() as d:
            a=self.setup_app(Path(d)/'settings.json');a.geometry('1100x650');a.update()
            def visible_game_buttons(w):
                labels={'Data folder','Game Data folder…','Find game…','Change game…','Configure…','Game setup','Game setup…'}
                return ([w] if w.winfo_class()=='TButton' and w.winfo_ismapped() and w.cget('text') in labels else [])+[b for child in w.winfo_children() for b in visible_game_buttons(child)]
            for size in ('1100x650','1920x1000'):
                a.geometry(size);a.update()
                setup=a.workflows.setup;button=setup.button
                self.assertEqual(visible_game_buttons(a),[button]);self.assertEqual(button.cget('text'),'Configure…')
                with patch('game_setup_ui.open_setup') as run:
                    button.invoke();run.assert_called_once_with(a)
                a.master_loading=True;setup.refresh();self.assertTrue(button.instate(['disabled']))
                a.master_loading=False;setup.refresh();self.assertFalse(button.instate(['disabled']))
                for workspace in (CHARACTERS,ASSETS,WORLD):
                    a.select_workflow(workspace);a.update();self.assertTrue(a.shell.game_data_button.winfo_ismapped())
                a.select_workflow(HOME);a.update();self.assertEqual(visible_game_buttons(a),[a.workflows.setup.button])
            a.destroy()
    def test_startup_and_switch_preserves_world(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'settings.json';a=self.setup_app(p);a.update()
            self.assertEqual(a.workflows.active,HOME);self.assertFalse(a.canvas.winfo_ismapped());self.assertFalse(a.shell.world_export.winfo_ismapped())
            a.world=World(size=1);a.sync(draw=False);a.select_workflow(WORLD);a.update();w=a.world;a.view.camera.yaw=123;a.view.camera.zoom=4;a.name.set('Retained name');a.select_workflow(CHARACTERS);a.update()
            self.assertIs(a.world,w);self.assertFalse(a.canvas.winfo_ismapped());self.assertTrue(a.shell.character_export.winfo_ismapped())
            with patch.object(a.view,'draw',side_effect=AssertionError('Hidden exterior redraw')):a.redraw()
            a.select_workflow(ASSETS);a.select_workflow(WORLD);a.update();self.assertTrue(a.canvas.winfo_ismapped());self.assertEqual(a.view.camera.yaw,123);self.assertEqual(a.view.camera.zoom,4);self.assertEqual(a.name.get(),'Retained name')
            a.select_workflow(CHARACTERS);self.assertEqual(read_settings(p)['startup_workflow'],CHARACTERS);a.destroy()
            b=self.setup_app(p);b.update();self.assertEqual(b.workflows.active,CHARACTERS);b.workflows.remember.set(False);b.workflows.save_preference();b.destroy()
            c=self.setup_app(p);self.assertEqual(c.workflows.active,HOME);c.destroy()
    def test_character_browse_direct_and_independent(self):
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        a=self.setup_app(f.root/'settings.json');a.game_master=f.m;a.select_workflow(CHARACTERS);a.open_character_browser()
        end=time.monotonic()+5
        while a.workflows.browser is None and time.monotonic()<end:a.update();time.sleep(.02)
        b=a.workflows.browser;self.assertIsNotNone(b);self.assertIsNone(getattr(a,'record_window',None));self.assertFalse(a.canvas.winfo_ismapped());b.q.set('Sunny Test');b.refresh();self.assertEqual(len(b.rows),1);w=b.open();self.assertIsNotNone(w);self.assertIs(a.direct_character_window,w)
        a.select_workflow(ASSETS);a.update();self.assertTrue(w.winfo_exists());self.assertIsNone(a.grab_current())
        while w.model_future is not None and time.monotonic()<end:a.update();time.sleep(.02)
        w.destroy()
        e=a.workflows.explorer('Bodies');self.assertEqual(e.selected_tab(),'Globals');self.assertIs(e.winfo_toplevel(),a);self.assertIs(e,a.workflows.home_explorer)
    def test_character_only_archive_excludes_world(self):
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.replace(next(r for r in f.c.resources if r.editable),f.raw);w=World(size=1,project_characters={key(f.c):capture(f.c)});out=f.root/'characters.zip'
        result=export_characters(w,[f.m.path],out);self.assertEqual(result['characters'],1)
        with zipfile.ZipFile(out) as z:
            records=list(walk(z.read('NVFMT_Characters.esp')));self.assertTrue(any(r.typ=='NPC_' for r in records));self.assertFalse(any(r.typ in ('WRLD','CELL','LAND','REFR','NAVM') for r in records));self.assertTrue(any(p.endswith('.dds') for p in z.namelist()))
        before=out.read_bytes();w.project_characters[key(f.c)]['sources']['falloutnv.esm']=[0,0]
        with self.assertRaisesRegex(ValueError,'changed or is missing'):export_characters(w,[f.m.path],out)
        self.assertEqual(out.read_bytes(),before)

    def test_resume_saved_from_main_window(self):
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.replace(next(r for r in f.c.resources if r.editable),f.raw)
        a=self.setup_app(f.root/'settings.json');a.game_master=f.m;a.world=World(size=1,project_characters={key(f.c):capture(f.c)})
        a.geometry('1100x650');a.select_workflow(CHARACTERS);a.update();t=a.workflows.resume_tree
        self.assertLessEqual(a.workflows.panel.winfo_reqheight(),a.workflows.panel.winfo_height())
        self.assertTrue(t.exists('npc:'+key(f.c)));self.assertTrue(a.shell.publish_button.winfo_ismapped());t.selection_set('npc:'+key(f.c));a.workflows.resume_selected()
        end=time.monotonic()+8
        while a.direct_character_window is None and time.monotonic()<end:a.update();time.sleep(.02)
        w=a.direct_character_window;self.assertIsNotNone(w);self.assertEqual(w.project_key,key(f.c));self.assertIsNone(getattr(a,'project_explorer_window',None));self.assertIs(w,a.workflows.resume_character(key(f.c)))
        while w.model_future is not None and time.monotonic()<end:a.update();time.sleep(.02)
        with patch.object(a,'playtest_dialog') as dialog:
            self.assertTrue(w.save_playtest());dialog.assert_not_called();__import__('test_character_save').wait_save(w);dialog.assert_called_once_with()
        w.destroy();a.world.project_characters.clear();a.workflows.refresh();self.assertFalse(t.get_children())
        a.mo2_dialog();self.assertEqual(a.mo2_scope.get(),'Full project');a.mo2_scope.set('Characters only');a.mo2_dialog();self.assertEqual(a.mo2_scope.get(),'Full project');a.mo2_window.destroy();a.destroy()
    def test_character_deploy_reuses_owned_target(self):
        from mo2 import Connection
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.replace(next(r for r in f.c.resources if r.editable),f.raw);w=World(size=1,project_characters={key(f.c):capture(f.c)})
        mods=f.root/'mods';mods.mkdir();profile=f.root/'profile';profile.mkdir();exe=f.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').write_text('');(profile/'plugins.txt').write_text('FalloutNV.esm\n');c=Connection(str(exe),str(mods),str(profile))
        report,folder,plugin=c.publish(w,f.m,character_paths=[f.m.path]);self.assertEqual(report['scope'],'characters');types={r.typ for r in walk((folder/plugin).read_bytes())};self.assertIn('NPC_',types);self.assertFalse(types & {'WRLD','CELL','LAND','REFR','NAVM'});c.activate(w);self.assertTrue(all(c.status(w)[:2]));self.assertTrue(any(folder.rglob('*.dds')))
        old=(folder/plugin).read_bytes();w.project_characters[key(f.c)]['sources']['falloutnv.esm']=[0,0]
        with self.assertRaisesRegex(ValueError,'changed or is missing'):c.publish(w,f.m,character_paths=[f.m.path])
        self.assertEqual((folder/plugin).read_bytes(),old);w.project_characters[key(f.c)]=capture(f.c)
        _,folder2,plugin2=c.publish(w,f.m);self.assertEqual((folder,plugin),(folder2,plugin2));self.assertIn('WRLD',{r.typ for r in walk((folder/plugin).read_bytes())})
        c.publish(w,f.m,character_paths=[f.m.path]);self.assertNotIn('WRLD',{r.typ for r in walk((folder/plugin).read_bytes())})
