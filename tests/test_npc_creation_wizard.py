"""Exercise the actual Home-to-character journey, not the removed checklist."""
import unittest
from unittest.mock import patch
from copy import deepcopy
from types import SimpleNamespace
import test_npc_design
from narrative import state
from workflow_wizards import open_task
from core import World, export, walk

class CreationJourney(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp
    def app(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.sync();a.update();self.assertTrue(a.new_named_project('Wizard',self.root));self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e);return a
    def test_general_npc_home_button(self):
        from ftt.actors.npc_creation_wizard import NPCCreationWizard
        from workflow_wizards import TASKS, NewProjectDialog
        a=self.app();a.update()
        buttons={w.cget('text'):w for w in a.workflows.home_actions.winfo_children() if w.winfo_class()=='TButton'}
        self.assertIn('NPC…',buttons)
        self.assertNotIn('Create a character…',buttons)
        self.assertLess((int(buttons['NPC…'].grid_info()['row']),int(buttons['NPC…'].grid_info()['column'])),(int(buttons['Companion…'].grid_info()['row']),int(buttons['Companion…'].grid_info()['column'])))
        self.assertIn('Merchant…',buttons)
        buttons['NPC…'].invoke();a.update();w=a.task_guide
        self.assertIsInstance(w,NPCCreationWizard);self.assertEqual(w.creation_task,'npc');self.assertFalse(w.roles_panel.enabled.get());self.assertFalse(w.roles_panel.companion_enabled.get())
        w.vars['name'].set('Ordinary Resident');w.guide_show(6);w.save();a.update()
        n=next(iter(state(a.world)['npcs'].values()));self.assertEqual(n['name'],'Ordinary Resident');self.assertFalse(n.get('merchant'));self.assertFalse(n.get('companion'))
        a.select_workflow('Home');a.update();d=NewProjectDialog.open(a);self.assertEqual(d.options['Create an NPC'],'npc');d.destroy()
        self.assertFalse(self.errors,self.errors)
    def test_home_to_saved_character(self):
        from ftt.actors.npc_creation_wizard import NPCCreationWizard
        a=self.app();w=open_task(a,'npc');a.update();self.assertIsInstance(w,NPCCreationWizard);self.assertIs(w,open_task(a,'npc'));self.assertEqual(w.current_origin(),'generic');self.assertEqual(w.get('race'),'Human');self.assertFalse(w.edid_entry.winfo_viewable());self.assertTrue(w.guide_next.winfo_viewable());self.assertFalse(w.save_button.winfo_viewable());w.next_page();self.assertEqual(w.guide_page,0);self.assertIn('name',w.guide_error.get());w.vars['name'].set('New Character');w.next_page();a.update();self.assertEqual(w.guide_page,1);w.wear_armor(0x920);w.next_page();a.update();self.assertEqual(w.guide_indices[w.guide_page],3);self.assertTrue(w.inventory_panel.custom());self.assertEqual(w.inventory_panel.rows,[dict(item=0x920,count=1)]);w.guide_show(1);w.wear_armor(0x922);self.assertEqual(w.inventory_panel.rows,[dict(item=0x922,count=1)]);w.guide_show(2);w.next_page();w.personality.set('Protective guard');w.apply_personality();w.next_page();w.next_page();a.update();self.assertEqual(w.guide_indices[w.guide_page],2);self.assertFalse(w.placement_widgets[0].winfo_viewable());w.next_page();a.update();self.assertIn('New Character',w.summary.get());self.assertTrue(w.save_button.winfo_viewable());self.assertFalse(state(a.world)['npcs']);w.save_button.invoke();a.update();self.assertFalse(w.winfo_exists());self.assertEqual(len(state(a.world)['npcs']),1);n=next(iter(state(a.world)['npcs'].values()));self.assertEqual(n['name'],'New Character');self.assertEqual(n['inventory'],[dict(item=0x922,count=1)]);self.assertEqual(n['behavior']['aggression'],1);self.assertTrue(a.save());self.assertEqual(World.load(a.project).narrative,a.world.narrative);self.assertFalse(self.errors,self.errors)
    def test_project_picker_cancel_and_confirm(self):
        a=self.app();a.locations.create_interior('Meeting room');w=open_task(a,'npc');w.vars['name'].set('Guide');w.guide_show(5);a.update();before=deepcopy(a.world.narrative);picker=w.pick_project_location();a.update();self.assertEqual(picker.rows,[('Meeting room (indoors)',(0,0))]);picker.tree.selection_set('0');picker.choose();a.update();p=next(x for x in w.winfo_children() if x.__class__.__name__=='VanillaInteriorPicker');p.close();a.update();self.assertEqual(w.get('location'),'Not placed');picker=w.pick_project_location();picker.tree.selection_set('0');picker.choose();a.update();p=next(x for x in w.winfo_children() if x.__class__.__name__=='VanillaInteriorPicker');p.mode.set('Plane');p.plane.set('48');p.tool.set('Place');p.camera.x,p.camera.y,p.camera.z=500,600,48;p.draw();x,y,_=p.camera.project(500,600,48);p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update();self.assertEqual(w.friendly_location(),'Meeting room');self.assertEqual(a.world.narrative,before);w.guide_show(6);w.save();a.update();self.assertEqual(next(iter(state(a.world)['npcs'].values()))['placement']['cell'],0);p=self.root/'Guide.esp';export(a.world,a.game_master,p);self.assertTrue(any(r.typ=='NPC_' for r in walk(p.read_bytes())));self.assertFalse(self.errors,self.errors)
    def test_cancel_and_advanced(self):
        a=self.app();w=open_task(a,'npc');w.vars['name'].set('Draft');w.toggle_guide();a.update();self.assertTrue(w.edid_entry.winfo_viewable());w.toggle_guide();a.update();self.assertFalse(w.edid_entry.winfo_viewable());self.assertEqual(w.get('name'),'Draft');w.destroy();self.assertFalse(state(a.world)['npcs']);self.assertFalse(self.errors,self.errors)
    def test_merchant_direct(self):
        a=self.app();w=open_task(a,'merchant');self.assertTrue(w.roles_panel.enabled.get());w.vars['name'].set('Shopkeeper');w.roles_panel.rows=[dict(item=0x920,count=1)];w.guide_show(6);w.save();a.update();self.assertTrue(next(iter(state(a.world)['npcs'].values()))['merchant']);self.assertFalse(self.errors,self.errors)

    def test_carried_items_editable_without_unlock(self):
        from test_npc_inventory import InventoryTests
        from ftt.actors.npc_inventory import rows_from_parts
        from core import fields
        InventoryTests.prepare(self)
        a=self.app();w=open_task(a,'npc');w.vars['name'].set('Equipped character');w.next_page();w.wear_armor(0x920);w.next_page();a.update();p=w.inventory_panel
        self.assertTrue(p.custom());self.assertFalse(p.add.instate(['disabled']));self.assertFalse(p.create.instate(['disabled']));self.assertEqual(p.rows,[dict(item=0x920,count=1)])
        p.search.set('Test gun');p.available.selection_set(str(0x930));p.add.invoke();p.search.set('Test rounds');p.available.selection_set(str(0x932));p.qty.set('24');p.add.invoke();p.qty.set('30');p.setqty.invoke()
        w.guide_show(1);w.wear_armor(0x922);w.next_page();a.update();self.assertEqual({r['item']:r['count'] for r in p.rows},{0x922:1,0x930:1,0x932:30});self.assertFalse(p.add.instate(['disabled']));w.guide_show(6);w.save();a.update();out=self.root/'Equipped.esp';export(a.world,self.m,out);npc=next(r for r in walk(out.read_bytes()) if r.typ=='NPC_');self.assertEqual({r['item']:r['count'] for r in rows_from_parts(fields(npc.data()))},{0x922:1,0x930:1,0x932:30});self.assertFalse(self.errors,self.errors)
    def test_personality_explains_actual_settings(self):
        from ftt.actors.npc_behavior import PRESETS
        a=self.app();w=open_task(a,'npc');w.vars['name'].set('Personality');w.guide_show(3);a.update()
        for label,preset in w.personality_presets.items():
            w.personality.set(label);w.apply_personality();self.assertEqual(w.personality.get(),label);self.assertEqual(w.personality_detail.get(),w.personality_descriptions[label]);v=w.behavior_panel.value()
            if preset is None:self.assertIsNone(v)
            else:self.assertEqual({k:v[k] for k in PRESETS[preset]},PRESETS[preset])
        w.personality.set('Protective guard');w.apply_personality();w.toggle_guide();w.behavior_panel.vars['energy'].set('42');w.toggle_guide();a.update();self.assertIn('Custom behavior',w.personality.get());self.assertIn('custom combat',w.personality_detail.get());self.assertEqual(w.behavior_panel.value()['energy'],42);self.assertFalse(self.errors,self.errors)
