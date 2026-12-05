import unittest
from copy import deepcopy
from unittest.mock import patch
from core import record,group,z,fields,U,Master,World,walk
from ftt.actors.merchant_setup import starter_stock,merge_stock,clock_conditions,business_schedule
from ftt.actors.npc_schedule import hours
from ftt.actors.npc_roles import CATEGORIES,validate
from ftt.actors.npc_services import configure as configure_services,defaults
import test_npc_roles
import test_npc_creation_wizard

class ShopLogic(unittest.TestCase):
    def test_hours(self):
        for h,flag in [([8,18],0x60),([22,6],0x61)]:
            self.assertEqual([U('<B3xfIIIII',b)[:3] for _,b in clock_conditions(h)],[(flag,float(h[0]),18),(0x80,float(h[1]),18)])
            rows=business_schedule(h);self.assertEqual(sum(len(hours(r)) for r in rows),168);self.assertFalse(hours(rows[0])&hours(rows[1]));self.assertTrue(rows[0]['services']);self.assertFalse(rows[1]['services'])
        self.assertEqual(clock_conditions(None),[]);self.assertEqual(business_schedule(None)[0]['hour'],-1)
        for bad in ([8,8],[24,1],[True,2],[]):
            with self.assertRaises(ValueError):clock_conditions(bad)
    def test_merge(self):
        a=[dict(item=15,count=1000)];b=[dict(item=15,count=500),dict(item=0x123,count=2)];c=merge_stock(a,b)
        self.assertEqual(c,[dict(item=15,count=1000),dict(item=0x123,count=2)]);self.assertEqual(merge_stock(c,b),c);self.assertEqual(len(a),1)

class ShopExport(unittest.TestCase):
    setUp=test_npc_roles.RolesTests.setUp
    setup_role=test_npc_roles.RolesTests.setup_role
    publish=test_npc_roles.RolesTests.publish
    def test_loaded_stock_and_hours_export(self):
        self.setup_role();p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'ALCH',record('ALCH',0x999,[('EDID',z('Stimpak')),('FULL',z('Stimpak'))])));self.m=Master(p)
        rows,flags,notes=starter_stock(self.m,'Medical supplies',500);self.assertIn(dict(item=15,count=500),rows);self.assertIn(dict(item=0x999,count=20),rows);self.assertEqual(flags,CATEGORIES['Chems']|CATEGORIES['Stimpaks']);self.assertTrue(notes)
        self.d['merchant']['hours']=[22,6];configure_services(self.d,self.w.narrative,{'repair':defaults('repair'),'training':defaults('training')});recs=self.publish();m=self.d['merchant'];topics=[m['topic'],*[v['topic'] for v in self.d['services']['entries'].values()]]
        for t in topics:
            info=recs[(0x1000000|int(t))+1];ct=[U('<B3xfIIIII',b)[:3] for k,b in fields(info.data()) if k=='CTDA'];self.assertIn((0x61,22.,18),ct);self.assertIn((0x80,6.,18),ct);self.assertEqual(ct[0][2],72)
        path=self.root/'shop.json';self.w.save(path);self.assertEqual(World.load(path).narrative,self.w.narrative)
        self.d['merchant'].pop('hours');recs=self.publish()
        self.assertFalse(any(U('<B3xfIIIII',b)[2]==18 for k,b in fields(recs[(0x1000000|int(m['topic']))+1].data()) if k=='CTDA'))

class ShopUI(unittest.TestCase):
    setUp=test_npc_creation_wizard.CreationJourney.setUp
    app=test_npc_creation_wizard.CreationJourney.app
    def test_draft_and_save(self):
        from workflow_wizards import open_task
        from narrative import state
        a=self.app();w=open_task(a,'merchant');w.vars['name'].set('Trader');w.guide_show(3);a.update();p=w.roles_panel.shop_setup();a.update();self.assertTrue(p.apply_button.winfo_viewable());p.limited.set(True);p.open.set('22:00');p.close.set('22:00');self.assertTrue(p.apply_button.instate(['disabled']));p.close.set('06:00');self.assertFalse(p.apply_button.instate(['disabled']));p.services['repair'].set(True);p.destroy();self.assertIsNone(w.roles_panel.hours);self.assertFalse(w.services_panel.enabled['repair'].get());self.assertFalse(w.schedule_panel.rows)
        p=w.roles_panel.shop_setup();p.limited.set(True);p.open.set('22:00');p.close.set('06:00');p.services['repair'].set(True);p.apply();a.update();self.assertEqual(w.roles_panel.hours,[22,6]);self.assertTrue(w.services_panel.enabled['repair'].get());self.assertEqual(len(w.schedule_panel.rows),2);self.assertFalse(state(a.world)['npcs']);w.guide_show(6);w.save();a.update();d=next(iter(state(a.world)['npcs'].values()));self.assertEqual(d['merchant']['hours'],[22,6]);self.assertIn('repair',d['services']['entries']);self.assertEqual(len(d['schedule']),2);self.assertFalse(self.errors,self.errors)
