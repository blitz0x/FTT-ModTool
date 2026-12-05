import unittest, struct
from core import Master, World, record, group, z, fid, fields, walk, export
from narrative import state
from ftt.gameplay.gameplay_examples import EXAMPLES, build
from ftt.gameplay.gameplay_studio import candidate_script
from ftt.gameplay.gameplay_events import detect
from ftt.gameplay.visual_gameplay import guard_name
from ftt.gameplay.script_references import bind
from ftt.narrative.quest_actions import compile_topic, parse_source
from ftt.gameplay.gameplay_template_options import configure
from test_nvforever_playtest import DirectTests

class AlternateStartTests(unittest.TestCase):
    def setUp(self):
        self.f=DirectTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        p=self.f.m.path
        p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001'))]))+group(0,'QUST',record('QUST',0x104c1c,[('EDID',z('VCG01'))])+record('QUST',0x102037,[('EDID',z('VCG00'))])))
        self.f.m=Master(p);self.w=self.f.w
        o=dict(slot=0,base=0x108,x=100,y=200,scale=1,angle=0,offset=0);self.w.objects.append(o);self.dest=bind(o)
    def make(self,kind):
        e=next(x for x in EXAMPLES if x.key==kind);d,b=build(configure(e,{'row0':125} if kind=='skip_tutorial' else {'row1':125}),self.dest)
        s,k=candidate_script(state(self.w),None,e.name,'FTT_Start',e.start,d,b);self.w.narrative=s
        return e,d,b,s,k
    def test_guarded_skip(self):
        e,d,b,s,k=self.make('skip_tutorial');src,res=compile_topic(s['quests'][k]['script'],s,k);ev=detect(d,src)
        self.assertTrue(e.start);self.assertFalse(ev.recurring);self.assertEqual(ev.target,'VCG01');self.assertLess(src.index('GetQuestCompleted VCG01'),src.index('Set FTT_EventLatch to 1'));self.assertLess(src.index('Set FTT_EventLatch to 1'),src.index('AddItem'));self.assertIn(0x104c1c,res.refs);self.assertIn(struct.pack('<H',0x1222),res.code)
        p=self.f.root/'Start.esp';export(self.w,self.f.m,p);rs=list(walk(p.read_bytes()));self.assertFalse(any(r.id==0x104c1c for r in rs));self.assertIn(fid(0x104c1c),[b for r in rs if r.typ=='SCPT' for t,b in fields(r.data()) if t=='SCRO']);p=self.f.root/'Start.ftt';self.w.save(p);self.assertEqual(World.load(p).narrative,s)
        with self.assertRaises(ValueError):parse_source('SetStage VCG01 100',s)
    def test_experimental_start_profile(self):
        e,d,b,s,k=self.make('new_game_start');self.assertFalse(e.start);self.assertIsNone(guard_name(d,b));src,res=compile_topic(s['quests'][k]['script'],s,k)
        self.assertIn(struct.pack('<H',0x1218),res.code);self.assertIn(struct.pack('<Hci',1,b'n',40),res.code);self.assertIn('SetSPECIALPoints 40',src)
        self.assertFalse(res.engine_source);self.assertLess(src.index('Set FTT_Granted to 7'),src.index('SetSPECIALPoints'));self.assertLess(src.index('Player.MoveTo'),src.index('SetSPECIALPoints'));self.assertLess(src.index('Player.MoveTo'),src.index('EnablePlayerControls'));self.assertIn(struct.pack('<HH',0x1060,0),res.code);self.assertEqual(src.count('EnablePlayerControls'),1);self.assertEqual(src.count('Player.AddItem'),1);self.assertIn('ElseIf (FTT_Granted == 3)',src)
        self.assertLess(src.index('StopQuest VCG00'),src.index('SetSPECIALPoints'));self.assertLess(src.index('StopQuest VCG01'),src.index('SetSPECIALPoints'));self.assertEqual(src.count('StopQuest VCG00'),2);self.assertEqual(src.count('StopQuest VCG01'),2);self.assertIn(0x102037,res.refs);self.assertIn(0x104c1c,res.refs);self.assertEqual(res.code.count(struct.pack('<HH',0x1037,5)),4)
        self.f.b.prepare();ini=self.f.home/'NVForever.ini';ini.write_text('[General]\nOther=1\nsCharGenQuest=VCG00\nsIntroMovie=FNVIntro.bik\n[Settings]\nfoo=2\n')
        _,folder,plugin=self.f.b.publish(self.w,self.f.m);txt=ini.read_text();self.assertIn('sCharGenQuest=FTT_Start',txt);self.assertIn('sIntroMovie=\n',txt);self.assertIn('Other=1',txt);self.assertIn('foo=2',txt);self.assertEqual(txt.count('sCharGenQuest='),1)
        self.f.b.publish(self.w,self.f.m);self.assertIn('sCharGenQuest=FTT_Start',ini.read_text())
        from unittest.mock import patch
        with patch('nvforever_playtest.subprocess.Popen') as spawn,patch('nvforever_playtest.idle'):
            proc,log,_=self.f.b.launch(self.w,self.f.m,'engine');trace=log.with_suffix('.script.jsonl');self.assertEqual(spawn.call_args.kwargs['env']['NVF_PLAY_SCRIPT_TRACE'],str(trace));self.assertIn(str(trace),log.read_text())
        self.f.b.disable(self.w,self.f.m);self.assertIn('sCharGenQuest=VCG00',ini.read_text());self.assertIn('sIntroMovie=FNVIntro.bik',ini.read_text());self.assertIn('foo=2',ini.read_text())
        self.f.b.publish(self.w,self.f.m);self.w.export_exclusions=['quests:'+k];self.f.b.publish(self.w,self.f.m);self.assertIn('sCharGenQuest=VCG00',ini.read_text())
    def test_legacy_project_repair(self):
        e,d,b,s,k=self.make('new_game_start')
        from ftt.narrative.persistent_quests import update_script
        from ftt.gameplay.alternate_start import repair
        caps=next(x.strip() for x in b.splitlines() if 'Player.AddItem' in x)
        move=next(x.strip() for x in b.splitlines() if 'Player.MoveTo' in x)
        for special in ('','    ShowLoveTesterMenuParams 45\n'):
            legacy='If FTT_Granted == 0\n    Set FTT_Granted to 1\n    EnablePlayerControls 1 1 1 1 1 1 1\n    '+caps+'\n    '+move+'\n'+special+'EndIf'
            update_script(s,k,d,legacy);self.w.narrative=s
            p=self.f.root/'legacy.ftt';self.w.save(p);w=World.load(p)
            src,_=compile_topic(state(w)['quests'][k]['script'],state(w),k)
            self.assertIn('SetSPECIALPoints '+('45' if special else '40'),src);self.assertIn('Caps001 125',src);self.assertIn(move,src)
            self.assertIn('ElseIf (FTT_Granted == 3)',src);self.assertIs(repair(w),w)
        update_script(s,k,d,legacy.replace('EndIf','    RewardXP 10\nEndIf'));self.assertIs(repair(self.w),self.w)
    def test_preview55_migration(self):
        e,d,b,s,k=self.make('new_game_start')
        from ftt.narrative.persistent_quests import update_script
        from ftt.gameplay.alternate_start import repair
        caps=next(x.strip() for x in b.splitlines() if 'Player.AddItem' in x)
        move=next(x.strip() for x in b.splitlines() if 'Player.MoveTo' in x)
        old='\n'.join(['If FTT_Granted == 0','Set FTT_Granted to 2','ShowLoveTesterMenuParams 43','ElseIf FTT_Granted == 2','Set FTT_Granted to 3',caps,move,'ElseIf FTT_Granted == 3','Set FTT_Granted to 4','EnablePlayerControls','EndIf'])
        update_script(s,k,d,old);self.w.narrative=s
        upgraded=repair(self.w);src,_=compile_topic(state(upgraded)['quests'][k]['script'],state(upgraded),k)
        self.assertIn('SetSPECIALPoints 43',src);self.assertIn('Caps001 125',src);self.assertIn('StopQuest VCG00',src);self.assertIs(repair(upgraded),upgraded)
        update_script(s,k,d,old.replace('EnablePlayerControls','EnablePlayerControls\n    RewardXP 5'));self.assertIs(repair(self.w),self.w)
    def test_preview56_57_migration_and_early_guard(self):
        from ftt.narrative.persistent_quests import update_script,compile_script
        from ftt.gameplay.alternate_start import repair,opening_guard
        e,d,b,s,k=self.make('new_game_start')
        caps=next(x.strip() for x in b.splitlines() if 'Player.AddItem' in x)
        move=next(x.strip() for x in b.splitlines() if 'Player.MoveTo' in x)
        old='\n'.join(['If FTT_Granted == 0','StopQuest VCG00','StopQuest VCG01','Set FTT_Granted to 5','ElseIf FTT_Granted == 5','Set FTT_Granted to 2','ShowLoveTesterMenuParams 43','ElseIf FTT_Granted == 2','Set FTT_Granted to 3',caps,move,'ElseIf FTT_Granted == 3','StopQuest VCG00','StopQuest VCG01','Set FTT_Granted to 4','EnablePlayerControls','EndIf'])
        update_script(s,k,d,old);self.w.narrative=s
        updated=repair(self.w);self.assertIsNot(updated,self.w);st=state(updated)
        src,res=compile_topic(st['quests'][k]['script'],st,k)
        self.assertIn('SetSPECIALPoints 43',src);self.assertIn(caps,src);self.assertIn(move,src)
        self.assertIs(repair(updated),updated)
        parts=compile_script(k,st);fields=dict(parts);code=fields['SCDA'];text=fields['SCTX'].decode()
        self.assertEqual(struct.unpack_from('<HH',code,0),(0x1d,0))
        op,size,event,n=struct.unpack_from('<HHHI',code,4)
        self.assertEqual((op,size,event),(0x10,6,1));early=code[14:14+n]
        guard=opening_guard(src);_,g=compile_topic({'actions':parse_source(guard,st,k)},st,k,refs=res.refs)
        self.assertEqual(early,g.code+struct.pack('<HH',0x11,0));self.assertEqual(g.refs,res.refs)
        self.assertEqual(tuple(v for t,v in parts if t=='SCRO'),res.refs)
        self.assertEqual(struct.unpack_from('<HHH',code,14+n),(0x10,6,0))
        self.assertIn('Begin MenuMode',text);self.assertEqual(text.count('SetSPECIALPoints'),1)
        self.assertNotIn('MoveTo',text.split('Begin GameMode')[0]);self.assertNotIn('SetSPECIALPoints',text.split('Begin GameMode')[0])
        update_script(s,k,d,old.replace('EnablePlayerControls','EnablePlayerControls\nRewardXP 5'));self.assertIs(repair(self.w),self.w)
    def test_preview58_migration_and_menu_phases(self):
        from ftt.gameplay.alternate_start import repair, phased_body, opening_guard
        from ftt.narrative.persistent_quests import update_script,compile_script
        e,d,b,s,k=self.make('new_game_start')
        caps=next(x.strip() for x in b.splitlines() if 'Player.AddItem' in x)
        move=next(x.strip() for x in b.splitlines() if 'Player.MoveTo' in x)
        old=phased_body('FTT_Granted',caps,move,'SetSPECIALPoints 44',legacy=True)
        update_script(s,k,d,old);self.w.narrative=s
        upgraded=repair(self.w);self.assertIsNot(upgraded,self.w);st=state(upgraded)
        src,res=compile_topic(st['quests'][k]['script'],st,k)
        commands=['Player.MoveTo','SetSPECIALPoints 44','SetTagSkills 3','ShowTraitMenu','Player.AddItem','EnablePlayerControls']
        positions=[src.index(cmd) for cmd in commands];self.assertEqual(positions,sorted(positions))
        self.assertIn(caps,src);self.assertIn(move,src)
        self.assertIn('ElseIf (FTT_Granted == 7)',src);self.assertIn('ElseIf (FTT_Granted == 8)',src)
        self.assertIn(struct.pack('<HHHci',0x121A,7,1,b'n',3),res.code)
        self.assertIn(struct.pack('<HH',0x1268,0),res.code)
        self.assertEqual(opening_guard(src),'If (FTT_Granted == 0)\nStopQuest VCG00\nStopQuest VCG01\nSet FTT_Granted to 5\nEndIf')
        text=dict(compile_script(k,st))['SCTX'].decode();self.assertNotIn('SetTagSkills',text.split('Begin GameMode')[0]);self.assertNotIn('ShowTraitMenu',text.split('Begin GameMode')[0])
        self.assertIs(repair(upgraded),upgraded)
        update_script(s,k,d,old.replace('EnablePlayerControls','EnablePlayerControls\nRewardXP 5'));self.assertIs(repair(self.w),self.w)
    def test_new_character_menu_nodes(self):
        from ftt.gameplay.visual_gameplay import identify,make_line
        for command,op,label,args in [('SetTagSkills 3',0x121A,'Choose tagged skills',['3']),('ShowTraitMenu',0x1268,'Choose character traits (including Wild Wasteland)',[])]:
            st=state(self.w);src,res=compile_topic({'actions':parse_source(command,st)},st)
            self.assertEqual(src,command);self.assertEqual(res.code[:2],struct.pack('<H',op));self.assertEqual(identify(src),(label,args));self.assertEqual(make_line(label,args),command)
        for command in ('SetTagSkills 0','SetTagSkills 14','SetTagSkills -1','ShowTraitMenu 1'):
            with self.assertRaises(ValueError):parse_source(command,state(self.w))
    def test_review_and_vigor_are_distinct(self):
        from ftt.gameplay.visual_gameplay import identify
        for cmd,opcode,label in [('SetSPECIALPoints 40',0x1218,'Review and choose SPECIAL'),('ShowLoveTesterMenuParams 40',0x1245,'Open Vigor Tester')]:
            st=state(self.w);src,res=compile_topic({'actions':parse_source(cmd,st)},st)
            self.assertEqual(src,cmd);self.assertEqual(res.code[:2],struct.pack('<H',opcode));self.assertEqual(identify(src)[0],label)
        for n in (6,71):
            with self.assertRaises(ValueError):parse_source('SetSPECIALPoints '+str(n),state(self.w))
    def test_opening_nodes(self):
        from ftt.gameplay.visual_gameplay import identify
        for target,label in [('VCG00','Stop vanilla opening sequence'),('VCG01','Stop Doc Mitchell introduction')]:
            cmd='StopQuest '+target;rows=parse_source(cmd,state(self.w));src,res=compile_topic({'actions':rows},state(self.w));self.assertEqual(src,cmd);self.assertEqual(identify(src)[0],label);self.assertEqual(res.code[:4],struct.pack('<HH',0x1037,5))
        with self.assertRaises(ValueError):parse_source('StopQuest VCG02',state(self.w))
    def test_control_command_canonicalization(self):
        from ftt.gameplay.visual_gameplay import identify
        for command in ('EnablePlayerControls','EnablePlayerControls 1 1 1 1 1 1 1'):
            rows=parse_source(command,state(self.w));src,res=compile_topic({'actions':rows},state(self.w))
            self.assertEqual(src,'EnablePlayerControls');self.assertEqual(res.code,struct.pack('<HH',0x1060,0));self.assertEqual(identify(src)[0],'Enable all player controls')
    def test_competing_start_and_regular_restore(self):
        from nvforever_install import NormalInstall
        from ftt.gameplay.alternate_start import startup_quest
        e,d,b,s,k=self.make('new_game_start');s2,k2=candidate_script(s,None,e.name,'FTT_OtherStart',False,d,b);self.w.narrative=s2
        with self.assertRaisesRegex(ValueError,'more than one'):startup_quest(self.w)
        self.w.narrative=s;home=self.f.root/'regular';home.mkdir();ini=home/'NVForever.ini';ini.write_text('[Game]\nPath='+str(self.f.b.data.parent)+'\n[General]\nsCharGenQuest=OtherStart\nsIntroMovie=Other.bik\n')
        backend=NormalInstall(home,self.f.b.data,'','');backend.publish(self.w,self.f.m);self.assertIn('sCharGenQuest=FTT_Start',ini.read_text());backend.disable(self.w,self.f.m);self.assertIn('sCharGenQuest=OtherStart',ini.read_text());self.assertIn('sIntroMovie=Other.bik',ini.read_text())
    def test_invalid_controls(self):
        with self.assertRaises(ValueError):parse_source('EnablePlayerControls 1 0 1 1 1 1 1',state(self.w))
    def test_studio_and_launcher_ui(self):
        import os
        from tkinter import ttk
        from unittest.mock import patch
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from nvforever_playtest_ui import open_playtest
        from nvforever_playtest import DirectPlaytest, test_home
        def widgets(w):
            yield w
            for c in w.winfo_children():yield from widgets(c)
        a=App(self.f.root/'settings.json')
        try:
            a.world=self.w;a.game_master=self.f.m;a.update();s=open_studio(a);a.update()
            e=next(x for x in EXAMPLES if x.key=='new_game_start')
            self.assertTrue(s.load_example(e,self.dest));self.assertFalse(s.start.get());self.assertIsNotNone(s.check());s.save()
            q=next(q for q in state(a.world)['quests'].values() if q['name']==e.name);self.assertFalse(q['start']);self.assertFalse(s.start.get())
            a.project=self.f.root/'Test.ftt';s.destroy();d=open_playtest(a);a.update()
            self.assertFalse(any(isinstance(w,ttk.Button) and w.cget('text')=='New game startup…' for w in widgets(d)))
            self.assertTrue(any(isinstance(w,ttk.Button) and w.cget('text')=='Save startup diagnostics…' for w in widgets(d)))
            self.assertTrue(any(isinstance(w,ttk.Label) and 'replaces the opening' in w.cget('text') for w in widgets(d)))
        finally:a.destroy()
