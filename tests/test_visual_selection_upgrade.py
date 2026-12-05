import tkinter as tk
from tkinter import ttk
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from core import Entry, z
from ftt.actors.npc_inventory import PROJECT_BASE
from item_visuals import item_visual
from picker_visual import AssetInspector
import test_picker_visual as fixture

class VisualSelectionUpgrade(unittest.TestCase):
    setUp=fixture.PickerRegression.setUp
    pump=fixture.PickerRegression.pump
    descendants=fixture.PickerRegression.descendants
    def test_ground_swatch_picker_and_grab(self):
        a=self.a;d=a.locations.new_location('Exterior',guided=True,exterior_only=True);a.update()
        selected=next(k for k,v in d.ground_entries.items() if v==0x110);d.ground_choice.set(selected)
        self.assertTrue(self.pump(lambda:d.ground_swatch.photo is not None))
        picker=d.choose_ground();a.update();ins=next(c for c in self.descendants(picker) if isinstance(c,AssetInspector))
        self.assertTrue(ins.repeat.get());self.assertTrue(self.pump(lambda:ins.photo is not None));self.assertEqual(ins.get_selection().id,0x110)
        next(c for c in self.descendants(picker) if isinstance(c,ttk.Button) and c.cget('text')=='Cancel').invoke();self.assertEqual(a.grab_current(),d);self.assertEqual(d.ground_choice.get(),selected)
        d.destroy();a.update();self.assertTrue(d.ground_swatch.closed);self.assertEqual(self.errors,[])
    def test_item_model_icon_and_project_template(self):
        a=self.a;record=lambda typ,parts:SimpleNamespace(typ=typ,fields=lambda:parts)
        a.game_master.npc_items[0x900]=record('WEAP',{'FULL':z('Pistol'),'MODL':z('weapons/pistol.nif')})
        a.game_master.npc_items[0x901]=record('AMMO',{'FULL':z('Ammunition'),'ICON':z('interface/icons/ammo.dds')})
        self.assertEqual(item_visual(a,0x900).model,'weapons/pistol.nif');self.assertEqual(item_visual(a,0x901).preview_texture,'textures/interface/icons/ammo.dds')
        a.world.record_registry={'patch':{'edits':[{'local':0x800,'kind':'duplicate','id':0x900,'context':['falloutnv.esm'],'changes':{'FULL':'My pistol','MODL':'weapons/custom.nif'}}]}}
        visual=item_visual(a,PROJECT_BASE+0x800);self.assertEqual(visual.model,'weapons/custom.nif');self.assertEqual(visual.name,'My pistol');self.assertEqual(visual.source,'Project')
        a.world.record_registry={}
    def test_item_picker_preview(self):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        a=self.a;record=SimpleNamespace(typ='WEAP',fields=lambda:{'EDID':z('Pistol'),'FULL':z('Pistol'),'MODL':z('weapons/pistol.nif')});a.game_master.npc_items[0x900]=record
        a.ensure_mesh_library();from meshes import Mesh
        model=Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)])
        with patch.object(a.mesh_library,'load',return_value=model):
            d=QuestItemPicker(a,a.game_master,lambda n:None,app=a);a.update();d.tree.selection_set(str(0x900));self.assertTrue(self.pump(lambda:d.item_preview.preview.mesh is model));d.destroy();a.update()
        self.assertEqual(self.errors,[])
