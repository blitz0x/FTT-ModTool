"""Keep shared World Builder controls in the same position across four editors."""
import unittest
from tkinter import ttk
from interiors import new_cell
from test_original_workspace import Integration
from test_world_toolbar import descendants

class SharedToolbarLayout(unittest.TestCase):
    setUp=Integration.setUp
    app=Integration.app
    def test_equal_width_shared_controls_and_menu(self):
        a=self.app();a.geometry('1920x1080')
        c=new_cell(a.world,'Room');a.world.interiors.append(c)
        names={'Game Preview','Undo','Redo','Roads','Lighting','Night','Wireframe','Doors','Select (1)','Move (2)','Rotate (3)','Scale (4)','Place (5)','Fit location','Focus object (C)','Focus arrival','Top (T)','Travel & connections','Navigation meshes','Grid','Angle','Edge snap'}
        expected=None
        for loc in ((a.world.world_slot,-1),(a.world.world_slot,c['slot']),(-1,0x106),(-1,0x103)):
            if loc[0]==-1:a.set_original_area_included(loc[1],True)
            self.assertTrue(a.locations.open(loc));a.update()
            s=a.locations.original_editor.scene if loc[0]==-1 else a.interior_window if loc[1]!=-1 else a
            center=s.canvas.master;center.master.sashpos(0,220);center.master.sashpos(1,1540);a.update()
            controls=[w for w in descendants(center) if isinstance(w,(ttk.Button,ttk.Checkbutton,ttk.Radiobutton)) and w.winfo_ismapped()]
            labels={w.cget('text') for w in controls};self.assertNotIn('Controls',labels);self.assertNotIn('?',labels)
            positions={w.cget('text'):(w.winfo_rootx()-center.winfo_rootx(),w.winfo_rooty()-center.winfo_rooty()) for w in controls if w.cget('text') in names}
            self.assertEqual(set(positions),names)
            if expected is None:expected=positions
            else:self.assertEqual(positions,expected,loc)
            self.assertIn('Movement settings',a.shell.by_title);self.assertIn('Keyboard and mouse help',a.shell.by_title)
            if loc[1]!=-1 and (loc[0]!=-1 or loc[1]==0x103):
                for label in ('Roads','Night'):self.assertTrue(next(w for w in controls if w.cget('text')==label).instate(['disabled']))
        self.assertFalse(self.errors)
    def test_original_arrival_focus_is_read_only(self):
        a=self.app();a.set_original_area_included(0x103,True);a.locations.open((-1,0x103));a.update();s=a.locations.original_editor.scene
        s.focus_arrival();self.assertIn('No connected arrival',s.note.get())
        a.world.route=dict(cell=0x103,door=0x102,x=-100,y=200,z=10,angle=0,landing=dict(x=-100,y=40,z=18,angle=0))
        from copy import deepcopy
        before=deepcopy(a.world.__dict__);s.focus_arrival();a.update();self.assertEqual((s.camera.x,s.camera.y,s.camera.z),(-100,40,18));self.assertEqual(a.world.__dict__,before);self.assertFalse(self.errors)
