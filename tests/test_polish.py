import unittest
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk
from core import World
from interiors import new_cell
from ftt.travel.door_network import connect
from test_door_network import door
import test_core

class PolishTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.a=a;self.addCleanup(a.destroy);w=World(size=2,objects=[door(0),door(1,2400)]);c=new_cell(w,'House');c['objects']=[door(0,4000,4000)];w.interiors.append(c);connect(w,f.m,(-1,0),(0,0));a.world=w;a.game_master=f.m;a.sync();a.update()
    def test_pair_draft_protected_and_filter(self):
        a=self.a;n=a.open_door_network((-1,0));a.update();n.distance.set('225');self.assertTrue(n.pair_dirty());n.query.set('no match');self.assertEqual(n.keys[0],(-1,0));self.assertFalse(n.overview.selection());self.assertIn('House',n.endpoint_titles[1].get());n.query.set('')
        with patch('ftt.travel.door_network_ui.messagebox.askyesno',return_value=False):
            self.assertFalse(n.close());self.assertFalse(n.select_source((-1,1)));self.assertEqual(n.distance.get(),'225')
        n.save_pair();self.assertFalse(n.pair_dirty());self.assertEqual(a.world.door_links[0]['distance'],225);self.assertTrue(n.close())
    def test_world_entry_buttons_and_source_switch(self):
        a=self.a;n=a.open_arrival();a.tk.call('tk','scaling',2.0);a.geometry('1100x800');a.update();v=n.vanilla
        for manual in (False,True):
            if manual:v.toggle_manual();a.update()
            for b in (v.arrival_btn,v.save_btn,v.remove_btn,n.close_btn):
                self.assertTrue(b.winfo_ismapped(),b.cget('text'));self.assertGreaterEqual(b.winfo_height(),b.winfo_reqheight());self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth())
        for k in ('x','y','z'):v.values[k].set('100')
        v.manual_landing={'x':100,'y':100,'z':100,'angle':0};v.moves={'100':{'x':100}};v.kind.set('Mojave exterior');self.assertEqual(v.values['x'].get(),'');self.assertIsNone(v.manual_landing);self.assertEqual(v.moves,{})
        v.load();n.close()
    def test_wheel_does_not_modify_spinbox(self):
        a=self.a;v=tk.StringVar(a,value='5');s=ttk.Spinbox(a,from_=0,to=10,textvariable=v);s.pack();a.update();s.event_generate('<MouseWheel>',delta=120);s.event_generate('<Button-4>');a.update();self.assertEqual(v.get(),'5');s.destroy()
