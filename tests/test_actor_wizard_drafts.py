import io,wave,unittest
from unittest.mock import patch
import test_npc_creation_wizard
from workflow_wizards import open_task
from narrative import state
from ftt.narrative.dialogue_voice import attach,raw_audio
from core import export_archive,World

class ActorDraftTests(unittest.TestCase):
    setUp=test_npc_creation_wizard.CreationJourney.setUp
    app=test_npc_creation_wizard.CreationJourney.app
    def test_companion_recovery_audio_and_export(self):
        from test_npc_inventory import InventoryTests
        from core import Master,group,record,z
        InventoryTests.prepare(self)
        path=self.m.path;path.write_bytes(path.read_bytes()+group(0,'VTYP',record('VTYP',0x911,[('EDID',z('TestVoice'))])))
        self.m=Master(path)
        a=self.app();a.locations.create_interior('Meeting room');w=open_task(a,'companion');a.update()
        w.vars['name'].set('Recovered companion');w.detailed.set(True);w.change_detail();w.guide_show(w.guide_indices.index(3));w.inventory_panel.rows=[dict(item=0x920,count=1),dict(item=0x930,count=1)];w.inventory_panel.refresh()
        w.vars['location'].set(next(k for k,v in w.locations.items() if v==(0,0)));w.vars['x'].set('123');w.roles_panel.distance.set('384');w.roles_panel.companion_lines['recruit'][1].set('Recovered speech')
        stream=io.BytesIO()
        with wave.open(stream,'wb') as f:f.setparams((1,2,44100,0,'NONE',''));f.writeframes(b'\0\0'*2205)
        wav=stream.getvalue();topic=dict(response='Recovered speech',speaker='companion:recruit');attach(topic,wav);w.roles_panel.recordings['companion:recruit']=topic['voice_audio']
        w.services_panel.custom_prompt.set('Ask something');w.services_panel.custom_response.set('Answer');topic=dict(response='Answer',speaker='custom');attach(topic,wav);w.services_panel.custom_audio['custom']=topic['voice_audio']
        self.assertTrue(w.draft_controls.save(),w.status.get());path=w.draft_controls.path;self.assertFalse(state(a.world)['npcs']);w.destroy();a.update();w=open_task(a,'companion');a.update()
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume(),w.status.get())
        self.assertEqual(w.get('name'),'Recovered companion');self.assertEqual(w.get('x'),'123');self.assertEqual(w.locations[w.get('location')],(0,0));self.assertEqual(w.roles_panel.distance.get(),'384');self.assertIn(dict(item=0x930,count=1),w.inventory_panel.rows);self.assertTrue(w.detailed.get());self.assertEqual(w.services_panel.custom_prompt.get(),'Ask something');self.assertEqual(raw_audio({'voice_audio':w.services_panel.custom_audio['custom']}),wav);self.assertEqual(raw_audio({'voice_audio':w.roles_panel.recordings['companion:recruit']}),wav)
        w.guide_show(w.guide_indices.index(10));a.update();self.assertTrue(w.save_button.winfo_viewable());w.save();a.update();self.assertFalse(path.exists());n=next(iter(state(a.world)['npcs'].values()));self.assertEqual(n['name'],'Recovered companion');self.assertEqual(n['placement']['x'],123);self.assertEqual(raw_audio({'voice_audio':n['role_voice']['companion:recruit']}),wav);self.assertTrue(a.save());loaded=World.load(a.project);out=self.root/'Recovered.zip';export_archive(loaded,self.m,out)
        import zipfile
        with zipfile.ZipFile(out) as zf:self.assertGreaterEqual(sum(zf.read(k)==wav for k in zf.namelist() if k.endswith('.wav')),2)
        self.assertFalse(self.errors,self.errors)
    def test_npc_draft_preserves_invalid_fields(self):
        a=self.app();w=open_task(a,'npc');w.vars['name'].set('');w.stats_panel.mode.set('Custom stats');w.stats_panel.vars['health'].set('unfinished');self.assertTrue(w.draft_controls.save(),w.status.get());w.destroy();a.update();w=open_task(a,'npc')
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume(),w.status.get())
        self.assertEqual(w.stats_panel.vars['health'].get(),'unfinished');self.assertEqual(w.get('name'),'');self.assertFalse(state(a.world)['npcs']);w.destroy();self.assertFalse(self.errors,self.errors)
    def test_merchant_isolation_and_recording_guard(self):
        a=self.app();w=open_task(a,'merchant');w.vars['name'].set('Shop');w.roles_panel.rows=[dict(item=0x920,count=2)];self.assertTrue(w.draft_controls.save(),w.status.get());path=w.draft_controls.path
        c=next(iter(w.roles_panel.voice_controls.values()));c.recorder=object()
        try:self.assertFalse(w.draft_controls.save());self.assertIn('Stop recording',w.status.get())
        finally:c.recorder=None
        w.destroy();a.update();w=open_task(a,'npc');self.assertNotEqual(w.draft_controls.path,path);self.assertFalse(w.draft_controls.resume_button.instate(['!disabled']));w.destroy();a.update();w=open_task(a,'merchant')
        with patch('wizard_drafts.messagebox.askyesno',return_value=True):self.assertTrue(w.draft_controls.resume(),w.status.get())
        self.assertEqual(w.roles_panel.rows,[dict(item=0x920,count=2)]);self.assertTrue(w.roles_panel.enabled.get());self.assertEqual(w.get('name'),'Shop');w.destroy()
