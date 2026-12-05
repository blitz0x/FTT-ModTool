import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from core import World,export,walk
from ftt.projects.project_start import blank_world
from ftt.projects.project_transfer import copy_items
from interiors import new_cell
from test_door_network import door
from multiworld import worlds
from narrative import state,allocate
import test_npc_design as npc_fixture
import test_location_workspace as location_fixture
from ftt.projects.saved_projects import discover,register
from preferences import update_settings

class Transfer(unittest.TestCase):
    setUp=npc_fixture.NPCDesignTests.setUp
    def test_location_and_npc(self):
        from ftt.travel.door_network import connect
        from ftt.actors.npc_companion import configure,defaults
        source=self.w;source.texture=0x100;source.paint={'15':{'256':120}};source.objects=[door(0,2000,2000)]
        c=new_cell(source,'Home');c['objects']=[door(0,4000,4000)];source.interiors.append(c);connect(source,self.m,(-1,0),(0,0));self.d['placement']=dict(world=0,cell=0,x=4100,y=4100,z=8,angle=0)
        configure(self.d,state(source),defaults());source.validate();target=blank_world('Receiving');target.narrative=deepcopy(state(source));target.narrative['npcs'].clear();target.validate()
        before=deepcopy(source.__dict__);new,notes=copy_items(source,target,[('location',0,-1),('location',0,0),('npc',self.key)],self.m)
        self.assertEqual(source.__dict__,before);self.assertEqual(target.interiors,[]);self.assertEqual(new.world_slot,0);self.assertEqual(worlds(new)[1].paint,source.paint);self.assertEqual(len(worlds(new)[1].door_links),1)
        d=next(iter(new.narrative['npcs'].values()));self.assertEqual((d['placement']['world'],d['placement']['cell']),(1,0));self.assertNotEqual(d['companion']['quest'],self.d['companion']['quest']);self.assertNotEqual(d['edid'],self.d['edid']);p=self.root/'Copy.ftt';new.save(p);self.assertEqual(World.load(p).__dict__,new.__dict__);export(new,self.m,self.root/'Copy.esp');recs=list(walk((self.root/'Copy.esp').read_bytes()));self.assertTrue(any(r.typ=='NPC_' for r in recs))
    def test_unplaced_and_missing_asset(self):
        target=blank_world('Target');c=new_cell(self.w,'Room');self.w.interiors.append(c);self.d['placement']=dict(world=0,cell=0,x=4100,y=4100,z=8,angle=0)
        new,notes=copy_items(self.w,target,[('npc',self.key)],self.m);self.assertIsNone(next(iter(state(new)['npcs'].values()))['placement']);self.assertTrue(notes)
        c['objects']=[dict(door(0,4000,4000),base=0x01800001)];before=deepcopy(target.__dict__)
        with self.assertRaisesRegex(ValueError,'project-created'):copy_items(self.w,target,[('location',0,0)],self.m)
        self.assertEqual(target.__dict__,before)
    def test_dialogue_and_voice(self):
        import io,wave,base64
        s=state(self.w);q=allocate(s);t=allocate(s);b=io.BytesIO()
        with wave.open(b,'wb') as wav:wav.setparams((1,2,44100,0,'NONE','not compressed'));wav.writeframes(b'\0\0'*2205)
        s['quests'][q]=dict(name='Conversation',edid='Conversation',priority=30,start=True,stages=[],objectives=[],topics={t:dict(name='Hi',edid='Hello',speaker=self.key,response='Hi there.',stage=None,goodbye=False,once=False,voice_audio=dict(response='Hi there.',speaker=self.key,wav=base64.b64encode(b.getvalue()).decode()))})
        dest=blank_world('Dest');ds=state(dest);allocate(ds);dest.narrative=ds
        new,_=copy_items(self.w,dest,[('npc',self.key)],self.m);nk=next(iter(state(new)['npcs']));topic=next(iter(next(iter(state(new)['quests'].values()))['topics'].values()));self.assertNotEqual(nk,self.key);self.assertEqual(topic['voice_audio']['speaker'],nk);self.assertEqual(topic['voice_audio']['wav'],s['quests'][q]['topics'][t]['voice_audio']['wav'])
    def test_library_preferences(self):
        prefs=self.root/'settings.json';folder=self.root/'Projects';folder.mkdir();a=folder/'a.ftt';b=self.root/'b.ftt';self.w.save(a);self.w.save(b);update_settings(prefs,project_saves_folder=str(folder));register(prefs,b,group='Adventures',favorite=True)
        rows=discover(prefs);self.assertEqual([r['path'] for r in rows],[b,a]);self.assertEqual(rows[0]['group'],'Adventures');self.assertTrue(rows[0]['favorite'])

class LibraryUI(unittest.TestCase):
    setUp=location_fixture.IntegratedLocations.setUp
    def test_copy_and_undo(self):
        from ftt.projects.saved_projects_ui import open_library
        a=self.a;prefs=a.preferences_path;source=prefs.parent/'Source.ftt';a.world.save(source);register(prefs,source);a.project=prefs.parent/'Receiving.ftt';a.world=blank_world('Receiving');a.world.save(a.project);a.sync();a.update();win=open_library(a);a.update()
        iid=next(i for i,r in win.rows.items() if r['path']==source);win.tree.selection_set(iid);win.select_project();win.load_contents();row=next(i for i,k in win.content_rows.items() if k==('location',0,0));win.content.selection_set(row);win.update_buttons();self.assertFalse(win.copy_btn.instate(['disabled']));before=source.read_bytes()
        with patch('ftt.projects.saved_projects_ui.messagebox.askyesno',return_value=True),patch('ftt.projects.saved_projects_ui.messagebox.showinfo'),patch('ftt.projects.saved_projects_ui.messagebox.showerror',side_effect=AssertionError):win.copy_selected()
        a.update();self.assertEqual(len(a.world.interiors),1);self.assertEqual(source.read_bytes(),before);a.undo_action();self.assertEqual(a.world.interiors,[]);a.redo_action();self.assertEqual(len(a.world.interiors),1);self.assertFalse(self.errors);win.destroy()

class AssemblyTransfer(unittest.TestCase):
    setUp=npc_fixture.NPCDesignTests.setUp
    def test_connected_and_resident_scope(self):
        from ftt.projects.project_transfer import transfer_scope,transfer_review
        from ftt.travel.door_network import connect
        source=self.w;source.objects=[door(0,2000,2000)];c=new_cell(source,'Home');c['objects']=[door(0,4000,4000)];source.interiors.append(c)
        connect(source,self.m,(-1,0),(0,0));self.d['placement']=dict(world=0,cell=0,x=4100,y=4100,z=8,angle=0)
        target=blank_world('Receiving');before=deepcopy(source.__dict__);dest_before=deepcopy(target.__dict__)
        chosen=[('location',0,-1)];self.assertEqual(transfer_scope(source,chosen)[0],chosen)
        scope,reasons=transfer_scope(source,chosen,True,True)
        self.assertEqual(set(scope),set(chosen+[('location',0,0),('npc',self.key)]));self.assertEqual(reasons[('npc',self.key)],'Resident NPC')
        new,review=transfer_review(source,target,chosen,self.m,True,True)
        self.assertIn('Home — Connected location',review);self.assertIn('New NPC — Resident NPC',review);self.assertIn('Actual additions',review)
        self.assertEqual(len(worlds(new)[1].door_links),1);self.assertEqual(len(state(new)['npcs']),1)
        self.assertEqual(source.__dict__,before);self.assertEqual(target.__dict__,dest_before)
        _,review=transfer_review(source,target,chosen,self.m)
        self.assertIn('A linked destination was not copied',review)
    def test_cross_world_scope(self):
        from ftt.projects.project_transfer import transfer_scope,transfer_review
        from multiworld import add,switch,connect
        self.w.objects=[door(0,2000,2000)];source=add(self.w,'Other','OtherExterior',1,relief=0);source.objects=[door(0,2000,2000)];source=switch(source,0)
        connect(source,self.m,(0,-1,0),(1,-1,0));chosen=[('location',0,-1)]
        scope,_=transfer_scope(source,chosen,True);self.assertEqual(set(scope),{('location',0,-1),('location',1,-1)})
        new,_=transfer_review(source,blank_world('Receiving'),chosen,self.m,True);self.assertEqual(len(new.cross_links),1)

class FilteredLibraryUI(unittest.TestCase):
    setUp=location_fixture.IntegratedLocations.setUp
    def test_selection_persists_and_cancel(self):
        from ftt.projects.saved_projects_ui import open_library
        a=self.a;prefs=a.preferences_path;source=prefs.parent/'Source.ftt';a.world.save(source);register(prefs,source);a.project=prefs.parent/'Receiving.ftt';a.world=blank_world('Receiving');a.world.save(a.project);a.sync();a.update();win=open_library(a);a.update()
        iid=next(i for i,r in win.rows.items() if r['path']==source);win.tree.selection_set(iid);win.select_project();win.load_contents();row=next(i for i,k in win.content_rows.items() if k==('location',0,0));win.content.selection_set(row);win.update_buttons()
        win.content_query.set('not a matching location');a.update();self.assertEqual(win.selected_routes,{('location',0,0)});self.assertIn('1 hidden',win.selection_status.get());self.assertFalse(win.copy_btn.instate(['disabled']))
        win.content_query.set('');a.update();self.assertEqual(len(win.content.selection()),1)
        before=deepcopy(a.world.__dict__)
        with patch('ftt.projects.saved_projects_ui.messagebox.askyesno',return_value=False) as review,patch('ftt.projects.saved_projects_ui.messagebox.showerror',side_effect=AssertionError):win.copy_selected()
        self.assertIn('Actual additions',review.call_args.args[1]);self.assertEqual(a.world.__dict__,before)
        win.clear_selection();self.assertFalse(win.selected_routes);self.assertTrue(win.copy_btn.instate(['disabled']));self.assertFalse(self.errors);win.destroy()
