import unittest
from copy import deepcopy
from unittest.mock import patch
from ftt.actors.daily_routine import daily_plan, PRESETS
from ftt.actors.npc_schedule import hours, validate, warnings
from narrative import allocate, state
from core import export, walk, fields, U, World
from interiors import new_cell
import test_npc_design
import test_npc_creation_wizard

class DailyPlan(unittest.TestCase):
    def test_presets_and_overnight(self):
        for p in PRESETS:
            rows=daily_plan(p,['interior',0,0],['exterior',0,0,0],['spawn'],services=True)
            self.assertEqual(set().union(*(hours(r) for r in rows)),set(range(168)))
            self.assertEqual(sum(len(hours(r)) for r in rows),168)
            self.assertTrue(all(r['id'] is None for r in rows))
            self.assertTrue(all(r['radius']==0 for r in rows if r['target']!=['spawn']))
        rows=daily_plan(PRESETS[0],['spawn'],['spawn'],['spawn'],sleep_start=8,wake=16,work_start=22,work_end=6)
        work=next(r for r in rows if r['type']=='Work (sandbox)');self.assertEqual((work['hour'],work['duration']),(22,8))
        self.assertEqual(sum(len(hours(r)) for r in rows),168)
        with self.assertRaisesRegex(ValueError,'overlap'):daily_plan(PRESETS[0],['spawn'],['spawn'],['spawn'],work_start=23,work_end=4)
        with self.assertRaisesRegex(ValueError,'different'):daily_plan(PRESETS[0],['spawn'],['spawn'],['spawn'],work_start=8,work_end=8)
    def test_service_hours_and_destinations(self):
        home=['interior',0,0];work=['exterior',0,0,0];leisure=['original',0x103]
        rows=daily_plan(PRESETS[0],home,work,leisure,services=True)
        for r in rows:
            self.assertEqual(r['services'],r['type']=='Work (sandbox)')
            self.assertEqual(r['target'],{'Sleep':home,'Sandbox':home,'Work (sandbox)':work,'Wander':leisure}[r['type']])
        rows[0]['target'].append(3);self.assertEqual(home,['interior',0,0])

class DailyExport(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp
    def test_native_export_and_navigation_coverage(self):
        self.w.interiors.append(new_cell(self.w,'Home'))
        rows=daily_plan(PRESETS[0],['interior',0,0],['exterior',0,0,0],['original',0x103],services=True)
        for r in rows:r['id']=allocate(self.w.narrative)
        self.d['schedule']=rows
        validate(self.d,self.w,self.w.narrative)
        before=deepcopy(vars(self.w));out=self.root/'Daily.esp';report=export(self.w,self.m,out)
        self.assertEqual(vars(self.w),before);records=list(walk(out.read_bytes()));packs={r.id:r.fields() for r in records if r.typ=='PACK'}
        npc=next(r for r in records if r.typ=='NPC_');ids=[U('<I',b)[0] for k,b in fields(npc.data()) if k=='PKID'];self.assertEqual(ids,[0x1000000|int(r['id']) for r in rows])
        for r,i in zip(rows,ids):
            self.assertEqual(U('<bbbbI',packs[i]['PSDT'])[-2:],(r['hour'],r['duration']))
            self.assertEqual(U('<IIi',packs[i]['PLDT'])[1],{'interior':0x1004000,'exterior':0x1001000,'original':0x103}[r['target'][0]])
        self.assertEqual(report['automatic_navigation']['exterior_cells'],1)
        self.assertTrue(any(r.typ=='NAVM' for r in records));self.assertFalse(any('overlaps' in x for x in report['npc_schedule_warnings']))
        self.w.save(self.root/'Daily.json');self.assertEqual(World.load(self.root/'Daily.json').narrative,self.w.narrative)

class DailyUI(unittest.TestCase):
    setUp=test_npc_creation_wizard.CreationJourney.setUp
    app=test_npc_creation_wizard.CreationJourney.app
    def test_guided_draft_preview_save_and_cancel(self):
        from workflow_wizards import open_task
        a=self.app();a.locations.create_interior('Home');a.locations.create_interior('Workshop');w=open_task(a,'npc');w.vars['name'].set('Worker');w.guide_show(3);a.update()
        life=w.open_life('routine');p=life.plan_routine();a.update();self.assertTrue(p.apply_button.winfo_viewable());self.assertEqual(len(p.tree.get_children()),5)
        p.vars['home'].set(next(k for k,v in p.loc.items() if v==['interior',0,0]));p.vars['work'].set(next(k for k,v in p.loc.items() if v==['interior',0,1]));p.vars['start'].set('23:00');p.preview();self.assertTrue(p.apply_button.instate(['disabled']))
        p.vars['start'].set('08:00');p.preview();self.assertFalse(p.apply_button.instate(['disabled']));p.destroy();a.update();self.assertEqual(life.grab_current(),life);self.assertEqual(w.schedule_panel.rows,[])
        p=life.plan_routine();p.vars['home'].set(next(k for k,v in p.loc.items() if v==['interior',0,0]));p.vars['work'].set(next(k for k,v in p.loc.items() if v==['interior',0,1]));p.apply();a.update();self.assertTrue(w.schedule_panel.rows);self.assertFalse(state(a.world)['npcs']);self.assertFalse(life.winfo_exists());self.assertFalse(self.errors,self.errors)
        p=w.schedule_panel.plan_routine();a.update();self.assertTrue(p.apply_button.winfo_viewable());before=deepcopy(w.schedule_panel.rows)
        with patch('ftt.actors.daily_routine_ui.messagebox.askyesno',return_value=False):p.apply()
        self.assertEqual(w.schedule_panel.rows,before);p.destroy();w.guide_show(6);w.save();a.update();d=next(iter(state(a.world)['npcs'].values()));self.assertEqual(len(d['schedule']),5);self.assertTrue(all(r['id'] for r in d['schedule']));self.assertFalse(self.errors,self.errors)
