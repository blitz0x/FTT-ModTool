import unittest
from unittest.mock import patch
import construction_layers as L
from core import World, export
from interiors import new_cell
from multiworld import add,switch
from regional_view import RegionalView
import test_core
import test_original_workspace


def obj(i):
    return dict(slot=i,base=0x101,x=1000+i*128,y=1000,offset=0,angle=0,scale=1)

class LayerTests(unittest.TestCase):
    def setUp(self):
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        self.w=World(size=1,relief=0,auto_navigation=False,objects=[obj(i) for i in range(3)])
    def test_lifecycle(self):
        w=self.w; L.add(w,'Architecture'); L.assign(w,w.objects[:2],'Architecture');L.set_state(w,'Architecture',visible=False)
        self.assertEqual([i for i,_ in L.rows(w)],[2]);self.assertFalse(L.editable(w,w.objects[0]))
        self.assertEqual([i for i,_ in RegionalView().rows(w,{0})],[2]); L.set_state(w,'Architecture',visible=True,locked=True)
        self.assertEqual(len(L.rows(w)),3);self.assertFalse(L.editable(w,w.objects[0]))
        with self.assertRaises(ValueError):L.assign(w,w.objects[:1],L.DEFAULT)
        L.rename(w,'Architecture','Buildings');self.assertEqual(L.inventory(w),{L.DEFAULT:1,'Buildings':2});self.assertTrue(L.state(w,'Buildings')['locked'])
        L.remove(w,'Buildings');self.assertEqual(L.inventory(w),{L.DEFAULT:3});self.assertTrue(all(L.editable(w,o) for o in w.objects));w.validate()
    def test_world_and_room_roundtrip(self):
        w=self.w;c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[obj(0)];L.add(c,'Furniture');L.assign(c,c['objects'],'Furniture');L.set_state(c,'Furniture',locked=True)
        L.add(w,'Roads');L.assign(w,w.objects[:1],'Roads');L.set_state(w,'Roads',visible=False)
        w=add(w,'Other','OtherWorld',size=1);self.assertFalse(L.definitions(w));L.add(w,'Plants');w=switch(w,0)
        self.assertEqual(L.inventory(w),{L.DEFAULT:2,'Roads':1});self.assertFalse(L.visible(w,w.objects[0]));self.assertFalse(L.editable(w.interiors[0],w.interiors[0]['objects'][0]))
        p=self.fx.root/'Layers.ftt';w.save(p);r=World.load(p);self.assertEqual(r.construction_layers,w.construction_layers);self.assertEqual(r.interiors,w.interiors);self.assertIn('Plants',L.definitions(switch(r,1)))
    def test_export_is_identical(self):
        w=self.w;c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[obj(0)]
        p=self.fx.root/'Layers.esm';export(w,self.fx.m,p);before=p.read_bytes()
        for loc in (w,c):
            L.add(loc,'Objects');L.assign(loc,L.objects(loc),'Objects');L.set_state(loc,'Objects',visible=False,locked=True)
        export(w,self.fx.m,p);self.assertEqual(before,p.read_bytes())
    def test_reject_invalid_metadata(self):
        self.w.construction_layers={'bad':{'locked':'true'}}
        with self.assertRaises(ValueError):self.w.validate()

class EditorLayers(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def test_editor_selection_and_undo(self):
        from construction_layers_ui import open_layers
        from tkinter import ttk
        a=self.app();a.world.objects=[obj(i) for i in range(3)];c=new_cell(a.world,'Room');c['objects']=[obj(i) for i in range(3)];a.world.interiors.append(c);a.sync();a.locations.open((0,-1));a.update()
        def buttons(widget):
            return [x for child in widget.winfo_children() for x in ([child] if isinstance(child,ttk.Button) else buttons(child))]
        for interior in (False,True):
            if interior:a.locations.open((0,c['slot']));a.update()
            editor=a.interior_window if interior else a
            location=lambda:editor.cell() if interior else a.world
            editor.select_many([0,1]);editor.refresh() if interior else editor.refresh_objects()
            win=open_layers(editor,interior);a.update();bs={b['text']:b for b in buttons(win)}
            with patch('construction_layers_ui.simpledialog.askstring',return_value='Architecture'):bs['New layer'].invoke()
            bs['Assign selection'].invoke();self.assertEqual([L.name(o) for o in L.objects(location())],['Architecture','Architecture',L.DEFAULT]);bs['Lock / unlock'].invoke();editor.all_objects();self.assertEqual(len(editor.selected_items()),1)
            bs['Show / hide'].invoke();self.assertEqual([i for i,_ in L.rows(location())],[2]);a.update();a.undo_action();a.update();self.assertEqual(len(L.rows(location())),3);a.redo_action();a.update();self.assertEqual(len(L.rows(location())),1)
            win.destroy();self.assertFalse(self.errors)
