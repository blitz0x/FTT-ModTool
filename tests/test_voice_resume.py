import json,sys,time,unittest
from threading import Event
from unittest.mock import patch
from ftt.narrative import voice_clone as clone
from ftt.narrative.sound_studio import Line
from test_voice_clone import VoiceCloneTests

class ResumeTests(unittest.TestCase):
    setUp=VoiceCloneTests.setUp
    def test_stall_ignores_log_noise(self):
        with self.assertRaises(clone.VoiceTimeout):
            clone.run_command([sys.executable,'-u','-c','import time; print("STATUS:Generating line 1");\nwhile True: print("noise"); time.sleep(.02)'],Event(),lambda _:None, startup_timeout=2,chunk_timeout=.25)
    def test_retry_and_resume_preserve_audio(self):
        key=clone.register('Test',self.sample);rows=[Line(('role','npc',str(i)),'NPC','Test',{'response':str(i),'speaker':'npc'},'npc') for i in range(3)]
        snapshot={'npcs':{'npc':{}}}; calls=[]
        def run(command,cancel,notify):
            req=json.loads(__import__('pathlib').Path(command[-1]).read_text());out=__import__('pathlib').Path(req['output']);calls.append(req)
            if len(calls)==1:
                (out/'0.wav').write_bytes(self.sample.read_bytes());raise clone.VoiceTimeout('stalled')
            if len(calls)==2:
                self.assertEqual(req['completed'],[0]);self.assertEqual(req['batch_size'],1);(out/'1.wav').write_bytes(self.sample.read_bytes());raise InterruptedError('cancelled')
            self.assertEqual(req['completed'],[0,1]);(out/'2.wav').write_bytes(self.sample.read_bytes())
        with patch.object(clone,'run_command',side_effect=run):
            with self.assertRaises(InterruptedError):clone.generate(snapshot,rows,key,sys.executable,'model',Event(),lambda _:None)
            result=clone.generate(snapshot,rows,key,sys.executable,'model',Event(),lambda _:None)
        self.assertEqual(len(result['npcs']['npc']['role_voice']),3);self.assertEqual(snapshot,{'npcs':{'npc':{}}})
        self.assertEqual(clone.completed_indices(clone.checkpoint_path(rows,key,sys.executable,'model'),3),[0,1,2]);clone.finish_checkpoint(rows,key,sys.executable,'model');self.assertFalse(clone.checkpoint_path(rows,key,sys.executable,'model').exists())
    def test_invalid_checkpoint_is_removed(self):
        (self.root/'0.wav').write_bytes(b'bad');self.assertEqual(clone.completed_indices(self.root,1),[]);self.assertFalse((self.root/'0.wav').exists())
