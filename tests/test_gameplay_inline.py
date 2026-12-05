import os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ftt.gameplay.gameplay_studio import open_studio
from ftt.gameplay.visual_gameplay import once,guard_name,prepare_node
from narrative import state
from ftt.narrative.persistent_quests import compile_script

class InlineTests(unittest.TestCase):
    def test_shared_rules(self):
        d='short Granted\nlong Level'
        self.assertRaisesRegex(ValueError,'execution flag',prepare_node,'Set numeric variable',['Granted','0'],d,'Granted')
        decl,line=prepare_node('Read player level (NVF)',['NewLevel'],d,'Granted')
        self.assertIn('float NewLevel',decl);self.assertIn('string_var FTT_SourceMode',decl);self.assertEqual(line,'Let NewLevel := Player.GetLevel')

    def test_canvas_fields(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            app=App(Path(d)/'settings.json')
            try:
                s=open_studio(app);s.geometry('1100x700');app.update();v=s.visual;g=v.graph
                decl,body=once('long Count','If Count == 0\n    Player.AddItem Caps001 211\nEndIf');v.apply(decl,body);app.update();g.fit();app.update()
                def edit(field):
                    x,y,r,b,k,field,value=next(f for f in g.field_boxes if f[5]==field)
                    g.event_generate('<Button-1>',x=int((x+r)/2),y=int((y+b)/2));g.event_generate('<ButtonRelease-1>',x=int((x+r)/2),y=int((y+b)/2));app.update();self.assertIsNotNone(g.inline);return k
                k=edit('Quantity');prior=s.draft();g.inline[1].set('bad');self.assertTrue(s.dirty());self.assertFalse(g.commit_inline());self.assertEqual(s.draft(),prior);self.assertIsNone(s.check());self.assertIn('Cannot apply parameter',s.status.get());self.assertIsNotNone(g.inline)
                g.inline[1].set('227');positions=dict(g.positions);zoom=g.scale_factor;self.assertTrue(g.commit_inline());app.update();self.assertIn('Player.AddItem Caps001 227',s.draft()[4]);self.assertEqual(g.positions,positions);self.assertEqual(g.scale_factor,zoom);self.assertTrue(v.guarded())
                edit('Comparison');self.assertEqual(str(g.inline[-1].cget('state')),'readonly');g.inline[1].set('>=');self.assertTrue(g.commit_inline());self.assertIn('Count >= 0',s.draft()[4]);app.update()
                edit('Quantity');g.inline[1].set('333');g.cancel_inline();self.assertNotIn('333',s.draft()[4]);app.update()
                # Saving applies a pending valid field; saving invalid values leaves the project unchanged.
                edit('Quantity');g.inline[1].set('228');s.save();app.update();key=s.key;self.assertIn(b'228',dict(compile_script(key,state(app.world)))['SCTX']);self.assertFalse(s.dirty());self.assertEqual(g.positions,positions)
                edit('Quantity');g.inline[1].set('229');s.save();app.update();self.assertIn(b'229',dict(compile_script(key,state(app.world)))['SCTX']);self.assertEqual(g.positions,positions);self.assertFalse(s.dirty())
                edit('Quantity');g.inline[1].set('invalid');s.save();app.update();self.assertIn(b'229',dict(compile_script(key,state(app.world)))['SCTX']);self.assertTrue(s.dirty());g.cancel_inline();self.assertFalse(s.dirty())
                self.assertTrue(v.save_btn.winfo_ismapped())
            finally:app.destroy()

    def test_typed_inline_edit(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                s=open_studio(a);v=s.visual;g=v.graph
                decl,body=once('long Level\nlong Result\nstring_var SourceMarker','Let Level := Player.GetLevel\nSet Result to Level');v.apply(decl,body);a.update();self.assertEqual(len(g.data_links),1)
                target=next(p for p in g.data_sockets if not p.output);v.graph_edit_field(target.node,target.field,'17',s.draft());self.assertEqual(len(g.data_links),0);self.assertIn('Set Result to 17',s.draft()[4]);v.graph_edit_field(target.node,target.field,'Level',s.draft());self.assertEqual(len(g.data_links),1)
                self.assertIsNotNone(s.check());self.assertTrue(guard_name(*s.draft()[3:]))
            finally:a.destroy()
