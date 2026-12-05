import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app import App
from design_ui import Action

class DesignTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(Path(t.name)/'settings.json')
        self.addCleanup(self.a.destroy);self.a.select_workflow('World Builder',remember=False);self.a.geometry('1100x650');self.a.update()
    def test_navigation_visible_at_minimum_size(self):
        a=self.a
        self.assertTrue(a.locations.create_exterior('UI test','UITest',1,42,0));a.update()
        for w in a.shell.workspace_buttons.values():
            self.assertTrue(w.winfo_ismapped());self.assertGreater(w.winfo_width(),50);self.assertTrue(w.tooltip_text)
        self.assertTrue(a.shell.find_button.winfo_ismapped());self.assertGreater(a.shell.find_button.winfo_width(),45)
        self.assertGreater(a.canvas.winfo_height(),100)
    def test_command_search_and_dispatch(self):
        a=self.a;calls=[];a.shell.actions.append(Action('Test command','Find the test destination.',lambda:calls.append('called'),'Test'))
        p=a.shell.open_palette();p.query.set('test destination');self.assertEqual(len(p.matches),1);p.activate();self.assertEqual(calls,['called']);self.assertFalse(p.winfo_exists())
        p=a.shell.open_palette();p.query.set('nothing matches xyz');self.assertTrue(p.run.instate(['disabled']));p.activate();self.assertTrue(p.winfo_exists());p.destroy()
    def test_context_help_and_palette_reuse(self):
        a=self.a;a.tool.set('Move');self.assertIn('axis handles',a.tool_hint.get());a.tool.set('Raise');self.assertIn('Raise terrain',a.tool_hint.get());p=a.shell.open_palette();self.assertIs(p,a.shell.open_palette());p.destroy()
    def test_menu_and_navigation_routes(self):
        a=self.a;self.assertEqual(a.shell.menubar.entrycget('File','label'),'File');self.assertEqual(a.shell.menubar.entrycget('Workspaces','label'),'Workspaces');self.assertIn('Skybox Studio',a.shell.by_title)
        with patch.object(a,'require_master',return_value=False) as guard:
            a.shell.by_title['Game Assets'].callback();guard.assert_called_once()
        self.assertIsNone(a.game_master)

    def test_pbr_library_route_and_asset_shortcuts(self):
        a=self.a
        with patch('pbr_materials_ui.open_studio') as studio:
            a.shell.workspace_buttons['PBR Material Library'].invoke();studio.assert_called_once_with(a)
            self.assertEqual(a.workflows.active,'World Builder')
        a.select_workflow('Assets & records');a.update()
        def buttons(w):
            return ([w.cget('text')] if w.winfo_class()=='TButton' else [])+[label for child in w.winfo_children() for label in buttons(child)]
        labels=buttons(a.workflows.panel)
        self.assertIn('Open Record Studio…',labels);self.assertNotIn('Asset Studio…',labels);self.assertNotIn('PBR Material Studio…',labels)

    def test_world_builder_has_no_secondary_shortcut_row(self):
        a=self.a
        self.assertTrue(a.locations.create_exterior('Toolbar test','ToolbarTest',1,42,0))
        for size in ('1100x650','1920x1080'):
            a.geometry(size);a.update()
            for workspace in ('World Builder','Home','World Builder'):
                a.select_workflow(workspace);a.update()
                self.assertFalse(hasattr(a.shell,'world_nav'))
                labels={w.cget('text') for f in a.winfo_children() if f.winfo_class()=='TFrame' and f.winfo_ismapped() for w in f.winfo_children() if w.winfo_class()=='TButton' and w.winfo_ismapped()}
                self.assertTrue(labels.isdisjoint({'Interiors','Travel','Game Assets','Sky & Weather','Navigation'}))
        menu=a.nametowidget(a.shell.menubar.entrycget('Workspaces','menu'))
        entries={menu.entrycget(i,'label') for i in range(menu.index('end')+1) if menu.type(i)=='command'}
        self.assertTrue({'Interiors','Travel & connections','Game Assets','Skybox Studio','Navigation meshes'}.issubset(entries))

    def test_sky_access_from_globals(self):
        a=self.a
        for size in ('1100x650','1920x1080'):
            a.geometry(size);e=a.workflows.explorer('Globals');a.update()
            b=e.sky_button
            self.assertEqual(b.cget('text'),'Sky & Weather…')
            self.assertTrue(b.winfo_ismapped())
            self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
            with patch.object(a,'open_sky') as open_sky:
                b.invoke();open_sky.assert_called_once_with()
            e.select_tab('Contents');a.update();self.assertFalse(b.winfo_ismapped())
        a.select_workflow('Assets & records');a.update()
        def buttons(w):
            return ([w.cget('text')] if w.winfo_class()=='TButton' else [])+[label for child in w.winfo_children() for label in buttons(child)]
        self.assertNotIn('Sky & Weather…',buttons(a.workflows.panel))
