import unittest,zipfile
from pathlib import Path
from core import World,walk,export_archive,U,string
from narrative import state,allocate
from ftt.projects.project_npc_characters import key,configure,row_for
from ftt.projects.project_characters import capture,restore
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
import test_project_characters as fixtures

class IndependentNPCs(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.ProjectCharacterTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=World(size=1);s=state(self.w);self.w.narrative=s
        self.ids=[]
        for i in range(2):
            n=allocate(s);self.ids.append(n);s['npcs'][n]=dict(base=0x202,clone=True,origin='template',name='New actor '+str(i),edid='NewActor'+str(i),placement=dict(world=0,cell=-1,x=100+i*100,y=100,z=0,angle=0))
    def character(self,n):
        f=self.f;k=key(n);return configure(Character(f.idx,row_for(f.idx,self.w,k),MeshLibrary(f.root)),self.w,f.m,k)
    def test_independent_appearance_and_export(self):
        from ftt.projects.project_characters import key as ck
        for n in self.ids:
            c=self.character(n);self.assertEqual(ck(c),key(n));c.replace(next(r for r in c.resources if r.editable),self.f.raw);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[key(n)]=d
        # Renaming does not replace the saved appearance, and IDs and placement survive.
        self.w.narrative['npcs'][self.ids[0]]['name']='Renamed actor'
        p=self.f.root/'p.json';self.w.save(p);self.w=World.load(p);self.w.validate();fresh=self.character(self.ids[0]);restore(fresh,self.w.project_characters[key(self.ids[0])]);self.assertTrue(fresh.replacements)
        out=self.f.root/'project.zip';rep=export_archive(self.w,self.f.m,out)
        with zipfile.ZipFile(out) as a:recs=list(walk(a.read(rep['plugin'])))
        npcs=[r for r in recs if r.typ=='NPC_'];self.assertEqual(len(npcs),2);self.assertNotIn(0x202,[r.id for r in npcs]);self.assertEqual({string(r.fields()['FULL']) for r in npcs},{'Renamed actor','New actor 1'});eyes={U('<I',r.fields()['ENAM'])[0] for r in npcs};self.assertEqual(len(eyes),2);self.assertTrue(eyes<={r.id for r in recs if r.typ=='EYES'});self.assertEqual({U('<I',r.fields()['NAME'])[0] for r in recs if r.typ=='ACHR'},{r.id for r in npcs})
    def test_template_change_blocked_and_partial_export(self):
        c=self.character(self.ids[0]);c.replace(next(r for r in c.resources if r.editable),self.f.raw);self.w.project_characters[key(self.ids[0])]=capture(c)
        from ftt.characters.character_package import build_character_files
        with self.assertRaisesRegex(ValueError,'Full project'):build_character_files(self.w,[self.f.m.path])
        with self.assertRaisesRegex(ValueError,'full project'):c.export('ActorTest',self.f.root/'standalone.zip')
        self.w.narrative['npcs'][self.ids[0]]['base']=0x203
        with self.assertRaisesRegex(ValueError,'starting appearance'):self.w.validate()
    def test_clothing_change_preserves_appearance(self):
        from test_npc_design import NPCDesignTests
        from ftt.projects.project_npc_characters import change_design
        from records import Index
        f=NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups)
        k=key(f.key);idx=Index([f.m.path]);row=row_for(idx,f.w,k)
        c=configure(Character(idx,row,MeshLibrary(f.root)),f.w,f.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);f.d['outfit']=[0x920];f.w.project_characters[k]=change_design(d,f.d)
        f.w.validate();out=f.root/'clothes.zip';rep=export_archive(f.w,f.m,out)
        with zipfile.ZipFile(out) as a:r=next(r for r in walk(a.read(rep['plugin'])) if r.typ=='NPC_')
        from core import fields
        self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual([U('<I',b)[0] for k,b in fields(r.data()) if k=='CNTO'],[0x920])
    def test_home_browser_and_workshop(self):
        import os,time
        from unittest.mock import patch
        from app import App
        from ftt.characters.character_browser import CharacterBrowser
        from types import SimpleNamespace
        f=self.f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=f.m;a.update();e=a.workflows.explorer('Contents');a.update();k=key(self.ids[0]);iid='npc:'+k
        self.assertTrue(e.tree.exists(iid));self.assertIn('starting appearance',e.tree.item(iid,'values')[1]);ctx=SimpleNamespace(app=a,index=f.idx,root=f.root,busy=False,err=a.error)
        b=CharacterBrowser(ctx,parent=a,open_character=a.workflows.open_character);b.q.set('New actor 0');b.refresh();self.assertEqual(b.table.get_children(),(k,));win=b.open();self.assertIsNotNone(win);self.assertEqual(win.project_key,k);self.assertEqual(win.character.project_name,'New actor 0');self.assertTrue(win.export_btn.instate(['disabled']));self.assertIn('publish project',win.export_menu.entrycget(win.export_btn.index,'label'));end=time.monotonic()+8
        while win.model_future is not None and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNone(win.model_future);win.character.replace(next(r for r in win.character.resources if r.editable),f.raw);self.assertTrue(win.save_project());__import__("test_character_save").wait_save(win);e.refresh();self.assertIn('customized',e.tree.item(iid,'values')[1]);win.destroy();e.tree.selection_set(iid);a.update()
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_character()
        self.assertNotIn(k,self.w.project_characters);self.assertTrue(e.tree.exists(iid));self.assertIn('starting appearance',e.tree.item(iid,'values')[1]);self.assertIn(self.ids[0],self.w.narrative['npcs'])
