"""Regression coverage of draft NPC visual placement, clothing and role audio."""
import io,wave,unittest,zipfile,time
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from core import Master,World,group,record,z,export_archive,walk,U
from interiors import new_cell
from ftt.actors.npc_guided_ui import equipped_path
from ftt.narrative.dialogue_voice import attach,voice_filename
from ftt.actors.npc_role_voice import merge_recordings
from narrative import validate
import test_npc_design

class GuidedExperience(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp
    def app(self):
        from app import App
        from narrative_ui import EditDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.sync();a.select_workflow('NPCs & Quests');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e);self.errors=errors
        d=EditDialog(a.workflows.narrative_panel,'npcs',self.key,guided=True);a.update();return a,d
    def test_draft_placement(self):
        self.w.interiors.append(new_cell(self.w,'Test Room'));a,d=self.app();before=deepcopy(self.w.narrative);d.guide_show(4);a.update()
        self.assertEqual(list(d.locations.values())[:3],[None,(0,-1),(0,0)])
        p=d.visual_location((0,0),'Test Room');a.update();self.assertTrue(p.npc_mode and p.project_mode);p.mode.set('Plane');p.plane.set('48');p.tool.set('Place');p.camera.x,p.camera.y,p.camera.z=500,600,48;p.draw();x,y,_=p.camera.project(500,600,48);p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update()
        self.assertFalse(p.winfo_exists());self.assertEqual(d.locations[d.get('location')],(0,0));self.assertAlmostEqual(float(d.get('x')),500,places=2);self.assertAlmostEqual(float(d.get('y')),600,places=2);self.assertEqual(float(d.get('z')),48);self.assertEqual(self.w.narrative,before)
        p=d.visual_location((0,-1),'Outdoor');a.update();p.close();a.update();self.assertEqual(d.locations[d.get('location')],(0,0))
        p=d.visual_location((0,-1),'Outdoor');a.update();p.mode.set('Plane');p.plane.set(str(self.w.height(500,600)+16));p.tool.set('Place');p.camera.x,p.camera.y,p.camera.z=500,600,float(p.plane.get());p.draw();x,y,_=p.camera.project(500,600,float(p.plane.get()));p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update();self.assertAlmostEqual(float(d.get('z')),16,places=2);self.assertEqual(self.w.narrative,before);d.save();a.update();self.assertEqual(self.w.narrative['npcs'][self.key]['placement']['cell'],-1);self.assertFalse(self.errors,self.errors)
    def test_original_map_and_interior(self):
        a,d=self.app();m=d.pick_original_map();a.update();self.assertIn((0,0),m.cells);m.selected=(0,0);m.choose();a.update();p=next(w for w in d.winfo_children() if w.__class__.__name__=='VanillaInteriorPicker');p.mode.set('Plane');p.plane.set('20');p.tool.set('Place');p.camera.x,p.camera.y,p.camera.z=1000,1500,20;p.draw();x,y,_=p.camera.project(1000,1500,20);p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update();self.assertEqual(d.locations[d.get('location')],(-1,0x106))
        chooser=d.pick_original_interior();a.update();self.assertTrue(all(d.original_catalog[cid][2] is None for _,cid in chooser.rows));i=next(i for i,(_,cid) in enumerate(chooser.rows) if cid==0x103);chooser.tree.selection_set(str(i));chooser.choose();a.update();p=next(w for w in d.winfo_children() if w.__class__.__name__=='VanillaInteriorPicker');p.close();a.update();self.assertEqual(d.locations[d.get('location')],(-1,0x106));self.assertFalse(self.errors,self.errors)
    def test_armor_swap_and_preview_path(self):
        a,d=self.app();self.assertTrue(equipped_path(self.m.npc_armor[0x920],True).endswith('female.nif'));self.assertTrue(equipped_path(self.m.npc_armor[0x920],False).endswith('male.nif'));d.wear_armor(0x920);self.assertEqual(set(d.outfit_ids),{0x920,0x921});self.assertEqual(self.d['outfit'],[0x922,0x921]);picker=d.browse_armor();a.update();picker.q.set('Dress');a.update();self.assertTrue(picker.tree.exists(str(0x922)));picker.tree.selection_set(str(0x922));a.update();
        from meshes import Mesh
        mesh=Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)])
        with patch.object(a.mesh_library,'load',return_value=mesh) as load:
            picker.select()
            for _ in range(30):
                time.sleep(.03);a.update()
                if picker.future is None:break
            self.assertIs(picker.preview.mesh,mesh);self.assertTrue(load.call_args.args[0].endswith('female.nif'))
        picker.choose();a.update();self.assertEqual(set(d.outfit_ids),{0x922,0x921});self.assertFalse(self.errors,self.errors)
    def test_voice_and_custom_actions(self):
        from ftt.actors.npc_services import configure,defaults
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'VTYP',record('VTYP',0x911,[('EDID',z('TestVoice'))])));self.m=Master(p);self.w.interiors.append(new_cell(self.w,'Room'));self.d['placement']=dict(world=0,cell=0,x=500,y=600,z=20,angle=0)
        a,d=self.app();panel=d.services_panel;panel.enabled['barber'].set(True);stream=io.BytesIO()
        with wave.open(stream,'wb') as f:f.setparams((1,2,44100,0,'NONE',''));f.writeframes(b'\0\0'*2205)
        wav=stream.getvalue();topic=dict(response=panel.entries['barber']['response'].get(),speaker='service:barber');attach(topic,wav);panel.recordings['service:barber']=topic['voice_audio'];panel.custom_prompt.set('Can you give me advice?');panel.custom_response.set('Of course.');topic=dict(response='Of course.',speaker='custom');attach(topic,wav);panel.custom_audio['custom']=topic['voice_audio'];panel.add_custom();panel.custom_rows[0]['actions']=[dict(kind='Award XP',index=5)];d.save();a.update();self.assertFalse(d.winfo_exists());npc=self.w.narrative['npcs'][self.key];self.assertIn('role_voice',npc);q=next(iter(self.w.narrative['quests'].values()));self.assertEqual(next(iter(q['topics'].values()))['speaker'],self.key);self.assertEqual(next(iter(q['topics'].values()))['actions'],[dict(kind='Award XP',index=5)]);validate(self.w)
        out=self.root/'voice.zip';r=export_archive(self.w,self.m,out);self.assertEqual(r['voice_assets'],2)
        with zipfile.ZipFile(out) as f:
            for n in f.namelist():
                if n.endswith('.wav'):self.assertEqual(f.read(n),wav)
        npc['services']['entries']['barber']['response']='Different.';r=export_archive(self.w,self.m,out);self.assertEqual(r['voice_assets'],2);self.assertEqual(r['voice_warnings'],[]);self.assertFalse(self.errors,self.errors)

    def test_merchant_and_companion_voice_export(self):
        from ftt.actors.npc_roles import configure as merchant,MASK
        from ftt.actors.npc_companion import configure as companion,defaults
        from narrative import state
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'VTYP',record('VTYP',0x911,[('EDID',z('TestVoice'))])));self.m=Master(p);self.w.interiors.append(new_cell(self.w,'Room'));self.d['placement']=dict(world=0,cell=0,x=500,y=600,z=20,angle=0);s=state(self.w)
        stream=io.BytesIO()
        with wave.open(stream,'wb') as f:f.setparams((1,2,44100,0,'NONE',''));f.writeframes(b'\0\0'*2205)
        for role in ('merchant','companion'):
            if role=='merchant':
                merchant(self.d,s,dict(stock=[],flags=MASK,prompt='Trade?',response='Sure.'));kind='merchant';response='Sure.'
            else:
                self.d.pop('role_voice',None);merchant(self.d,s,None);companion(self.d,s,defaults());kind='companion:recruit';response=self.d['companion']['lines']['recruit'][1]
            t=dict(response=response,speaker=kind);attach(t,stream.getvalue());merge_recordings(self.d,{kind:t['voice_audio']})
            if role=='companion':self.d['companion']['lines']['recruit'][1]='Edited recruitment subtitles.'
            else:self.d['merchant']['response']='Edited trade subtitles.'
            out=self.root/(role+'.zip');r=export_archive(self.w,self.m,out);self.assertEqual(r['voice_assets'],1);self.assertEqual(r['voice_warnings'],[])
            with zipfile.ZipFile(out) as f:self.assertEqual(f.read(next(n for n in f.namelist() if n.endswith('.wav'))),stream.getvalue())
