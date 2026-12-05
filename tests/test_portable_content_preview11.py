import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from core import World,Entry,export,walk,fields,U
from ftt.construction.prefabs import capture,dependency_review,resolve
from ftt.construction.prefab_thumbnail import draw
from ftt.projects.portable_content import prepare,write_new,read,import_review
from ftt.projects.project_start import blank_world
from ftt.projects.project_transfer import copy_items
from narrative import state,allocate

class PrefabPortability(unittest.TestCase):
    def setUp(self):
        self.w=World(size=1);self.w.objects=[dict(slot=0,base=0x10000102,x=1024,y=1024,offset=0,angle=0,scale=1),dict(slot=1,base=0x10000102,x=1536,y=1024,offset=0,angle=0,scale=1)]
        self.m=SimpleNamespace(entries={0x10000102:Entry(0x10000102,'STAT','DLCWall','','','DeadMoney.esm')});self.p=capture(self.w,self.w.objects,self.m,'Room')
    def test_stable_identity_remaps_only_same_local_id(self):
        dest=SimpleNamespace(entries={0x20000102:Entry(0x20000102,'STAT','DLCWall','','','DEADMONEY.ESM'),0x10000102:Entry(0x10000102,'STAT','DLCWall','','','HonestHearts.esm')})
        self.assertEqual(resolve(self.p,dest),[0x20000102]*2);r=dependency_review(self.p,dest);self.assertEqual(len(r),1);self.assertEqual(r[0]['status'],'Remapped')
        dest.entries[0x30000102]=Entry(0x30000102,'STAT','DLCWall','','','DeadMoney.esm')
        with self.assertRaisesRegex(ValueError,'Ambiguous'):resolve(self.p,dest)
        dest.entries={0x20000103:Entry(0x20000103,'STAT','DLCWall','','','DeadMoney.esm')}
        with self.assertRaisesRegex(ValueError,'Missing or changed'):resolve(self.p,dest)
    def test_custom_assets_never_silently_bind_other_project(self):
        self.m.entries[0x10000102].source='Custom project objects'
        with self.assertRaisesRegex(ValueError,'Project library'):capture(self.w,self.w.objects,self.m,'Room')
        for o in self.p['objects']:o['source']='Custom project objects'
        with self.assertRaisesRegex(ValueError,'Project library'):resolve(self.p,self.m)
    def test_geometry_preview_with_marker_fallback(self):
        class Canvas:
            def __init__(self):self.polygons=[];self.markers=[]
            def winfo_width(self):return 250
            def winfo_height(self):return 145
            def create_polygon(self,*args,**kw):self.polygons.append(args)
            def create_rectangle(self,*args,**kw):self.markers.append(kw)
            def create_text(self,*args,**kw):pass
        c=Canvas();mesh=SimpleNamespace(vertices=[(-20,-20,0),(20,-20,0),(0,20,50)],faces=[(0,1,2)])
        self.assertEqual(draw(c,self.p,dependency_review(self.p,self.m),lambda _:mesh),(2,0));self.assertEqual(len(c.polygons),2)
        self.assertEqual(draw(c,self.p,dependency_review(self.p,None),lambda _:self.fail('missing asset must not load')),(0,2));self.assertTrue(all(m['outline']=='#ef7474' for m in c.markers))

class PortableGameplay(unittest.TestCase):
    def test_custom_record_graph_roundtrip_and_no_overwrite(self):
        from test_gameplay_records import GameplayRecords
        from ftt.gameplay.gameplay_studio import candidate_script
        from ftt.gameplay.gameplay_graph import source_digest
        from ftt.narrative.quest_actions import compile_topic
        f=GameplayRecords();f.setUp();self.addCleanup(f.doCleanups)
        f.w.narrative,k=candidate_script(f.s,None,'Records','FTTRecords',True,'long Choice','ShowMessage FTTWelcome\nPlaySound FTTSound\nAddNote FTTLog\nSet Choice to GetButtonPressed')
        f.w.narrative,other=candidate_script(f.w.narrative,None,'Unrelated','FTTUnrelated',True,'','RewardXP 10')
        q=state(f.w)['quests'][k];q['graph_layout']={'source':source_digest(compile_topic(q['script'],state(f.w),scope=k)[0]),'positions':{'start':[12,45]}}
        before=deepcopy(f.w.__dict__);candidate,review=prepare(f.w,[('quest',k)],f.f.m,'Reusable');self.assertIn('Records',review);self.assertEqual(len(state(candidate)['quests']),1);self.assertEqual(len(candidate.record_registry['patch']['edits']),3)
        path=f.f.root/'Reusable.ftt';write_new(path,candidate);raw=path.read_bytes();loaded,_=read(path);self.assertEqual(loaded.__dict__,candidate.__dict__)
        with self.assertRaisesRegex(ValueError,'Existing projects'):write_new(path,candidate)
        self.assertEqual(path.read_bytes(),raw);dest=blank_world('Target');d_before=deepcopy(dest.__dict__);result,review=import_review(loaded,dest,f.f.m)
        self.assertEqual(f.w.__dict__,before);self.assertEqual(dest.__dict__,d_before);self.assertEqual(len(state(result)['quests']),1);self.assertEqual(len(result.record_registry['patch']['edits']),3)
        key,q=next(iter(state(result)['quests'].items()));self.assertEqual(q['graph_layout']['positions'],{'start':[12,45]});self.assertEqual(q['graph_layout']['source'],source_digest(compile_topic(q['script'],state(result),scope=key)[0]))
        out=f.f.root/'Reusable.esp';export(result,f.f.m,out);rs=list(walk(out.read_bytes()));self.assertTrue(any(r.typ=='SCPT' for r in rs));self.assertEqual(len({r.id for r in rs if r.typ in f.ids}),3)
    def test_voice_provenance_and_resources(self):
        from test_project_library import Transfer
        from ftt.narrative.dialogue_voice import attach,attach_lip,stale,raw_audio,raw_lip
        import io,wave
        f=Transfer();f.setUp();self.addCleanup(f.doCleanups);s=state(f.w);q=allocate(s);t=allocate(s);b=io.BytesIO()
        with wave.open(b,'wb') as wav:wav.setparams((1,2,44100,0,'NONE','not compressed'));wav.writeframes(b'\0\0'*2205)
        topic=dict(name='Hi',edid='Hello',speaker=f.key,response='Hi there.',stage=None,goodbye=False,once=False);attach(topic,b.getvalue());attach_lip(topic,b'fake-lip-test');topic['voice_audio']['speaker']='99999'
        s['quests'][q]=dict(name='Conversation',edid='Conversation',priority=30,start=True,stages=[],objectives=[],topics={t:topic});f.w.narrative=s
        candidate,_=prepare(f.w,[('quest',q)],f.m,'Voice');path=f.root/'Voice.ftt';write_new(path,candidate);loaded,_=read(path);new,_=import_review(loaded,blank_world('Target'),f.m);copied=next(iter(next(iter(state(new)['quests'].values()))['topics'].values()))
        self.assertTrue(stale(copied));self.assertEqual(raw_audio(copied),b.getvalue());self.assertEqual(raw_lip(copied),b'fake-lip-test')
    def test_missing_dependency_does_not_touch_destination(self):
        from test_project_library import Transfer
        f=Transfer();f.setUp();self.addCleanup(f.doCleanups);f.w.objects=[dict(slot=0,base=0x123456,x=100,y=100)];dest=blank_world('Target');before=deepcopy(dest.__dict__)
        with self.assertRaisesRegex(ValueError,'unavailable'):prepare(f.w,[('location',0,-1)],f.m)
        self.assertEqual(dest.__dict__,before)

    def test_missing_script_item_rejected_before_import(self):
        from test_narrative import NarrativeTests
        from ftt.gameplay.gameplay_studio import candidate_script
        f=NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        f.w.narrative,k=candidate_script(state(f.w),None,'Bonus','FTT_Gameplay_Bonus',True,'','Player.AddItem Caps001 100')
        # Fixture intentionally has no Caps001 in the master item catalog.
        with self.assertRaisesRegex(ValueError,'Missing or changed script item Caps001'):prepare(f.w,[('quest',k)],f.m)

class PortableUI(unittest.TestCase):
    def test_gameplay_share_and_import(self):
        from test_narrative import NarrativeTests
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio,candidate_script
        from ftt.projects.saved_projects import metadata,key
        f=NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        a=App(f.root/'settings.json');self.addCleanup(a.destroy);a.game_master=f.m
        a.world=blank_world('Source');a.world.narrative,k=candidate_script(state(a.world),None,'Reusable bonus','FTT_Gameplay_Bonus',True,'short Granted','Set Granted to 1');a.project=f.root/'Source.ftt';a.world.save(a.project);a.sync();a.update();studio=open_studio(a,k);a.update();path=f.root/'Template.ftt'
        with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True),patch('ftt.gameplay.gameplay_studio.filedialog.asksaveasfilename',return_value=str(path)),patch('ftt.gameplay.gameplay_studio.messagebox.showerror',side_effect=AssertionError):studio.share_script()
        self.assertTrue(path.exists());self.assertEqual(metadata(a.preferences_path)[key(path)]['group'],'Reusable content')
        # Import a second independent copy into the same active project.
        before=deepcopy(a.world.__dict__)
        with patch('ftt.gameplay.gameplay_studio.filedialog.askopenfilename',return_value=str(path)),patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=False),patch('ftt.gameplay.gameplay_studio.messagebox.showerror',side_effect=AssertionError):studio.import_content()
        self.assertEqual(a.world.__dict__,before)
        with patch('ftt.gameplay.gameplay_studio.filedialog.askopenfilename',return_value=str(path)),patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=True),patch('ftt.gameplay.gameplay_studio.messagebox.showerror',side_effect=AssertionError):studio.import_content()
        self.assertEqual(len(state(a.world)['quests']),2);self.assertNotEqual(studio.key,k);self.assertFalse(studio.dirty());a.undo_action();self.assertEqual(len(state(a.world)['quests']),1)

    def test_project_library_save_selected(self):
        from test_location_workspace import IntegratedLocations
        from ftt.projects.saved_projects import register,metadata,key
        from ftt.projects.saved_projects_ui import open_library
        f=IntegratedLocations();f.setUp();self.addCleanup(f.doCleanups);a=f.a;source=a.preferences_path.parent/'Source.ftt';a.world.save(source);register(a.preferences_path,source);a.project=a.preferences_path.parent/'Dest.ftt';a.world=blank_world('Destination');a.world.save(a.project);a.sync();a.update();win=open_library(a);a.update()
        iid=next(i for i,r in win.rows.items() if r['path']==source);win.tree.selection_set(iid);win.select_project();win.load_contents();row=next(i for i,k in win.content_rows.items() if k==('location',0,0));win.content.selection_set(row);win.update_buttons();self.assertFalse(win.share_btn.instate(['disabled']));path=source.with_name('RoomTemplate.ftt');original=source.read_bytes();dest=deepcopy(a.world.__dict__)
        with patch('ftt.projects.saved_projects_ui.messagebox.askyesno',return_value=True),patch('ftt.projects.saved_projects_ui.filedialog.asksaveasfilename',return_value=str(path)),patch('ftt.projects.saved_projects_ui.messagebox.showinfo'),patch('ftt.projects.saved_projects_ui.messagebox.showerror',side_effect=AssertionError):win.share_selected()
        self.assertEqual(source.read_bytes(),original);self.assertEqual(a.world.__dict__,dest);self.assertEqual(len(read(path)[0].interiors),1);self.assertEqual(metadata(a.preferences_path)[key(path)]['group'],'Reusable content');self.assertFalse(f.errors);win.destroy()
