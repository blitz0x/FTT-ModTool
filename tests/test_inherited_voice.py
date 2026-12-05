import unittest,zipfile
from copy import deepcopy
from core import Master,record,group,z,fid,P,U,walk,fields,export_archive,World
from narrative import allocate
from ftt.narrative.inherited_voice import catalogue, set_take,path_for
from ftt.narrative.dialogue_voice import attach
from ftt.narrative.voice_capture import pcm_wav
from ftt.narrative.sound_studio import inherited_lines,voice_lines,replace_voice
import test_dialogue_voice

class InheritedVoiceTests(unittest.TestCase):
    def setUp(self):
        f=test_dialogue_voice.DialogueVoiceTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.s=f.s;self.w=f.w;self.n=f.f.n;self.wav=f.wav;self.root=f.f.root
        q=0x810;t=0x811;self.src=0x812
        def info(i,text,ctda,extra=()):
            return record('INFO',i,[('DATA',P('<BBH',2,0,2)),('QSTI',fid(q)),('TPIC',fid(t)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',z(text)),('NAM2',b'\0'),('CTDA',ctda),*extra])
        p=f.m.path;p.write_bytes(p.read_bytes()+group(0,'QUST',record('QUST',q,[('EDID',z('Generic'))]))+group(0,'DIAL',record('DIAL',t,[('EDID',z('Attack')) ,('QSTI',fid(q))]),group(7,t,info(self.src,'Take that!',P('<B3xfIIIII',0,1.,427,0x978,0,0,0)),info(0x813,'Other actor',P('<B3xfIIIII',0,1.,72,0x777,0,0,0)),info(0x814,'Scripted line',P('<B3xfIIIII',0,1.,427,0x978,0,0,0),[('SCDA',b'1234')]))))
        self.m=Master(p);r=self.m.dialogue_infos[self.src];self.original=path_for(r,self.m,'FemaleTestVoice',1)+'.wav';p=self.root/self.original;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(self.wav)
    def test_catalogue_and_restore(self):
        rows=inherited_lines(self.s,self.n,self.m);self.assertEqual(len(rows),2);r=next(r for r in rows if r.source.id==self.src);self.assertTrue(r.editable);self.assertEqual(r.original_path,self.original);self.assertFalse(next(r for r in rows if r.source.id==0x814).editable)
        d=deepcopy(r.topic);d['response']='New battle cry';attach(d,self.wav);set_take(self.s,self.n,r.source,r.number,r.original_text,None,d);self.assertEqual(inherited_lines(self.s,self.n,self.m)[0].topic['response'],'New battle cry')
        old=deepcopy(self.s['npcs'][self.n]['inherited_voice'][str(self.src)]);set_take(self.s,self.n,r.source,r.number,r.original_text,old,r.topic);self.assertNotIn('inherited_voice',self.s['npcs'][self.n])
    def test_scoped_publish_and_save(self):
        r=self.m.dialogue_infos[self.src];d=dict(response='New battle cry',speaker='inherited');attach(d,self.wav);set_take(self.s,self.n,r,1,'Take that!',None,d);new=self.s['npcs'][self.n]['inherited_voice'][str(self.src)]['id'];second=allocate(self.s);self.s['npcs'][second]=dict(edid='TestOther',name='Other NPC',base=0x777,clone=True,placement=None)
        p=self.root/'project.json';self.w.save(p);w=World.load(p);out=self.root/'voiced.zip';report=export_archive(w,self.m,out)
        with zipfile.ZipFile(out) as a:
            by={r.id:r for r in walk(a.read(report['plugin']))};actor=next(r.id for r in by.values() if r.typ=='NPC_' and r.id&0xffffff==int(self.n));original=by[self.src];replacement=next(r for r in by.values() if r.typ=='INFO' and r.id&0xffffff==int(new));self.assertEqual(original.fields()['NAM1'],z('Take that!'));self.assertEqual(replacement.fields()['NAM1'],z('New battle cry'));self.assertEqual(replacement.fields()['ANAM'],fid(actor));self.assertEqual(U('<B3xfIIIII',original.fields()['CTDA'])[1:4],(0.,72,actor));self.assertEqual(U('<B3xfIIIII',replacement.fields()['CTDA'])[1:4],(1.,72,actor));self.assertEqual(len([b for t,b in fields(original.data()) if t=='CTDA']),2);self.assertEqual(a.read(path_for(r,self.m,'FemaleTestVoice',1,report['plugin'],int(new))+'.wav'),self.wav);self.assertNotIn(self.original,a.namelist())
        self.assertNotIn('inherited_voice',w.narrative['npcs'][second]);self.assertEqual(report['voice_assets'],1)
    def test_authored_text_edit(self):
        r=voice_lines(self.s)[0];d=deepcopy(r.topic);d['response']='Edited text';replace_voice(self.s,r.key,r.topic,d);self.assertEqual(voice_lines(self.s)[0].topic['response'],'Edited text')
    def test_two_actors_same_original(self):
        from ftt.narrative.inherited_voice import set_take
        second=allocate(self.s);self.s['npcs'][second]=dict(edid='TestOther',name='Other NPC',base=0x777,clone=True,placement=None)
        r=self.m.dialogue_infos[self.src]
        for key,text in ((self.n,'First'),(second,'Second')):
            d=dict(response=text,speaker='inherited');attach(d,self.wav);set_take(self.s,key,r,1,'Take that!',None,d)
        out=self.root/'both.zip';report=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:
            by={r.id:r for r in walk(a.read(report['plugin']))};original=by[self.src];checks=[U('<B3xfIIIII',b) for t,b in fields(original.data()) if t=='CTDA'];self.assertEqual(len(checks),3);self.assertEqual([c[1] for c in checks],[1.,0.,0.]);self.assertEqual(len([p for p in a.namelist() if p.endswith('.wav')]),2)
    def test_nonverbal_catalogue(self):
        p=self.m.path;r=self.m.dialogue_infos[self.src];parts=[(t,z('') if t=='NAM1' else b) for t,b in fields(r.data())];r.raw=b''.join(__import__('core').sub(t,b) for t,b in parts)
        row=next(r for r in inherited_lines(self.s,self.n,self.m) if r.source.id==self.src);self.assertEqual(row.topic['response'],'');self.assertTrue(row.topic['allow_empty']);self.assertTrue(row.editable);d=deepcopy(row.topic);attach(d,self.wav);set_take(self.s,self.n,row.source,1,'',None,d);self.w.validate()
