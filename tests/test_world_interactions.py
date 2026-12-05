"""Interaction parity for the four World Builder adapters."""
import unittest
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace as E
from interiors import new_cell
import test_original_workspace

class Interactions(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def state(self,scene,enabled):
        self.assertEqual({k:b.instate(['!disabled']) for k,b in scene.object_actions.items()},dict(zip(('Focus selected mesh','Preview selected model','Duplicate (Ctrl+D)','Delete selected'),enabled)))
    def shape(self,slot=0):
        return dict(slot=slot,base=0x101,x=1024+slot*64,y=1024,offset=12,scale=1.5,angle=30,angle_x=15,angle_y=5)
    def test_constructed_context_and_copy(self):
        a=self.app();a.world.objects=[self.shape(),self.shape(1)];c=new_cell(a.world,'Interaction room');c['objects']=[self.shape(),self.shape(1)];a.world.interiors.append(c);a.sync();a.locations.open((0,-1));a.update()
        for s in (a,None):
            if s is None:a.locations.open((0,c['slot']));a.update();s=a.interior_window
            s.clear_selection();self.state(s,(False,False,False,False));self.assertTrue(s.place_copy_button.instate(['disabled']))
            s.all_objects();self.state(s,(True,False,True,True));self.assertTrue(s.place_copy_button.instate(['disabled']))
            s.select_many((0,));s.refresh_objects() if s is a else s.refresh();self.state(s,(True,True,True,True));self.assertTrue(s.place_copy_button.instate(['!disabled']))
            before=deepcopy(a.world.__dict__);s.place_copy_button.invoke();self.assertEqual(s.tool.get(),'Place');self.assertEqual(a.world.__dict__,before)
            if s is a:o=s.placement_candidate((1500,1500),True)
            else:
                with patch.object(s,'plane_pick',return_value=(1500,1500)):o,_=s.placement_candidate(100,100,True)
            self.assertEqual(tuple(o[k] for k in ('scale','angle','angle_x','angle_y')),(1.5,30,15,5));self.assertNotIn('slot',o);self.assertNotIn('link',o)
            s.placed_objects.query.set('no such asset');self.assertIn('1 hidden',s.placed_objects.count.get());self.assertTrue(s.place_copy_button.instate(['!disabled']));s.clear_selection();self.assertIn('0 selected',s.placed_objects.count.get());s.placed_objects.query.set('')
        self.assertFalse(self.errors)
    def test_original_context_and_copy(self):
        a=self.app()
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();s=a.locations.original_editor.scene
            s.clear_selection();self.state(s,(False,False,False,False));self.assertTrue(s.place_copy_button.instate(['disabled']))
            s.category.set('Search all');s.query.set('00000101');self.assertTrue(s.select_by_id(0x101));s.add_at(1000 if s.mojave else -100,2000 if s.mojave else -200,12)
            s.update_target(dict(scale=1.5,angle=30,angle_x=15,angle_y=5));s.select_object(s.target());self.state(s,(True,True,True,True));before=deepcopy(a.world.__dict__)
            self.assertTrue(s.place_copy_button.instate(['!disabled']));s.place_copy_button.invoke();self.assertEqual(s.tool.get(),'Place');self.assertEqual(a.world.__dict__,before)
            o=s.placement_candidate(1500 if s.mojave else -150,2500 if s.mojave else -250,12,True);self.assertEqual(tuple(o[k] for k in ('scale','angle','angle_x','angle_y')),(1.5,30,15,5));self.assertNotIn('ref',o)
            protected=next((o for o in s.refs if o['ref']!=-999 and not o['movable']),None)
            if protected:
                s.select_object(protected);self.state(s,(True,True,False,False));self.assertTrue(s.place_copy_button.instate(['disabled']))
        self.assertFalse(self.errors)
    def test_place_toolbar_and_list_keys(self):
        a=self.app();c=new_cell(a.world,'Key room');c['objects']=[self.shape()];a.world.interiors.append(c);a.sync();a.locations.open((0,-1));a.update()
        for s in (a,None):
            if s is None:a.locations.open((0,c['slot']));a.update();s=a.interior_window
            if s is a:s.pending=None
            else:s.asset=None
            s.tool.set('Select');s.tool_buttons['Place'].invoke();self.assertEqual(s.tool.get(),'Select');self.assertEqual(s.right_tabs.index(s.right_tabs.select()),0)
            (s.kind if s is a else s.category).set('Search all');s.query.set('00000101');s.assets.selection_set(0);(s.asset_selected if s is a else s.select_asset)();s.tool_buttons['Place'].invoke();self.assertEqual(s.tool.get(),'Place')
            self.assertEqual((s.pending if s is a else s.asset).id,0x101)
        s=a.interior_window;s.tool.set('Select');s.select_many((0,));s.refresh();s.right_tabs.select(1);s.objects.focus_force();a.update();s.objects.event_generate('<Control-d>');a.update();self.assertEqual(len(s.cell()['objects']),2);s.objects.focus_force();a.update();s.objects.event_generate('<Delete>');a.update();self.assertEqual(len(s.cell()['objects']),1);self.assertFalse(self.errors)
