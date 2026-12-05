import os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from copy import deepcopy
from ftt.gameplay.visual_gameplay import once,source_mode,make_line,identify,block_end,depth_at,add_declaration,guard_name,repeat
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from narrative import state
from ftt.narrative.persistent_quests import compile_script
from core import World

class VisualTests(unittest.TestCase):
    def test_templates(self):
        decl,body=once('','');self.assertEqual(decl,'short FTT_Granted');self.assertEqual(block_end(body.splitlines(),0),2);self.assertEqual(depth_at(body.splitlines(),2),1)
        self.assertEqual(once(decl,body),(decl,body))
        self.assertRaises(ValueError,add_declaration,decl,'long','ftt_granted')
        self.assertEqual(source_mode(source_mode(decl)),source_mode(decl))
        self.assertIn('FTT_SourceMode2',source_mode('long FTT_SourceMode'))
        for form,args in [('Give player an item',['Caps001','211']),('If variable matches',['FTT_Granted','==','0']),('If player has items',['Caps001','>=','10']),('If quest stage matches',['QuestID','==','10']),('Read player stat (NVF)',['GetActorValue','StrengthValue','Strength']),('Adjust player stat (NVF)',['ModActorValue','CarryWeight','5']),('Set quest stage',['QuestID','10']),('Complete quest objective',['QuestID','20']),('Set text variable (NVF)',['Label','FTT']),('Create integer array (NVF)',['Values','10, 20, 30']),('Read array size (NVF)',['Count','Values']),('Read text length (NVF)',['Length','Label'])]:
            with self.subTest(form=form):self.assertEqual(identify(make_line(form,args)),(form,args))
        self.assertRaises(ValueError,make_line,'Give player an item',['Caps001','1\nReturn'])
    def test_compilation(self):
        w=World(size=1);s=state(w);decl,body=once('','');lines=body.splitlines();lines.insert(2,'    '+make_line('Give player an item',['Caps001','211']));src='\n'.join(lines);u,k=candidate_script(s,None,'Visual reward','FTT_VisualReward',True,decl,src);parts=dict(compile_script(k,u));self.assertIn(b'Player.AddItem Caps001 211',parts['SCTX']);self.assertIn(b'Set FTT_Granted to 1',parts['SCTX']);self.assertNotEqual(parts['SCDA'],b'');self.assertFalse(s['quests']);
        decl=source_mode(add_declaration(decl,'float','Level'));lines.insert(2,'    '+make_line('Read player level (NVF)',['Level']));u,k=candidate_script(s,None,'Visual level','FTT_VisualLevel',True,decl,'\n'.join(lines));self.assertIn(b'Let Level := Player.GetLevel',dict(compile_script(k,u))['SCTX']);self.assertIn(b'string_var FTT_SourceMode',dict(compile_script(k,u))['SCTX'])
    def test_export_visual_reward(self):
        import test_narrative
        from core import Master,record,group,z,export,walk,fid
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        path=f.m.path;path.write_bytes(path.read_bytes()+group(0,'MISC',record('MISC',0xf,[('EDID',z('Caps001')),('FULL',z('Caps'))])))
        m=Master(path);w=f.w;decl,body=once('','');lines=body.splitlines();lines.insert(2,'    '+make_line('Give player an item',['Caps001','211']));updated,k=candidate_script(state(w),None,'Visual reward','FTT_VisualReward',True,decl,'\n'.join(lines));w.narrative=updated
        output=f.root/'visual.esp';export(w,m,output);recs=list(walk(output.read_bytes()));q=next(r for r in recs if r.typ=='QUST' and r.id&0xffffff==int(k));sc=next(r for r in recs if r.typ=='SCPT' and r.id&0xffffff==int(k)+1);self.assertEqual(q.fields()['SCRI'],fid(sc.id));self.assertIn(b'Player.AddItem Caps001 211',sc.fields()['SCTX']);self.assertTrue(sc.fields()['SCDA'])
    def test_gui_roundtrip(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.geometry('1100x700');a.update();s=open_studio(a);s.geometry('1100x700');s.show('Events & actions');a.update();v=s.visual
                self.assertTrue(v.graph.winfo_ismapped());v.guard();self.assertEqual(v.selected(),2);self.assertTrue(s.dirty());self.assertFalse(a.publish_ready());self.assertFalse(state(a.world)['quests'])
                v.add();dlg=v.dialog;dlg.inputs['Quantity'].set('0');dlg.apply();self.assertTrue(dlg.winfo_exists());self.assertIn('quantity',dlg.error.get().lower());self.assertNotIn('AddItem',s.draft()[4]);dlg.inputs['Quantity'].set('211');dlg.apply();self.assertIn('Player.AddItem Caps001 211',s.draft()[4]);self.assertEqual(v.selected(),3)
                v.tree.selection_set('2');v.edit();dlg=v.dialog;dlg.inputs['Quantity'].set('212');dlg.apply();self.assertIn('Caps001 212',s.draft()[4]);v.tree.selection_set('2');v.edit();dlg=v.dialog;dlg.inputs['Quantity'].set('211');dlg.destroy();self.assertIn('Caps001 212',s.draft()[4]);s.show('Scripts');self.assertIn('Caps001 212',s.draft()[4]);s.show('Events & actions');self.assertEqual(len(v.tree.get_children()),4);s.save();self.assertFalse(s.dirty());key=s.key;self.assertTrue(a.publish_ready());self.assertTrue(a.workflows.explorer('Contents').tree.exists('quests:'+key));p=Path(d)/'visual.ftt';a.world.save(p);self.assertEqual(World.load(p).narrative,a.world.narrative)
                s.new();v.guard();v.add();dlg=v.dialog;dlg.form.set('Read player level (NVF)');dlg.build();dlg.inputs['Variable'].set('Level');dlg.apply();self.assertIn('float Level',s.draft()[3]);self.assertIn('string_var FTT_SourceMode',s.draft()[3]);self.assertIn('Let Level := Player.GetLevel',s.draft()[4]);self.assertIsNotNone(s.check());v.add();dlg=v.dialog;dlg.form.set('Create integer array (NVF)');dlg.build();dlg.apply();self.assertIn('array_var Values',s.draft()[3]);v.add();dlg=v.dialog;dlg.form.set('Read array size (NVF)');dlg.build();dlg.inputs['Variable'].set('Count');dlg.apply();self.assertIn('Let Count := Ar_Size Values',s.draft()[4]);self.assertIsNotNone(s.check());s.save();self.assertFalse(s.dirty());
                s.open_quest(key);s.show('Events & actions');v.tree.selection_set('0');with_patch=patch('ftt.gameplay.visual_gameplay.messagebox.askyesno',return_value=True)
                with with_patch:v.remove()
                self.assertIn('Caps001 212',s.draft()[4]);self.assertFalse(s.dirty());v.actions();self.assertTrue(v.remove_btn.instate(['disabled']));v.clear_selection();self.assertEqual(v.selected(),3);v.add();dlg=v.dialog;dlg.inputs['Quantity'].set('15');dlg.apply();self.assertIn('    Player.AddItem Caps001 15\nEndIf',s.draft()[4]);self.assertTrue(s.dirty());s.reload(force=True);self.assertIn('Caps001 212',s.draft()[4]);s.destroy()
            finally:a.destroy()

    def test_guard_existing_body(self):
        body='Player.AddItem Caps001 211\nIf Count == 1\n    Player.AddItem Caps001 2\nEndIf'
        decl,guarded=once('short Count',body)
        self.assertEqual(guard_name(decl,guarded),'FTT_Granted')
        self.assertEqual(repeat(decl,guarded),(decl,body))
        self.assertIsNone(guard_name(decl,guarded+'\nPlayer.AddItem Caps001 211'))
        self.assertIsNone(guard_name(decl,guarded[:-5]+'Else\n    Player.AddItem Caps001 1\nEndIf'))
        self.assertEqual(once(decl,guarded),(decl,guarded))
        u,k=candidate_script(state(World(size=1)),None,'Existing reward','FTT_ExistingReward',True,decl,guarded)
        src=dict(compile_script(k,u))['SCTX'].decode('ascii')
        self.assertIn('If (FTT_Granted == 0)',src)
        self.assertLess(src.index('Set FTT_Granted to 1'),src.index('Player.AddItem Caps001 211'))

    def test_gui_execution_mode(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);s.show('Events & actions');a.update();v=s.visual
                self.assertEqual(v.mode.get(),'once');self.assertFalse(s.dirty())
                v.add();dlg=v.dialog;dlg.inputs['Quantity'].set('211');dlg.apply()
                self.assertTrue(v.guarded());self.assertIn('    Player.AddItem Caps001 211\nEndIf',s.draft()[4])
                v.tree.selection_set('0');v.add();dlg=v.dialog;dlg.inputs['Quantity'].set('9');dlg.apply()
                self.assertIn('    Set FTT_Granted to 1\n    Player.AddItem Caps001 9',s.draft()[4])
                with patch('ftt.gameplay.visual_gameplay.messagebox.askyesno',return_value=False):v.set_repeat()
                self.assertEqual(v.mode.get(),'once');self.assertTrue(v.guarded())
                with patch('ftt.gameplay.visual_gameplay.messagebox.askyesno',return_value=True):v.set_repeat()
                self.assertEqual(v.mode.get(),'repeat');self.assertFalse(v.guarded())
                self.assertTrue(v.guard());self.assertEqual(v.mode.get(),'once');self.assertEqual(v.guarded(),'FTT_Granted2')
                s.save();self.assertEqual(v.mode.get(),'once');self.assertTrue(v.guarded());self.assertFalse(s.dirty())
                s.new();v.set_repeat();v.add();dlg=v.dialog;dlg.inputs['Quantity'].set('211');dlg.apply()
                self.assertEqual(s.draft()[4],'Player.AddItem Caps001 211');self.assertEqual(v.mode.get(),'repeat')
                s.save();self.assertTrue(v.guard());self.assertIn('    Player.AddItem Caps001 211\nEndIf',s.draft()[4]);s.save();self.assertTrue(v.guarded());self.assertFalse(s.dirty());s.destroy()
            finally:a.destroy()
