import io,wave,zipfile,unittest
from core import Master,World,walk,record,group,z,fid,export,export_archive,build_mod_files
from ftt.narrative.dialogue_voice import attach,voice_filename,raw_audio
from mo2_resources import asset_name
from ftt.narrative.quest_builder import build
from ftt.narrative.quest_rewards import plan
from ftt.narrative.quest_actions import compile_topic
import test_narrative

class DialogueVoiceTests(unittest.TestCase):
    def setUp(self):
        self.f=f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.s=self.w.narrative
        # Rebuild actor template with an explicit base-game voice type.
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'VTYP',record('VTYP',0x978,[('EDID',z('FemaleTestVoice'))]))+group(0,'NPC_',record('NPC_',0x777,[('EDID',z('VanillaActor')),('FULL',z('Actor')),('ACBS',b'\0'*24),('RNAM',fid(0x123)),('VTCK',fid(0x978))])))
        self.m=Master(p);self.topic=self.s['quests'][f.q]['topics'][f.t]
        stream=io.BytesIO()
        with wave.open(stream,'wb') as wav:wav.setparams((1,2,44100,0,'NONE','not compressed'));wav.writeframes(b'\0\0'*2205)
        self.wav=stream.getvalue()
    def test_import_export_preserves_recording_after_edit(self):
        attach(self.topic,self.wav);self.assertEqual(raw_audio(self.topic),self.wav);p=self.f.root/'project.json';self.w.save(p);w=World.load(p)
        with self.assertRaisesRegex(ValueError,'archive'):export(w,self.m,self.f.root/'story.esp')
        out=self.f.root/'story.zip';report=export_archive(w,self.m,out);self.assertEqual(report['voice_assets'],1)
        path=f"sound/voice/{report['plugin']}/FemaleTestVoice/{voice_filename('NVFMT_TestQuest','NVFMT_Ask',int(self.f.t)+1)}.wav".lower()
        with zipfile.ZipFile(out) as archive:self.assertEqual(archive.read(path),self.wav)
        self.assertEqual(str(asset_name(path)),path)
        w.narrative['quests'][self.f.q]['topics'][self.f.t]['response']='Changed words';report=export_archive(w,self.m,out);self.assertEqual(report['voice_assets'],1);self.assertEqual(report['voice_warnings'],[])
        with zipfile.ZipFile(out) as a:self.assertEqual(a.read(path),self.wav)
        w.narrative['quests'][self.f.q]['topics'][self.f.t].pop('voice_audio');export_archive(w,self.m,out)
        with zipfile.ZipFile(out) as a:self.assertNotIn(path,a.namelist())
    def test_filename_and_invalid_import(self):
        self.assertEqual(voice_filename('VeryLongQuestName','VeryLongTopicNameHere',0x01e00005),'VeryLongQu_VeryLongTopicNa_00E00005_1')
        self.assertEqual(voice_filename('Short','TwentyFiveCharacterTopicName',0x02e00005),'Short_TwentyFiveCharacterT_00E00005_1')
        with self.assertRaises(ValueError):attach(self.topic,b'not wav')
        with self.assertRaises(ValueError):asset_name('sound/fx/foo.wav')
    def test_completion_rewards_and_no_double_grant(self):
        s,k=build(self.w,'Pay test',self.f.n,'Speak','Help?','Yes','Done','Thanks',100,master=self.m);q=s['quests'][k];stages,overrides=plan(q,k,s);self.assertEqual(stages[100]['actions'],[dict(kind='Award XP',index=100)]);self.assertNotIn('RewardXP',compile_topic(next(iter(overrides.values())),s)[0]);self.w.narrative=s
        out=self.f.root/'quest.esp';export(self.w,self.m,out);recs=list(walk(out.read_bytes()));quest=next(r for r in recs if r.typ=='QUST' and r.id&0xffffff==int(k));self.assertEqual(quest.fields()['SCDA'],bytes.fromhex('7711070001006e64000000'))
        d=next(d for d in q['topics'].values() if d['edid'].endswith('_Offer'));d['actions'].append(dict(kind='Set stage',quest=k,index=100));stages,overrides=plan(q,k,s);self.assertFalse(stages);self.assertIn('RewardXP 100',compile_topic(next(iter(overrides.values())),s)[0])
    def test_edit_zero_reward_and_mo2_publish(self):
        from ftt.narrative.quest_rewards import payment,configure_payment
        from mo2 import Connection
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0xf,[('EDID',z('Caps001')),('FULL',z('Bottle caps'))])))
        self.m=Master(p);s,k=build(self.w,'New task',self.f.n,'Speak','Help?','Yes','Done','Thanks',master=self.m);q=s['quests'][k]
        self.assertEqual(payment(q,k),(0,0));configure_payment(q,k,150,75,s,self.m);self.assertEqual(payment(q,k),(150,75));self.w.narrative=s
        d=next(iter(q['topics'].values()));attach(d,self.wav);root=self.f.root;mods=root/'mods';mods.mkdir();profile=root/'profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n')
        c=Connection(str(exe),str(mods),str(profile));report,folder,plugin=c.publish(self.w,self.m);self.assertEqual(report['voice_assets'],1);audio=next(folder.rglob('*.wav'));self.assertEqual(audio.read_bytes(),self.wav)
        d['response']='Changed';report,_,_=c.publish(self.w,self.m);self.assertEqual(audio.read_bytes(),self.wav);self.assertEqual(report['voice_assets'],1);self.assertEqual(report['voice_warnings'],[])
        d.pop('voice_audio');report,_,_=c.publish(self.w,self.m);self.assertFalse(audio.exists());self.assertEqual(report['removed_resources'],2)
    def test_imported_lip_pair_and_cleanup(self):
        from ftt.narrative.dialogue_voice import attach_lip,raw_lip
        from mo2 import Connection
        from mo2_resources import asset_name
        raw=b'fixture opaque LIP bytes'
        with self.assertRaises(ValueError):attach_lip(self.topic,raw)
        attach(self.topic,self.wav);attach_lip(self.topic,raw);self.assertEqual(raw_lip(self.topic),raw);self.topic['response']='Edited subtitles';attach_lip(self.topic,raw)
        out=self.f.root/'voice.zip';r=export_archive(self.w,self.m,out);self.assertEqual((r['voice_assets'],r['lip_assets']),(1,1))
        with zipfile.ZipFile(out) as a:
            lip=next(n for n in a.namelist() if n.endswith('.lip'));self.assertEqual(a.read(lip),raw);self.assertEqual(str(asset_name(lip)),lip);self.assertEqual(a.read(lip[:-4]+'.wav'),self.wav)
        root=self.f.root;mods=root/'mods';mods.mkdir();profile=root/'profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');c=Connection(str(exe),str(mods),str(profile));r,folder,_=c.publish(self.w,self.m);old=next(folder.rglob('*.lip'));self.assertEqual(old.read_bytes(),raw);attach(self.topic,self.wav);self.assertNotIn('lip',self.topic['voice_audio']);c.publish(self.w,self.m);self.assertTrue(old.exists());self.assertNotEqual(old.read_bytes(),raw)
