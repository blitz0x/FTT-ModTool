import unittest, ctypes as C, tkinter as tk
from unittest.mock import patch
from copy import deepcopy
from ftt.narrative.dialogue_voice import attach,raw_audio,wav_info,stale
from ftt.narrative.voice_capture import pcm_wav,Recorder,WaveHeader,WaveFormat
from ftt.narrative.sound_studio import voice_lines,replace_voice,open_studio
from narrative import state
import test_npc_creation_wizard

WAV=pcm_wav(b'\x01\x00'*4410)

class FakeRecorder:
    def __init__(self):self.closed=False;self.started=False
    def start(self):self.started=True
    def poll(self):return False
    def stop(self):return WAV
    def close(self):self.closed=True

class VoiceCaptureTests(unittest.TestCase):
    def test_pcm(self):
        self.assertAlmostEqual(wav_info(WAV),0.1);self.assertRaises(ValueError,pcm_wav,b'');self.assertRaises(ValueError,pcm_wav,b'a')
    def test_buffer_order_and_limit(self):
        r=Recorder();a=C.create_string_buffer(b'\x01\x00',2);b=C.create_string_buffer(b'\x02\x00',2)
        ha=WaveHeader(C.addressof(a),2,2,0,1,0,None,0);hb=WaveHeader(C.addressof(b),2,2,0,1,0,None,0)
        r.queue.extend([(a,ha),(b,hb)]);r.collect(False);self.assertEqual(r.pcm,b'\x01\x00\x02\x00');self.assertFalse(r.queue)
        self.assertEqual(WaveFormat.channels.offset,2);self.assertEqual(WaveFormat.bits.offset,14)
    def test_native_capture_mock(self):
        class Fn:
            def __init__(self,f):self.f=f
            def __call__(self,*a):return self.f(*a)
        class Device:
            def __init__(self):
                self.headers=[];self.closed=False;self.unprepared=0
                for name,fn in [('waveInOpen',self.open),('waveInPrepareHeader',lambda *a:0),('waveInAddBuffer',self.add),('waveInStart',lambda *a:0),('waveInReset',self.reset),('waveInUnprepareHeader',self.unprepare),('waveInClose',self.close),('waveInGetErrorTextW',lambda *a:0)]:setattr(self,name,Fn(fn))
            def open(self,p,device,f,*a):
                fmt=C.cast(f,C.POINTER(WaveFormat)).contents;assert (fmt.channels,fmt.rate,fmt.bits)==(1,44100,16);C.cast(p,C.POINTER(C.c_void_p))[0]=123;return 0
            def add(self,h,p,n):
                header=C.cast(p,C.POINTER(WaveHeader)).contents;header.flags=0;header.recorded=0;self.headers.append(header);return 0
            def reset(self,*a):
                for h in self.headers:h.flags=1
                return 0
            def unprepare(self,*a):self.unprepared+=1;return 0
            def close(self,*a):self.closed=True;return 0
        d=Device()
        with patch('ftt.narrative.voice_capture.sys.platform','win32'),patch('ftt.narrative.voice_capture.C.WinDLL',return_value=d,create=True):
            r=Recorder().start();self.assertIs(Recorder.active,r);h=d.headers[0];C.memmove(h.data,b'\x01\x00'*10,20);h.recorded=20;h.flags=1;r.poll();self.assertEqual(len(r.pcm),20);h=d.headers[1];C.memmove(h.data,b'\x02\x00'*5,10);h.recorded=10;raw=r.stop();self.assertAlmostEqual(wav_info(raw),15/44100);self.assertIsNone(Recorder.active);self.assertEqual(d.unprepared,12);self.assertTrue(d.closed)

class SoundStudioTests(unittest.TestCase):
    setUp=test_npc_creation_wizard.CreationJourney.setUp
    app=test_npc_creation_wizard.CreationJourney.app
    def new_wizard(self):
        from workflow_wizards import open_task
        a=self.app();w=open_task(a,'npc');w.vars['name'].set('Speaker');w.guide_show(4);a.update();return a,w
    def test_inline_voice_and_studio(self):
        a,w=self.new_wizard();p=w.services_panel;p.custom_prompt.set('Hello?');p.custom_response.set('Welcome.');c=p.custom_controls;c.factory=FakeRecorder
        c.toggle();self.assertIsNotNone(c.recorder);w.next_page();self.assertEqual(w.guide_page,4);self.assertIn('Stop',w.guide_error.get());r=c.recorder;c.toggle();self.assertTrue(r.closed);self.assertEqual(raw_audio(c.topic()),WAV);w.next_page();a.update();self.assertEqual(w.guide_page,5);self.assertEqual(len(p.custom_rows),1);self.assertFalse(p.custom_audio);w.next_page();self.assertIn('Voice recordings: 1',w.summary.get());w.save();a.update();self.assertFalse(w.winfo_exists())
        rows=voice_lines(state(a.world));self.assertEqual(len(rows),1);self.assertEqual(rows[0].character,'Speaker');self.assertEqual(raw_audio(rows[0].topic),WAV)
        a.shell.workspace_buttons['Sound Studio'].invoke();a.update();studio=a.sound_studio;self.assertIs(studio,open_studio(a));studio.query.set('welcome');self.assertEqual(len(studio.rows),1);studio.tree.selection_set(next(iter(studio.rows)));studio.selection();self.assertTrue(studio.listen_button.instate(['!disabled']))
        d=studio.edit();a.update();self.assertTrue(d.winfo_exists());d.remove();d.save();a.update();self.assertEqual(voice_lines(state(a.world))[0].status,'No voice');self.assertIsNone(a.grab_current());a.undo_action();a.update();self.assertEqual(raw_audio(voice_lines(state(a.world))[0].topic),WAV);self.assertTrue(a.save());from core import World
        self.assertEqual(raw_audio(voice_lines(state(World.load(a.project)))[0].topic),WAV);self.assertFalse(self.errors,self.errors)
    def test_cancel_and_stale_recording(self):
        a,w=self.new_wizard();p=w.services_panel;p.custom_prompt.set('Hello?');p.custom_response.set('First take.');c=p.custom_controls;c.factory=FakeRecorder;c.toggle();r=c.recorder;p.custom_response.set('Changed text.');c.toggle();self.assertTrue(stale(c.topic()));self.assertIn("recorded",c.status.get());self.assertEqual(raw_audio(c.topic()),WAV);self.assertTrue(r.closed);c.toggle();r=c.recorder;w.destroy();a.update();self.assertTrue(r.closed);self.assertFalse(state(a.world)['npcs']);self.assertFalse(self.errors,self.errors)
    def test_role_and_topic_update_guard(self):
        s=deepcopy(self.w.narrative);npc=s['npcs'][self.key];from ftt.actors.npc_roles import configure,MASK
        configure(npc,s,dict(stock=[],flags=MASK,prompt='Trade?',response='Sure.'));row=next(r for r in voice_lines(s) if r.key[0]=='role');old=deepcopy(row.topic);new=deepcopy(old);attach(new,WAV);replace_voice(s,row.key,old,new);self.assertEqual(raw_audio(next(r.topic for r in voice_lines(s) if r.key==row.key)),WAV)
        with self.assertRaisesRegex(ValueError,'changed'):replace_voice(s,row.key,old,new)
        replace_voice(s,row.key,new,old);self.assertNotIn('role_voice',npc)
