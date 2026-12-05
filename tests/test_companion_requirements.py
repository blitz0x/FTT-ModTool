import unittest
from copy import deepcopy
from core import World, P, U, record, group, z, fields, export, walk
from narrative import state, allocate, validate
from ftt.actors.npc_companion import defaults, configure
from ftt.actors.companion_requirements_ui import completion_choices, preset_row
import test_npc_companion
import test_companion_wizard

def check(kind,ref,op,value):return dict(kind=kind,ref=ref,op=op,value=value)

def add_quest(s):
    q=allocate(s);s['quests'][q]=dict(edid='TrustQuest',name='Earn my trust',start=True,priority=50,stages=[dict(index=10,text='Begin',flag=0),dict(index=100,text='Done',flag=1)],objectives=[],topics={});return q

class RecruitmentTests(unittest.TestCase):
    setUp=test_npc_companion.CompanionTests.setUp
    setup_role=test_npc_companion.CompanionTests.setup_role
    publish=test_npc_companion.CompanionTests.publish
    def test_native_recruitment_only(self):
        self.setup_role();s=state(self.w);q=add_quest(s);cfg=defaults();cfg['conditions']=[[check('Quest stage',q,'=',100)],[check('Skill / SPECIAL','Speech','>=',50),check('Player level',None,'>=',10)]]
        old=deepcopy(self.d['companion']);configure(self.d,s,cfg);r=self.d['companion'];self.assertEqual(r['recruit'],old['recruit']);self.assertEqual(r['quest'],old['quest']);recs=self.publish();f=lambda k:0x1000000|int(k)
        def conditions(k):return [U('<B3xfIIIII',b) for t,b in fields(recs[f(r[k])+1].data()) if t=='CTDA']
        self.assertEqual(conditions('recruit'),[(0,1.,72,f(self.key),0,0,0),(0,0.,454,0,0,0,0),(0,100.,58,f(q),0,0,0),(0x61,50.,14,43,0,2,0x14),(0x60,10.,80,0,0,2,0x14)])
        for kind in ('wait','follow','trade','dismiss'):self.assertEqual(len(conditions(kind)),3 if kind in ('wait','follow') else 2)
        p=self.root/'gated.json';self.w.save(p);self.assertEqual(World.load(p).narrative,s)
        del s['quests'][q]
        with self.assertRaisesRegex(ValueError,'Missing project quest'):validate(self.w)
        configure(self.d,s,defaults());self.assertEqual(self.d['companion']['recruit'],old['recruit']);self.assertEqual(len([b for t,b in fields(self.publish()[f(r['recruit'])+1].data()) if t=='CTDA']),2)
    def test_dlc_dependency_only_from_recruitment(self):
        from dlc import SLOTS,load_data
        self.setup_role();s=state(self.w);p=self.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+group(0,'MISC',record('MISC',0x1000999,[('EDID',z('TrustToken'))])))
        self.m=load_data(self.root);cfg=defaults();cfg['conditions']=[[check('Inventory item',SLOTS['honesthearts.esm']<<24|0x999,'>=',2)]];configure(self.d,s,cfg);recs=self.publish();r=self.d['companion'];info=recs[0x2000000|int(r['recruit'])+1];self.assertEqual(U('<B3xfIIIII',info.fields()['CTDA']),(0x60,2.,47,0x1000999,0,2,0x14));p.unlink();self.m=load_data(self.root)
        with self.assertRaisesRegex(ValueError,'Missing Inventory item'):self.publish()
    def test_presets(self):
        s=state(self.w);q=add_quest(s);self.assertEqual(list(completion_choices(s).values()),[(q,100)]);self.assertEqual(preset_row('Complete a project quest',(q,100),'',s),check('Quest stage',q,'=',100));self.assertEqual(preset_row('Minimum player level',None,5,s),check('Player level',None,'>=',5));self.assertEqual(preset_row('Maximum infamy',0x999,2,s),check('Infamy',0x999,'<=',2))
        with self.assertRaises(ValueError):preset_row('Minimum skill / SPECIAL','Speech',101,s)

class RecruitmentUITests(unittest.TestCase):
    setUp=test_companion_wizard.CompanionWizardTests.setUp
    app=test_companion_wizard.CompanionWizardTests.app
    def test_draft_and_reopen(self):
        a,p=self.app();q=add_quest(state(a.world));before=deepcopy(a.world.narrative);d=p.new_companion();a.update();d.vars['name'].set('Gated follower');d.guide_show(d.guide_indices.index(8));panel=d.roles_panel;ed=panel.edit_recruitment();a.update();ed.preset.set('Complete a project quest');ed.change();ed.add();ed.preset.set('Minimum skill / SPECIAL');ed.change();ed.value.set('60');ed.add();ed.save();a.update();self.assertEqual(panel.recruit_conditions,[[check('Quest stage',q,'=',100)],[check('Skill / SPECIAL','Speech','>=',60)]]);self.assertEqual(a.world.narrative,before)
        ed=panel.edit_recruitment();ed.clear();ed.close();a.update();self.assertEqual(len(panel.recruit_conditions),2);d.guide_show(d.guide_indices.index(10));a.update();self.assertIn('Earn my trust',d.summary.get());d.save();a.update();key=next(k for k,n in a.world.narrative['npcs'].items() if n['name']=='Gated follower');p.trees['npcs'].selection_set(key);a.update();d=p.edit_companion();a.update();self.assertEqual(len(d.roles_panel.recruit_conditions),2);d.toggle_guide();ed=d.roles_panel.edit_recruitment();ed.clear();ed.save();d.save();a.update();self.assertNotIn('conditions',a.world.narrative['npcs'][key]['companion']);a.undo_action();a.update();self.assertEqual(len(a.world.narrative['npcs'][key]['companion']['conditions']),2)
