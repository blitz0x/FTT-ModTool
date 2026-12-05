import os,unittest
from unittest.mock import patch
import test_core
from core import Master,record,z,group,export,walk,World
from ftt.construction.starter_layouts import LAYOUTS,candidates,plan
from workflow_wizards import open_task
from narrative import state

class Templates(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        f.m.path.write_bytes(f.m.path.read_bytes()+group(0,'FURN',record('FURN',0x200,[('EDID',z('TestBed')),('MODL',z('bed.nif'))]),record('FURN',0x201,[('EDID',z('TestChair')),('MODL',z('chair.nif'))]))+group(0,'CONT',record('CONT',0x202,[('EDID',z('TestLocker')),('MODL',z('locker.nif'))]))+group(0,'LIGH',record('LIGH',0x203,[('EDID',z('TestLight'))]))+group(0,'STAT',record('STAT',0x204,[('EDID',z('TestDesk')),('MODL',z('desk.nif'))])))
        f.m=Master(f.m.path)
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.game_master=f.m;self.a.sync();self.a.update();self.assertTrue(self.a.new_named_project('Template test',f.root))
    def room(self):
        a=self.a;g=legacy_home(a);d=g.create_new();d.blank.set(True);d.toggle_blank();d.name.set('Home');d.submit();g.refresh(force=True);return g
    def test_room_layout_save_export_undo(self):
        a=self.a;g=self.room();d=g.open_templates();self.assertTrue(d.submit());self.assertEqual(len(a.world.interiors[0]['objects']),3);self.assertTrue(a.world.draft_anchor);self.assertIn('3 placed objects',g.observed.get());self.assertTrue(a.save());w=World.load(a.project);self.assertEqual(len(w.interiors[0]['objects']),3)
        p=self.f.root/'Room.esp';export(w,a.game_master,p);rs=list(walk(p.read_bytes()));self.assertEqual(sum(r.typ=='REFR' for r in rs),4);self.assertFalse(any(r.typ in ('WRLD','LAND') for r in rs));a.undo_action();self.assertFalse(a.world.interiors[0]['objects']);a.redo_action();self.assertEqual(len(a.world.interiors[0]['objects']),3)
    def test_cancel_skip_and_no_overwrite(self):
        a=self.a;g=self.room();d=g.open_templates();d.destroy();self.assertFalse(a.world.interiors[0]['objects']);d=g.open_templates();[v.set('Skip this furnishing') for v,m in d.picks];self.assertFalse(d.submit());self.assertFalse(a.world.interiors[0]['objects']);d.rebuild();self.assertTrue(d.submit());d=g.open_templates();self.assertFalse(d.submit());self.assertEqual(len(a.world.interiors[0]['objects']),3);d.destroy()
    def test_candidate_validation(self):
        g=self.room();c=self.a.world.interiors[0];m=self.a.game_master
        self.assertEqual([e.id for e in candidates(m,LAYOUTS['Rest & storage'][0])],[0x200]);self.assertRaises(ValueError,plan,c,m,'Rest & storage',[0x101,None,None]);self.assertFalse(c['objects']);self.assertEqual(len(plan(c,m,'Small shop',[0x204,0x202,0x203])),3)
    def test_gameplay_example_from_guide(self):
        a=self.a;g=manual_guide(a,'gameplay');lib=g.open_templates();self.assertIsNotNone(lib);lib.destroy();self.assertIsNone(g.pending);lib=g.open_templates();studio=a.gameplay_studio
        from ftt.gameplay.gameplay_examples import EXAMPLES
        self.assertTrue(studio.load_example(EXAMPLES[0]));lib.destroy();self.assertIsNotNone(g.pending);self.assertFalse(state(a.world)['quests']);studio.save();g.refresh(force=True);self.assertIsNotNone(g.route);self.assertIn(g.steps[g.page].action,('save','check'))
    def test_quest_preset_and_precondition(self):
        a=self.a;g=manual_guide(a,'quest');self.assertIsNone(g.open_templates());self.assertIn('NPC',g.notice.get())
        import test_npc_design
        f=test_npc_design.NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);a.game_master=f.m;a.sync();npc=open_task(a,'npc');npc.vars['origin'].set('Generic race / gender');npc.update_npc_origin();npc.vars['gender'].set('Female');npc.update_npc_origin();npc.vars['name'].set('Contact');npc.save();a.update();g=manual_guide(a,'quest');d=g.open_templates();d.template.set('Conversation task');b=d.submit();self.assertEqual(b.get('name'),'A favor for a friend');self.assertEqual(b.get('target'),'Conversation only');self.assertFalse(state(a.world)['quests']);b.save(open_graph=False);a.update();g.refresh(force=True);self.assertIsNotNone(g.route);self.assertEqual(len(state(a.world)['quests']),1)
def legacy_home(a):return manual_guide(a,'interior')

def manual_guide(a,key):
    from workflow_wizards import TaskWizard,BY_KEY
    old=getattr(a,'task_tutorial',None)
    if old is not None and old.winfo_exists():old.destroy()
    a.task_tutorial=TaskWizard(a,BY_KEY[key]);return a.task_tutorial

if __name__=='__main__':unittest.main()

