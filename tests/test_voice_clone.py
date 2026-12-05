import json,os,sys,tempfile,time,unittest,zipfile
from copy import deepcopy
from pathlib import Path
from threading import Event
from unittest.mock import patch
from types import SimpleNamespace
from ftt.narrative import voice_clone as clone
from ftt.narrative.sound_studio import voice_lines,inherited_lines,Line
from ftt.narrative.voice_capture import pcm_wav
from ftt.narrative.dialogue_voice import raw_audio
from core import World,export_archive
import test_inherited_voice

class VoiceCloneTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup);self.root=Path(self.folder.name)
        p=patch.object(clone,'settings_path',return_value=self.root/'settings.json');p.start();self.addCleanup(p.stop)
        self.sample=self.root/'sample.wav';self.sample.write_bytes(pcm_wav(b'\x01\x00'*44100*2))
    def test_registration_copies_one_sample_and_optional_transcript(self):
        key=clone.register('New voice',self.sample);self.sample.unlink();self.assertTrue(clone.reference(key).exists());self.assertEqual(clone.library()[key],{'name':'New voice','transcript':''});clone.validate_assignment({'cloned_voice':key})
        r=Line(('topic','a','b'),'NPC','Quest',{'response':'Hello','speaker':'n'},'n');req=clone.request_for([r],key,clone.MODEL,self.root/'out');self.assertEqual(req['jobs'],[{'index':0,'text':'Hello'}]);self.assertEqual(req['transcript'],'')
        with self.assertRaises(ValueError):clone.validate_assignment({'cloned_voice':'../bad'})
    def test_batch_uses_existing_game_export_and_preserves_unsafe_originals(self):
        fixture=test_inherited_voice.InheritedVoiceTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        s=fixture.s;actor=fixture.n;s['npcs'][actor]['cloned_voice']=clone.register('Actor',self.sample,'Exact words.')
        rows=clone.eligible(voice_lines(s)+inherited_lines(s,actor,fixture.m));self.assertEqual(len(rows),2)
        before=deepcopy(s)
        for i in range(len(rows)):(self.root/(str(i)+'.wav')).write_bytes(fixture.wav)
        draft=clone.apply_generated(s,rows,self.root);self.assertEqual(s,before)
        self.assertEqual(set(draft['npcs'][actor]['inherited_voice']),{str(fixture.src)});self.assertEqual(raw_audio(voice_lines(draft)[0].topic),fixture.wav)
        fixture.w.narrative=draft;fixture.w.validate();p=fixture.root/'clone-project.json';fixture.w.save(p);w=World.load(p);self.assertEqual(w.narrative['npcs'][actor]['cloned_voice'],s['npcs'][actor]['cloned_voice']);out=fixture.root/'clone.zip';report=export_archive(w,fixture.m,out);self.assertEqual(report['voice_assets'],2)
        with zipfile.ZipFile(out) as a:self.assertEqual(len([n for n in a.namelist() if n.endswith('.lip')]),2)
        # Partial failure must never change the live project.
        (self.root/'1.wav').unlink()
        with self.assertRaises(OSError):clone.apply_generated(s,rows,self.root)
        self.assertEqual(s,before)
    def test_filter_read_only_nonverbal_and_retained_outside_filter(self):
        def row(text,editable=True,context='Original',source=None):return Line(('inherited','a','1',1),'NPC',context,{'response':text,'speaker':'a'},'a',editable=editable,source=source)
        good=row('Hello');self.assertEqual(clone.eligible([good,row(''),row('Not safe',False),row('Old',context='Saved take (outside current filter)',source=object())]),[good])
    def test_subprocess_cancellation(self):
        cancel=Event();cancel.set()
        with self.assertRaises(InterruptedError):clone.run_command([sys.executable,'-c','import time;time.sleep(30)'],cancel,lambda _:None)
    def test_worker_reuses_prompt_and_writes_individual_wavs(self):
        import numpy as np
        from ftt.narrative import clone_worker
        class Model:
            def __init__(self):self.prompt_calls=[];self.calls=[]
            def create_voice_clone_prompt(self,**kw):self.prompt_calls.append(kw);return ['prompt']
            def generate_voice_clone(self,**kw):self.calls.append(kw);return [np.ones(4410,dtype=np.float32)*.2 for _ in kw['text']],44100
        model=Model();torch=SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:True,is_bf16_supported=lambda:True,get_device_name=lambda i:'Mock GPU'),bfloat16='bf16',float32='fp32')
        sf=SimpleNamespace(write=lambda p,clip,sr,subtype:Path(p).write_bytes(pcm_wav((clip*32767).astype('<i2').tobytes())))
        modules={'qwen_tts':SimpleNamespace(Qwen3TTSModel=SimpleNamespace(from_pretrained=lambda *a,**kw:model)),'torch':torch,'soundfile':sf,'librosa':SimpleNamespace()}
        jobs=[dict(index=i,text=f'Line {i}') for i in range(5)];out=self.root/'render'
        with patch.dict(sys.modules,modules),patch.dict(os.environ),patch.object(clone_worker,'cuda_report',return_value={'ok':True,'gpu':'Mock GPU','cuda_build':'13.0'}):clone_worker.render(dict(model='local',reference=str(self.sample),transcript='',output=str(out),jobs=jobs))
        self.assertEqual(len(model.prompt_calls),1);self.assertTrue(model.prompt_calls[0]['x_vector_only_mode']);self.assertEqual([len(c['text']) for c in model.calls],[4,1]);self.assertEqual(len(list(out.glob('*.wav'))),5)

import test_sound_studio

class CloneStudioTests(unittest.TestCase):
    setUp=test_sound_studio.SoundStudioTests.setUp
    app=test_sound_studio.SoundStudioTests.app
    new_wizard=test_sound_studio.SoundStudioTests.new_wizard
    def test_assignment_and_replace_all_ignores_search_filter(self):
        from ftt.actors.npc_roles import configure,MASK
        from narrative import state
        from ftt.narrative.sound_studio import open_studio
        a,w=self.new_wizard();p=w.services_panel;p.custom_prompt.set('Hello?');p.custom_response.set('Welcome.');w.next_page();w.next_page();w.save();a.update()
        s=deepcopy(state(a.world));actor=next(iter(s['npcs']));configure(s['npcs'][actor],s,dict(stock=[],flags=MASK,prompt='Trade?',response='Sure.'));a.commit_narrative(s,a.world.project_characters,'Add merchant');a.update()
        sample=self.root/'reference.wav';sample.write_bytes(pcm_wav(b'\x01\x00'*44100*2))
        def fake_generate(snapshot,rows,key,python,model,cancel,notify,preview=False):
            self.assertEqual(len(rows),2)
            for i in range(len(rows)):(self.root/(str(i)+'.wav')).write_bytes(test_sound_studio.WAV)
            return clone.apply_generated(snapshot,rows,self.root)
        with patch.object(clone,'settings_path',return_value=self.root/'voice-settings.json'),patch.object(clone,'configuration',return_value=(sys.executable,clone.MODEL)),patch.object(clone,'installed',return_value=True),patch.object(clone,'generate',side_effect=fake_generate),patch('ftt.narrative.voice_clone_ui.messagebox.askyesno',return_value=True):
            key=clone.register('Cloned',sample);studio=open_studio(a);a.update();panel=studio.clone_panel;panel.assign(key=key);a.update();studio.query.set('welcome');a.update();self.assertEqual(len(studio.rows),1);self.assertEqual(len(studio.all_lines),2);self.assertEqual(state(a.world)['npcs'][actor]['cloned_voice'],key)
            self.assertTrue(panel.all_button.instate(['!disabled']));panel.all_button.invoke();self.assertIsNotNone(panel.job)
            deadline=time.monotonic()+3
            while panel.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(panel.job);self.assertIn('2 voice lines replaced',panel.note.get());self.assertEqual(sum('voice_audio' in r.topic for r in voice_lines(state(a.world))),2);a.undo_action();a.update();self.assertEqual(sum('voice_audio' in r.topic for r in voice_lines(state(a.world))),0);self.assertFalse(self.errors,self.errors)

if __name__=='__main__':unittest.main()
