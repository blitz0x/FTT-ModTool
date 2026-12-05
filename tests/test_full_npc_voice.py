import unittest,zipfile,time,sys
from copy import deepcopy
from unittest.mock import patch
from core import Master,record,group,z,fid,P,U,walk,fields,World,export_archive
from narrative import state
from ftt.narrative.private_voice import name
from ftt.narrative.inherited_voice import path_for
from ftt.narrative.sound_studio import full_voice_lines,voice_lines,open_studio
from ftt.narrative import voice_clone as clone
from ftt.narrative.voice_capture import pcm_wav
import test_inherited_voice,test_sound_studio


def add_responses(m,actor_id=None):
    q,t=0x820,0x821
    def response(num,text):return [('TRDT',P('<Ii4xB3xIB3x',0,0,num,0,0)),('NAM1',z(text)),('NAM2',b'\0')]
    def info(i,parts,extra=()):return record('INFO',i,[('DATA',P('<BBH',2,0,2)),('QSTI',fid(q)),('TPIC',fid(t)),('PNAM',fid(0)),*parts,('CTDA',P('<B3xfIIIII',0,1.,427,0x978,0,0,0)),*extra])
    scripted=info(0x822,[x for i in range(1,10) for x in response(i,f'Scripted response {i}')],[('SCDA',b'1234')]+([('ANAM',fid(actor_id))] if actor_id else []))
    unrelated=info(0x823,response(1,'Other NPC only'),[('ANAM',fid(0x888))])
    path=m.path;path.write_bytes(path.read_bytes()+group(0,'QUST',record('QUST',q,[('EDID',z('SpecificQuest'))]))+group(0,'DIAL',record('DIAL',t,[('EDID',z('Topic')),('QSTI',fid(q))]),group(7,t,scripted,unrelated)))
    m=Master(path)
    for i in range(1,10):
        path=m.path.parent/(path_for(m.dialogue_infos[0x822],m,'FemaleTestVoice',i)+'.wav');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(pcm_wav(b'\1\0'*4410))
    return m

class FullNPCVoiceTests(unittest.TestCase):
    def setUp(self):
        f=test_inherited_voice.InheritedVoiceTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.root=f.root;self.s=f.s;self.n=f.n
    def generate(self,original=False):
        s=self.s;n=self.n;npc=s['npcs'][n]
        if original:npc.update(clone=False,origin='existing',placement=None)
        m=add_responses(self.f.m,0x777 if original else None)
        rows=clone.eligible(voice_lines(s)+full_voice_lines(s,n,m));self.assertGreaterEqual(len(rows),12);self.assertEqual(len([r for r in rows if r.source and r.source.id==0x822]),9);self.assertFalse(any('Other NPC only'==r.topic['response'] for r in rows))
        for i in range(len(rows)):(self.root/f'{i}.wav').write_bytes(self.f.wav)
        draft=clone.apply_generated(s,rows,self.root);self.assertNotIn('private_voice',npc);self.f.w.narrative=draft;self.f.w.validate();p=self.root/'full.json';self.f.w.save(p);w=World.load(p);pack=w.narrative['npcs'][n]['private_voice'];self.assertEqual(len(pack['takes']),len(rows)-1)
        out=self.root/'full.zip';report=export_archive(w,m,out)
        with zipfile.ZipFile(out) as a:
            by={r.id:r for r in walk(a.read(report['plugin']))};vt=next(r for r in by.values() if r.typ=='VTYP');actor=by[0x777] if original else next(r for r in by.values() if r.typ=='NPC_');self.assertEqual(actor.fields()['VTCK'],fid(vt.id));self.assertEqual(vt.fields()['EDID'],z(name(pack)));self.assertEqual(by[0x822].fields()['SCDA'],b'1234');self.assertEqual([b for t,b in fields(by[0x822].data()) if t=='NAM1'],[b for t,b in fields(m.dialogue_infos[0x822].data()) if t=='NAM1']);alias=by[U('<I',by[0x822].fields()['CTDA'],12)[0]];self.assertEqual(alias.typ,'FLST');self.assertEqual({U('<I',b)[0] for t,b in fields(alias.data()) if t=='LNAM'},{0x978,vt.id});self.assertEqual(report['voice_assets'],len(rows))
            for i in range(1,10):
                stem=path_for(m.dialogue_infos[0x822],m,name(pack),i);self.assertEqual(a.read(stem+'.wav'),self.f.wav);self.assertIn(stem+'.lip',a.namelist())
            self.assertFalse(any('/femaletestvoice/' in p for p in a.namelist()))
        return m
    def test_clone_actor_full_pack(self):self.generate()
    def test_original_actor_full_pack(self):self.generate(True)

class FullNPCVoiceUITests(unittest.TestCase):
    setUp=test_sound_studio.SoundStudioTests.setUp
    app=test_sound_studio.SoundStudioTests.app
    new_wizard=test_sound_studio.SoundStudioTests.new_wizard
    def test_one_click_many_responses(self):
        a,w=self.new_wizard();w.guide_show(6);w.save();a.update();actor=next(iter(state(a.world)['npcs']));npc=state(a.world)['npcs'][actor]
        # A realistic archive fixture with nine distinct responses, plus scripted records.
        f=test_inherited_voice.InheritedVoiceTests();f.setUp();self.addCleanup(f.doCleanups);m=add_responses(f.m);a.game_master=m
        s=deepcopy(state(a.world));s['npcs'][actor].update(base=0x777,origin='template');s['npcs'][actor].pop('race',None);s['npcs'][actor].pop('female',None);a.commit_narrative(s,a.world.project_characters,'Fixture');a.update()
        sample=self.root/'reference.wav';sample.write_bytes(pcm_wav(b'\1\0'*44100*2));calls=[]
        def fake_generate(snapshot,rows,key,python,model,cancel,notify,preview=False):
            calls.append(len(rows))
            for i in range(len(rows)):(self.root/f'{i}.wav').write_bytes(f.wav)
            return clone.apply_generated(snapshot,rows,self.root)
        with patch.object(clone,'settings_path',return_value=self.root/'voice-settings.json'),patch.object(clone,'configuration',return_value=(sys.executable,clone.MODEL)),patch.object(clone,'installed',return_value=True),patch.object(clone,'generate',side_effect=fake_generate),patch('ftt.narrative.voice_clone_ui.messagebox.askyesno',return_value=True),patch('ftt.narrative.voice_clone_ui.register_dialog',side_effect=lambda *a:clone.register('Voice',sample)):
            studio=open_studio(a);a.update();studio.query.set('no matching result');a.update();self.assertEqual(len(studio.rows),0);self.assertGreater(len(studio.all_lines),5);panel=studio.clone_panel;panel.register_button.invoke();deadline=time.monotonic()+4
            while panel.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertEqual(len(calls),1);self.assertGreater(calls[0],5);self.assertEqual(len(state(a.world)['npcs'][actor]['private_voice']['takes']),calls[0]);self.assertFalse(self.errors,self.errors)
