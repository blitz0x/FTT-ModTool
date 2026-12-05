import os, unittest
from unittest.mock import patch
from core import Master,record,group,z,walk,export,World,fid,fields
from narrative import state,validate
from ftt.gameplay.script_inventory import register
from ftt.gameplay.gameplay_events import wrap,detect,unwrap,KINDS
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.narrative.quest_actions import compile_topic,parse_source
from ftt.narrative.persistent_quests import compile_script
import test_narrative

class ActorTriggerTests(unittest.TestCase):
    def setUp(self):
        self.f=f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'WEAP',record('WEAP',0x998,[('EDID',z('TestWeapon'))])))
        f.m=Master(p);register(state(f.w),0x998,f.m)
    def test_player_triggers(self):
        f=self.f;s=state(f.w)
        for kind,target,amount,opcode in [(KINDS[3],'Player',1,0x1121),(KINDS[3],'Player',0,0x1121),(KINDS[4],'TestWeapon',1,0x10b6),(KINDS[5],'Player',10,0x1050)]:
            for recurring in (False,True):
                with self.subTest(kind=kind,amount=amount,recurring=recurring):
                    d,b=wrap('long Result','Set Result to 1',kind,target,amount,recurring);e=detect(d,b)
                    self.assertEqual(e.kind,kind);self.assertEqual(unwrap(d,b)[1],'Set Result to 1')
                    u,k=candidate_script(s,None,'Event','FTT_ActorTest',True,d,b);canonical,res=compile_topic(u['quests'][k]['script'],u,k)
                    self.assertFalse(res.engine_source);self.assertEqual(detect(d,canonical),e);self.assertIn(0x14,res.refs);self.assertIn(opcode.to_bytes(2,'little'),res.code)
                    if kind==KINDS[4]:self.assertIn(0x998,res.refs)
                    f.w.narrative=u;validate(f.w);p=f.root/'actor.ftt';f.w.save(p);self.assertEqual(World.load(p).narrative,u)
                    path=f.root/'actor.esp';export(f.w,f.m,path);sc=next(r for r in walk(path.read_bytes()) if r.typ=='SCPT' and r.id&0xffffff==int(k)+1)
                    self.assertEqual(sc.fields()['SCDA'],dict(compile_script(k,u))['SCDA']);self.assertIn(fid(0x14),[v for t,v in fields(sc.data()) if t=='SCRO'])
                    if kind==KINDS[4]:self.assertIn(fid(0x998),[v for t,v in fields(sc.data()) if t=='SCRO'])
    def test_bad_trigger(self):
        for k,t,n in [(KINDS[3],'Player',2),(KINDS[3],'Other',1),(KINDS[4],'TestWeapon',0),(KINDS[5],'Player',0)]:self.assertRaises(ValueError,wrap,'','',k,t,n)
    def test_npc_attachment_without_quest(self):
        from app import App
        f=self.f;state(f.w)['quests'].clear()
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=f.w;a.game_master=f.m;s=open_studio(a);s.show('Script attachments');a.update();s.actor_tree.selection_set(f.n)
        ed=s.open_actor_events();ed.tree.selection_set('OnHit');ae=ed.edit();ae.rows=parse_source('Player.AddItem Caps001 5',ae.s);ae.save();ed.save();a.update()
        self.assertFalse(state(a.world)['quests']);self.assertIn('OnHit',state(a.world)['npcs'][f.n]['events']);self.assertFalse(ed.winfo_exists())
        # fixture has no caps record; supply it for inventory dependency validation
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001'))])))
        m=Master(p);out=f.root/'npc.esp';export(a.world,m,out);rs=list(walk(out.read_bytes()));npc=next(r for r in rs if r.typ=='NPC_');sc=next(r for r in rs if r.typ=='SCPT');self.assertEqual(npc.fields()['SCRI'],fid(sc.id));self.assertFalse(any(r.typ=='QUST' for r in rs))
    def test_combat_example(self):
        from app import App
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=f.w;a.game_master=f.m;s=open_studio(a);s.new();s.combat_example();self.assertEqual(s.visual.event().kind,KINDS[3]);self.assertTrue(s.check());s.save();self.assertFalse(s.dirty());self.assertEqual(s.visual.event().kind,KINDS[3])
