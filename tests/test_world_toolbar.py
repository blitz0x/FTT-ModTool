import tempfile
import unittest
import sys,time
from pathlib import Path
from unittest.mock import patch
from tkinter import ttk
from app import App


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class WorldToolbarTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):
            self.app=App(Path(folder.name)/'settings.json')
        self.addCleanup(self.app.destroy)
        self.assertTrue(self.app.locations.create_exterior('Toolbar test','ToolbarTest',1,42,0))
        self.app.select_workflow('World Builder',remember=False)
        from window_size_fixture import set_size;set_size(self.app,'1100x650')

    def test_view_toggles_and_diagnostics(self):
        a=self.app;widgets=list(descendants(a.focus_view.center))
        checks={w.cget('text'):w for w in widgets if isinstance(w,ttk.Checkbutton)}
        self.assertNotIn('Ghost',checks);self.assertNotIn('Ground',checks)
        ground=next(w for w in descendants(a.inspector.location_content) if isinstance(w,ttk.Checkbutton) and w.cget('text')=='Snap moved objects to ground')
        old=a.surface_snap.get();ground.invoke();self.assertNotEqual(a.surface_snap.get(),old)
        from preferences import read_settings
        self.assertEqual(read_settings(a.preferences_path)['surface_snap'],a.surface_snap.get());ground.invoke()
        parents={checks[n].master for n in ('Roads','Lighting','Night','Wireframe','Doors')}
        self.assertEqual(len(parents),1)
        for n in ('Roads','Lighting','Night','Wireframe','Doors'):
            self.assertTrue(checks[n].winfo_ismapped())
            self.assertGreaterEqual(checks[n].winfo_width(),checks[n].winfo_reqwidth())
        labels=[str(w.cget('text')) for w in widgets if isinstance(w,(ttk.Label,ttk.Button))]
        self.assertNotIn('Graphics info',labels);self.assertNotIn('Graphics settings',labels)
        self.assertTrue(all(str(w.cget('textvariable'))!=str(a.render_label) for w in widgets if isinstance(w,ttk.Label)))
        self.assertIn('Graphics settings',a.shell.by_title);self.assertIn('Graphics info',a.shell.by_title)

    def test_all_controls_unobscured_at_common_window_sizes(self):
        a=self.app
        a.tool.set('Raise')
        for size in ('1100x650','1500x850','1920x1080'):
            __import__('window_size_fixture').set_size(a,size)
            widgets=list(descendants(a.focus_view.center))
            dropdown=next(w for w in widgets if isinstance(w,ttk.Combobox) and tuple(w.cget('values'))==('Map','3D terrain'))
            self.assertEqual(set(a.tool_buttons),{'Select','Move','Rotate','Scale','Place','Raise','Lower','Flatten','Smooth','Scatter','Paint','Erase','Road'})
            names={'Game Preview','Fit location','Focus arrival','Focus object (C)','Roads','Lighting','Night','Wireframe','Doors','Grid','Angle'}
            other=[w for w in widgets if isinstance(w,(ttk.Button,ttk.Checkbutton)) and w.cget('text') in names and w.winfo_ismapped()]
            self.assertEqual({w.cget('text') for w in other},names)
            for w in [dropdown,*a.tool_buttons.values(),*other,a.radius_slider,a.power_slider]:
                self.assertTrue(w.winfo_ismapped(),(size,str(w)))
                x=w.winfo_rootx()+w.winfo_width()//2;y=w.winfo_rooty()+w.winfo_height()//2
                hit=a.winfo_containing(x,y)
                self.assertTrue(hit is w or str(hit).startswith(str(w)+'.'),(size,str(w),str(hit)))
                self.assertGreaterEqual(w.winfo_rootx(),a.focus_view.center.winfo_rootx())
                self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),a.focus_view.center.winfo_rootx()+a.focus_view.center.winfo_width())
            self.assertLess(a.canvas.winfo_rooty()-a.focus_view.center.winfo_rooty(),420 if size=='1100x650' else 290 if size=='1500x850' else 190)

    def test_top_button_and_compact_scene_menu(self):
        a=self.app;a.update();widgets=list(descendants(a.focus_view.center))
        top=next(w for w in widgets if isinstance(w,ttk.Button) and w.cget('text')=='Top (T)')
        pitch=a.view.camera.pitch;top.invoke();a.update();self.assertEqual(a.view.camera.pitch,90)
        top.invoke();a.update();self.assertEqual(a.view.camera.pitch,pitch)
        menu=next(w for w in widgets if isinstance(w,ttk.Menubutton) and w.cget('text')=='Scene…')
        self.assertTrue(menu.winfo_ismapped());__import__('window_size_fixture').set_size(a,'1920x1080');self.assertFalse(menu.winfo_ismapped())
        self.assertTrue(all(any(isinstance(w,ttk.Button) and w.cget('text')==name and w.winfo_ismapped() for w in widgets) for name in ('Travel & connections','Navigation meshes')))

    def test_tool_sizes_and_context(self):
        a=self.app
        for name,b in a.tool_buttons.items():
            from scene_toolbar import tool_label
            self.assertEqual(b.cget('text'),tool_label(name));self.assertEqual(str(b.cget('compound')),'left')
            self.assertEqual(bool(b.winfo_ismapped()),name in ('Select','Move','Rotate','Scale','Place','Scatter'),name)
        a.focus_view.brush.terrain_drawer.button.invoke();a.update()
        for name,b in a.tool_buttons.items():
            self.assertTrue(b.winfo_ismapped(),name)
            self.assertGreaterEqual(b.winfo_width(),36,name)
            self.assertGreaterEqual(b.winfo_height(),26,name)
            self.assertTrue(b.tooltip_text)
        self.assertFalse(a.radius_slider.winfo_ismapped())
        a.tool_buttons['Raise'].invoke();a.update()
        self.assertEqual(a.tool.get(),'Raise');self.assertTrue(a.radius_slider.winfo_ismapped());self.assertTrue(a.power_slider.winfo_ismapped())
        scatter=a.tool_buttons['Scatter'];self.assertTrue(scatter.winfo_ismapped());a.tool.set('Scatter');a.update();self.assertTrue(scatter.winfo_ismapped());self.assertFalse(a.radius_slider.winfo_ismapped())
        a.tool.set('Move');a.update();self.assertFalse(a.radius_slider.winfo_ismapped());self.assertTrue(scatter.winfo_ismapped())
        self.assertGreater(a.canvas.winfo_height(),100)
        __import__('window_size_fixture').set_size(a,'1920x1080')
        for b in a.tool_buttons.values():self.assertTrue(b.winfo_ismapped())
        __import__('window_size_fixture').set_size(a,'1100x650')
        for b in a.tool_buttons.values():self.assertTrue(b.winfo_ismapped())

if __name__=='__main__':unittest.main()
