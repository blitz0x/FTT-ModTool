import gc
import unittest, tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from setup_checklist import ScrollColumn
from ftt.actors.npc_life_ui import routine_rows, ROUTINES
from ftt.actors.npc_schedule import hours
import test_npc_creation_wizard as fixture

class HomeClick(unittest.TestCase):
    def test_click_and_focus(self):
        # Retire the standalone Tk interpreter on its owner thread before the
        # subsequent application starts asynchronous storage work.
        self.addCleanup(gc.collect);root=tk.Tk();self.addCleanup(root.destroy);root.geometry('400x230');col=ScrollColumn(root);col.pack(fill='both',expand=True);calls=[]
        top=ttk.Button(col.content,text='Create',command=lambda:calls.append('create'));top.pack(fill='x')
        for i in range(30):ttk.Label(col.content,text=f'Row {i}').pack()
        bottom=ttk.Button(col.content,text='Bottom');bottom.pack();col.connect();root.update();root.focus_force();root.update();before=col.canvas.yview()
        top.event_generate('<ButtonPress-1>',x=5,y=5);top.focus_set();root.update();col.focus_reveal(SimpleNamespace(widget=col.content));root.update();self.assertEqual(col.canvas.yview(),before)
        top.event_generate('<ButtonRelease-1>',x=5,y=5);root.update();self.assertEqual(calls,['create']);bottom.focus_set();root.update();self.assertGreater(col.canvas.yview()[0],0);top.focus_set();root.update();self.assertEqual(col.canvas.yview()[0],0)
    def test_daily_presets(self):
        self.assertEqual(routine_rows('No custom routine'),[])
        for name in list(ROUTINES)[1:]:
            r=routine_rows(name,True);self.assertEqual(set.union(*(hours(x) for x in r)),set(range(168)))
            self.assertTrue(all(x['target']==['spawn'] for x in r));self.assertTrue(r[-1]['services'])

class LifeJourney(unittest.TestCase):
    setUp=fixture.CreationJourney.setUp
    app=fixture.CreationJourney.app
    def test_draft_and_native_export(self):
        from test_npc_factions import FactionTests
        from workflow_wizards import open_task
        from narrative import state
        from core import export, walk, fields, U
        FactionTests.prepare(self);a=self.app();w=open_task(a,'npc');w.vars['name'].set('Resident');w.guide_show(3);a.update()
        d=w.open_life('routine');d.pick.set('Live near their starting spot');d.apply();a.update();self.assertEqual([r['type'] for r in w.schedule_panel.rows],['Sleep','Eat','Sandbox']);self.assertFalse(state(a.world)['npcs'])
        d=w.open_life('factions');d.search.set('Vanilla faction');d.add_group();d.apply();a.update();self.assertEqual(w.faction_panel.rows,[dict(faction=0x950,rank=0)])
        d=w.open_life('factions');d.tree.selection_set('0');d.remove_group();d.destroy();self.assertEqual(len(w.faction_panel.rows),1)
        w.guide_show(6);self.assertIn('Daily activities: 3',w.summary.get());w.save();a.update();n=next(iter(state(a.world)['npcs'].values()));self.assertEqual(len(n['schedule']),3);self.assertEqual(n['factions'],[dict(faction=0x950,rank=0)]);out=self.root/'Life.esp';export(a.world,self.m,out);rs=list(walk(out.read_bytes()));self.assertEqual(sum(r.typ=='PACK' for r in rs),3);npc=next(r for r in rs if r.typ=='NPC_');self.assertIn((0x950,0),[U('<Ib',b) for k,b in fields(npc.data()) if k=='SNAM']);self.assertFalse(self.errors,self.errors)
