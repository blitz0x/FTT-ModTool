import unittest,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch as mockpatch
from core import record,group,z,P,walk
from records import Index,Patch
from ftt.records.record_creation import suggest_id,check_id,template_rows
from test_records import plugin

class CreationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.base=plugin(self.root/'FalloutNV.esm',[],[group(0,'CONT',record('CONT',0x800,[('EDID',z('Crate')),('FULL',z('Crate')),('MODL',z('clutter\\crate.nif')),('ZZZZ',b'opaque')]),record('CONT',0x801,[('EDID',z('Deleted'))],0x20)),group(0,'STAT',record('STAT',0x802,[('EDID',z('NVFMT_Crate')),('MODL',z('clutter\\crate.nif'))]))]);self.idx=Index([self.base]);self.row=self.idx.by_key['falloutnv.esm',0x800]
    def test_templates_and_names(self):
        p=Patch();self.assertEqual(template_rows(self.idx,'CONT'),[self.row]);self.assertEqual(template_rows(self.idx,'NPC_'),[]);self.assertEqual(suggest_id(self.idx,p,self.row),'NVFMT_Crate_2');p.stage(self.idx,self.row,{'EDID':'NVFMT_Crate_2'},True);self.assertEqual(suggest_id(self.idx,p,self.row),'NVFMT_Crate_3');self.assertRaises(ValueError,check_id,self.idx,p,'nvfmt_crate_2');check_id(self.idx,p,'NVFMT_Crate_2',0x800)
    def test_clone_and_reedit(self):
        p=Patch();e=p.stage(self.idx,self.row,{'EDID':'CustomCrate','FULL':'Supply crate'},True);local=e['local'];p.stage(self.idx,self.row,{'EDID':'CustomCrate','FULL':'Food crate'},True,local);self.assertEqual(len(p.data['edits']),1);self.assertEqual(p.data['next_id'],local+1);_,blob,ctx=p.build(self.idx);r=next(r for r in walk(blob) if r.typ=='CONT');self.assertEqual(r.id,0x01000000|local);self.assertEqual(r.fields()['FULL'],z('Food crate'));self.assertEqual(r.fields()['ZZZZ'],b'opaque');self.assertEqual(ctx,('falloutnv.esm',));self.assertRaises(ValueError,p.stage,self.idx,self.row,{'EDID':'CustomCrate'},True,local+1)
    def test_gui_create_and_reopen(self):
        from app import App
        from ftt.records.record_creation_ui import Chooser
        with mockpatch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=SimpleNamespace(path=self.base,entries={});d=a.open_records();end=time.monotonic()+5
        while d.busy and time.monotonic()<end:a.update();time.sleep(.02)
        self.assertIsNotNone(d.index);d.new_object();w=next(w for w in d.winfo_children() if isinstance(w,Chooser));w.kind.set('CONT');w.refresh();w.table.selection_set('0');w.accept();a.update();self.assertTrue(d.properties.duplicate);self.assertEqual(d.properties.vars['EDID'].get(),'NVFMT_Crate_2');d.properties.commit();self.assertEqual(len(d.patch.data['edits']),1);local=d.patch.data['edits'][0]['local'];d.staged.selection_set(0);d.reopen_staged();d.properties.vars['FULL'].set('Updated');d.properties.commit();self.assertEqual(d.patch.data['edits'][0]['local'],local);self.assertEqual(d.patch.data['edits'][0]['changes']['FULL'],'Updated');d.undo();self.assertNotIn('FULL',d.patch.data['edits'][0]['changes']);d.redo();self.assertEqual(d.patch.data['edits'][0]['changes']['FULL'],'Updated');d.close()
