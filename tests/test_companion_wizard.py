import os,unittest
from unittest.mock import patch
from copy import deepcopy
from core import World,walk,export,U,fields,fid
from test_npc_design import NPCDesignTests
from ftt.actors.companion_wizard_ui import page_order

class CompanionWizardTests(unittest.TestCase):
    def setUp(self):
        f=NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def app(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.f.w;a.game_master=self.f.m;a.select_workflow(NARRATIVE);a.update();return a,a.workflows.narrative_panel
    def test_page_order(self):
        self.assertEqual(page_order(),(0,1,3,6,8,2,10))
        self.assertEqual(page_order(True),(0,1,3,6,4,5,8,9,7,2,10))
        self.assertNotIn(1,page_order(True,True))
    def test_create_edit_export(self):
        a,p=self.app();old=deepcopy(a.world.narrative);d=p.new_companion();a.update()
        self.assertEqual(d.current_origin(),'generic');self.assertTrue(d.roles_panel.companion_enabled.get());self.assertEqual(set(d.origin_labels.values()),{'template','generic'});self.assertTrue(d.behavior_panel.custom());self.assertTrue(d.save_button.instate(['disabled']))
        d.vars['name'].set('Companion test');d.detailed.set(True);d.change_detail();d.guide_show(d.guide_indices.index(8));d.roles_panel.distance.set('384');prompt=d.roles_panel.companion_lines['recruit'][0].get();d.tone.set('Gruff');d.apply_tone();self.assertEqual(d.roles_panel.companion_lines['recruit'][0].get(),prompt);self.assertEqual(d.roles_panel.companion_lines['wait'][1].get(),"Don't take all day.");d.roles_panel.companion_lines['recruit'][1].set('Let us go.');d.guide_show(d.guide_indices.index(2));d.vars['location'].set(next(k for k,v in d.locations.items() if v==(0,-1)));d.guide_show(d.guide_indices.index(10));a.update();self.assertIn('384',d.summary.get());self.assertEqual(old,a.world.narrative);d.save_button.invoke();a.update()
        key=next(k for k,v in a.world.narrative['npcs'].items() if v['name']=='Companion test');n=a.world.narrative['npcs'][key];self.assertTrue(n['clone']);self.assertEqual(n['companion']['distance'],384);self.assertEqual(n['companion']['lines']['recruit'][1],'Let us go.');self.assertEqual(n['behavior']['aggression'],0)
        ids=deepcopy(n['companion']);p.trees['npcs'].selection_set(key);a.update();d=p.edit_companion();a.update();self.assertEqual(d.roles_panel.distance.get(),'384');d.toggle_guide();d.roles_panel.distance.set('512');d.save();a.update();n=a.world.narrative['npcs'][key];self.assertEqual(n['companion']['recruit'],ids['recruit']);self.assertEqual(n['companion']['distance'],512)
        project=self.f.root/'companion.json';a.world.save(project);w=World.load(project);self.assertEqual(w.narrative,a.world.narrative);out=self.f.root/'companion.esp';export(w,self.f.m,out);rs={r.id:r for r in walk(out.read_bytes())};form=lambda k:0x1000000|int(k);self.assertEqual(U('<iiif',rs[form(ids['follow_package'])].fields()['PTDT'])[2],512);self.assertEqual(rs[form(ids['recruit'])+1].fields()['ANAM'],fid(form(key)))
        a.undo_action();a.update();self.assertEqual(a.world.narrative['npcs'][key]['companion']['distance'],384)
    def test_custom_inventory_and_cancel(self):
        a,p=self.app();old=deepcopy(a.world.narrative);d=p.new_companion();d.vars['name'].set('Cancelled');d.guide_show(d.guide_indices.index(3));d.inventory_panel.mode.set('Custom inventory');d.inventory_panel.change_mode();a.update();self.assertNotIn(1,d.guide_indices);self.assertEqual(d.npc_tabs.select(),d.guided_tabs[3]);d.detailed.set(True);d.change_detail();self.assertEqual(d.npc_tabs.select(),d.guided_tabs[3]);d.toggle_guide();d.toggle_guide();self.assertEqual(d.get('name'),'Cancelled');d.destroy();a.update();self.assertEqual(a.world.narrative,old)

    def test_first_equipment_visit_and_visible_final_commit_with_voice(self):
        import io,wave,zipfile
        from core import Master,group,record,z,export_archive
        from ftt.narrative.dialogue_voice import attach,raw_audio
        p=self.f.m.path
        p.write_bytes(p.read_bytes()+group(0,'VTYP',record('VTYP',0x911,[('EDID',z('TestVoice'))]))+group(0,'WEAP',record('WEAP',0x930,[('EDID',z('TestWeapon')),('FULL',z('Test gun'))])))
        self.f.m=Master(p)
        a,owner=self.app();d=owner.new_companion();d.geometry('800x600');a.update()
        errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        d.vars['name'].set('Recorded companion');d.guide_next.invoke();a.update()
        d.wear_armor(0x920);d.guide_next.invoke();a.update()
        panel=d.inventory_panel
        self.assertEqual(d.npc_tabs.select(),d.guided_tabs[3]);self.assertTrue(panel.custom());self.assertTrue(panel.add.winfo_viewable());self.assertFalse(panel.add.instate(['disabled']))
        self.assertIn(dict(item=0x920,count=1),panel.rows)
        panel.search.set('Test gun');panel.add.invoke();self.assertIn('Select an available item',panel.hint.get());panel.available.selection_set(str(0x930));panel.add.invoke();self.assertIn(dict(item=0x930,count=1),panel.rows);self.assertIn('Added',panel.hint.get())
        d.guide_next.invoke();a.update();d.guide_back.invoke();a.update();self.assertEqual(d.npc_tabs.select(),d.guided_tabs[3]);self.assertEqual(panel.rows.count(dict(item=0x930,count=1)),1)
        d.guide_show(d.guide_indices.index(8));stream=io.BytesIO()
        with wave.open(stream,'wb') as f:f.setparams((1,2,44100,0,'NONE',''));f.writeframes(b'\0\0'*2205)
        wav=stream.getvalue();topic=dict(response=d.roles_panel.companion_lines['recruit'][1].get(),speaker='companion:recruit');attach(topic,wav);d.roles_panel.recordings['companion:recruit']=topic['voice_audio']
        d.guide_next.invoke();a.update();d.vars['location'].set(next(k for k,v in d.locations.items() if v==(0,-1)));d.guide_next.invoke();a.update()
        self.assertEqual(d.guide_indices[d.guide_page],10);self.assertFalse(d.guide_next.winfo_viewable());self.assertTrue(d.save_button.winfo_viewable());self.assertFalse(d.save_button.instate(['disabled']));self.assertEqual(d.save_button.cget('text'),'Create companion');self.assertGreater(d.save_button.winfo_width(),50);self.assertLessEqual(d.save_button.winfo_rooty()+d.save_button.winfo_height(),d.winfo_rooty()+d.winfo_height());self.assertIn('Voice recordings: 1',d.summary.get())
        d.save_button.invoke();a.update();self.assertFalse(d.winfo_exists());n=next(n for n in a.world.narrative['npcs'].values() if n['name']=='Recorded companion');self.assertIn(dict(item=0x930,count=1),n['inventory']);self.assertEqual(raw_audio({'voice_audio':n['role_voice']['companion:recruit']}),wav)
        path=self.f.root/'recorded.json';a.world.save(path);w=World.load(path);out=self.f.root/'recorded.zip';report=export_archive(w,self.f.m,out);self.assertEqual(report['voice_assets'],1)
        with zipfile.ZipFile(out) as zf:self.assertEqual(zf.read(next(n for n in zf.namelist() if n.endswith('.wav'))),wav)
        self.assertFalse(errors,errors)
