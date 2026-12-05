import unittest,zipfile
from core import Master,record,group,z,fid,P,walk,fields,export_archive
from ftt.narrative.sound_studio import full_voice_lines,voice_lines
from ftt.narrative.inherited_voice import library,path_for
from ftt.narrative.private_voice import name
from ftt.narrative import voice_clone as clone
from ftt.actors.npc_companion import configure,defaults
import test_inherited_voice


def voice_bsa(path,clips):
    folder=b'Sound\\Voice\\FalloutNV.esm\\MaleGroupEnclave\0'
    filenames=b''.join(n.encode()+b'\0' for n,_ in clips)
    pos=36+16+1+len(folder)+16*len(clips)+len(filenames);table=b'';payload=b''
    for _,raw in clips:
        table+=P('QII',0,len(raw),pos+len(payload));payload+=raw
    path.write_bytes(P('4s8I',b'BSA\0',104,36,3,1,len(clips),len(folder),len(filenames),16)+P('QII',0,len(clips),52+len(filenames))+P('B',len(folder))+folder+table+filenames+payload)

class VoiceTypeCatalogueTests(unittest.TestCase):
    def setUp(self):
        f=test_inherited_voice.InheritedVoiceTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.s=f.s;self.actor=f.n;self.root=f.root
        self.s['npcs'][self.actor]['name']='Merl';self.s['quests'].clear();npc=self.s['npcs'][self.actor];npc.pop('merchant',None);npc.pop('services',None);configure(npc,self.s,defaults())
        self.assertEqual(len(voice_lines(self.s)),5)
        q,t=0x900,0x901;self.ids=[];self.clips=[];infos=[]
        # An incompatible faction and an explicit actor mismatch must not hide
        # recordings that actually exist in the selected voice-type directory.
        names=['Hello there.','Grenade!','Get down!','Over here!','Goodbye.','Watch out!','Follow me.','Enemy spotted.','Take cover!','Stay back!','Help!','Come on!']
        for i,text in enumerate(names):
            info=0x910+i;self.ids.append(info);num=1
            parts=[('DATA',P('<BBH',2,0,2)),('TPIC',fid(t)),('TRDT',P('<Ii4xB3xIB3x',0,0,num,0,0)),('NAM1',z(text)),('CTDA',P('<B3xfIIIII',0,1.,71,0x999,0,0,0))]
            if i==0:parts.append(('ANAM',fid(0x777)))
            # No QSTI in the INFO; recover quest from the topic. Deliberately
            # use an archive prefix different from the calculated filename.
            infos.append(record('INFO',info,parts));self.clips.append((f'ActualArchivePrefix_{info:08X}_{num}.wav',f.wav))
        self.clips.append(('UnmatchedGrunt_00009999_1.wav',f.wav))
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'QUST',record('QUST',q,[('EDID',z('FactionCombat')),('CTDA',P('<B3xfIIIII',0,1.,71,0x999,0,0,0))]))+group(0,'DIAL',record('DIAL',t,[('EDID',z('GrenadeOrGreeting')),('QSTI',fid(q))]),group(7,t,*infos)))
        self.m=Master(p);self.m.npc_voice_types[0x978]='MaleGroupEnclave';seed=self.m.npc_records[0x777];self.m.npc_records[0x777]=next(walk(record('NPC_',seed.id,[*fields(seed.data()),('AIDT',bytes(20))])))
        voice_bsa(self.root/'Fallout - Voices1.bsa',self.clips)
    def test_five_companion_lines_plus_full_archive_and_exact_export(self):
        inherited=full_voice_lines(self.s,self.actor,self.m);rows=clone.eligible(voice_lines(self.s)+inherited)
        self.assertEqual(library(self.m).voice_count('MaleGroupEnclave'),13)
        actual=[r for r in rows if r.source and r.source.id in self.ids];self.assertEqual(len(actual),12)
        self.assertIn('Grenade!',[r.topic['response'] for r in actual]);self.assertIn('Hello there.',[r.topic['response'] for r in actual]);self.assertGreaterEqual(len(rows),17)
        self.assertEqual(sum(r.key[0]=='archive' for r in inherited),1)
        self.assertTrue(all(r.original_path.endswith('.wav') for r in actual));self.assertNotEqual(actual[0].original_path,path_for(actual[0].source,self.m,'MaleGroupEnclave',1)+'.wav')
        for i in range(len(rows)):(self.root/f'{i}.wav').write_bytes(self.f.wav)
        draft=clone.apply_generated(self.s,rows,self.root);self.f.w.narrative=draft;self.f.w.validate()
        out=self.root/'merl.zip';report=export_archive(self.f.w,self.m,out);pack=draft['npcs'][self.actor]['private_voice'];self.assertEqual(len(draft['npcs'][self.actor]['role_voice']),5)
        with zipfile.ZipFile(out) as a:
            for clip,_ in self.clips[:-1]:
                p=f'sound/voice/falloutnv.esm/{name(pack).lower()}/{clip.lower()}'
                self.assertEqual(a.read(p),self.f.wav);self.assertIn(p[:-4]+'.lip',a.namelist())
            self.assertFalse(any('unmatchedgrunt' in n or '/malegroupenclave/' in n for n in a.namelist()))
    def test_no_archive_reports_text_only_not_fake_complete(self):
        (self.root/'Fallout - Voices1.bsa').unlink();rows=full_voice_lines(self.s,self.actor,self.m)
        self.assertEqual(library(self.m).voice_count('MaleGroupEnclave'),0)
        self.assertFalse(any(r.source and r.source.id in self.ids for r in rows))
