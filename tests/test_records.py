import tempfile, unittest, zipfile, time, json, zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from core import record, group, z, P, U, walk, fields, node_count, sub, COMP
from records import Index, Patch, profile_paths, editable_fields

def plugin(path,deps,groups):
    body=b''.join(groups);parts=[('HEDR',P('<fII',1.34,node_count(body),0x1000))]
    for dep in deps:parts.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
    path.write_bytes(record('TES4',0,parts,1 if path.suffix=='.esm' else 0)+body);return path

def gui_master(path):
    from core import walk,fields,record,group,P,U,z,node_count
    from dlc import load_data
    head=next(walk(path.read_bytes()));body=path.read_bytes()[24+len(head.raw):]
    body+=group(0,'WRLD',record('WRLD',0x900,[('EDID',z('WastelandNV'))]))
    parts=[(k,P('<fII',U('<f',b)[0],node_count(body),U('<I',b,8)[0]) if k=='HEDR' else b) for k,b in fields(head.data())]
    path.write_bytes(record('TES4',0,parts,head.flags,head.version)+body)
    return load_data(path.parent)

class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        raw=b''.join(sub(k,v) for k,v in [('EDID',z('TestItem')),('FULL',z('Original')),('MODL',z('items\\a.nif')),('ZZZZ',P('<I',0x123)),('ZZZZ',b'abc')]);self.base=plugin(self.root/'FalloutNV.esm',[],[group(0,'MISC',record('MISC',0x800,P('<I',len(raw))+zlib.compress(raw),COMP)),group(0,'GLOB',record('GLOB',0x801,[('EDID',z('TestGlobal')),('FNAM',b'f'),('FLTV',P('<f',2))])),group(0,'CELL',group(2,0,group(3,0,record('CELL',0x802,[('EDID',z('Room'))]))))]);self.dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x800,[('EDID',z('TestItem')),('FULL',z('DLC name')),('MODL',z('items\\a.nif')),('ZZZZ',P('<I',0x01000803))]),record('MISC',0x01000803,[('EDID',z('DLCItem')),('FULL',z('DLC item'))]))]);self.idx=Index([self.base,self.dlc])
    def test_identity_and_winning(self):
        idx=self.idx;self.assertEqual(len(idx.rows),5);self.assertEqual(len(idx.winners),4);self.assertEqual(idx.winners[('falloutnv.esm',0x800)].source,'deadmoney.esm');self.assertEqual(len(idx.search('testitem',winning=False)),2);self.assertEqual(len(idx.search('testitem')),1);self.assertFalse(idx.editable(idx.by_key['falloutnv.esm',0x802]));self.assertRaises(ValueError,Index,[self.dlc])
    def test_override_and_duplicate_preserve_unknown(self):
        idx=Index([self.base]);p=Patch();r=idx.by_key['falloutnv.esm',0x800];p.stage(idx,r,{'FULL':'Renamed'});p.stage(idx,r,{'EDID':'MyDuplicate'},True);p.new_global('MyGlobal',4.5);name,blob,ctx=p.build(idx);head,*records=list(walk(blob));self.assertEqual(ctx,('falloutnv.esm',));self.assertEqual(U('<I',head.fields()['HEDR'],4)[0],node_count(blob)-1);original=idx.read(r);out=next(r for r in records if r.id==0x800);self.assertEqual(out.fields()['FULL'],z('Renamed'));self.assertEqual([b for k,b in fields(out.data()) if k=='ZZZZ'],[b for k,b in fields(original.data()) if k=='ZZZZ']);self.assertFalse(out.flags&COMP);self.assertEqual(next(r for r in records if r.typ=='GLOB').id,0x01000801);self.assertEqual(next(r for r in records if r.id==0x01000800).fields()['EDID'],z('MyDuplicate'));path=self.root/'patch.zip';p.export(idx,path);self.assertEqual(zipfile.ZipFile(path).read(name),blob)
    def test_dlc_master_slots_and_conflicts(self):
        p=Patch();r=self.idx.winners['falloutnv.esm',0x800];p.stage(self.idx,r,{'FULL':'Edited'});p.new_global('ExtraGlobal',0);_,blob,ctx=p.build(self.idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));self.assertEqual(next(r for r in walk(blob) if r.typ=='MISC').fields()['ZZZZ'],P('<I',0x01000803));self.assertEqual(next(r for r in walk(blob) if r.typ=='GLOB').id,0x02000800)
        hh=plugin(self.root/'HonestHearts.esm',['FalloutNV.esm'],[group(0,'MISC',record('MISC',0x01000804,[('EDID',z('Other')),('FULL',z('Other')),('ZZZZ',b'opaque')]))]);idx=Index([self.base,self.dlc,hh]);p.stage(idx,idx.by_key['honesthearts.esm',0x01000804],{'FULL':'New'});self.assertRaisesRegex(ValueError,'Incompatible',p.build,idx)
    def test_reject_changed_and_unsafe(self):
        idx=Index([self.base]);r=idx.by_key['falloutnv.esm',0x800];p=Patch();self.assertRaises(ValueError,p.stage,idx,r,{'EDID':'New'});self.assertRaises(ValueError,p.stage,idx,r,{'MODL':'../bad.nif'});p.stage(idx,r,{'FULL':'New'});self.assertRaises(ValueError,p.build,self.idx);p.new_global('TestItem',1);self.assertRaisesRegex(ValueError,'Duplicate Editor',p.build,idx);p.data['edits'].pop();self.base.write_bytes(self.base.read_bytes()+b'x');self.assertRaisesRegex(ValueError,'Source changed',p.build,idx)
    def test_profile(self):
        mods=self.root/'mods';profile=self.root/'profile';profile.mkdir();mods.mkdir();a=mods/'High';b=mods/'Low';a.mkdir();b.mkdir();(a/'Test.esp').write_bytes(b'high');(b/'Test.esp').write_bytes(b'low');(profile/'modlist.txt').write_text('+High\n+Low\n');(profile/'plugins.txt').write_text('*FalloutNV.esm\n*Test.esp\nDeadMoney.esm\n');(profile/'loadorder.txt').write_text('FalloutNV.esm\nDeadMoney.esm\nTest.esp\n');self.assertEqual(profile_paths(self.root,SimpleNamespace(profile=profile,mods=mods)),[self.base,a/'Test.esp'])
    def test_gui_recovery(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=gui_master(self.base);d=a.open_records();deadline=time.monotonic()+5
        while d.busy and time.monotonic()<deadline:a.update();time.sleep(.02)
        self.assertFalse(d.busy);self.assertIsNotNone(d.index);d.typ.set('MISC');d.filter();self.assertEqual(len(d.results),2);d.table.selection_set('0');d.inspect();self.assertIsNotNone(d.selected);before=json.loads(json.dumps(d.patch.data));d.patch.new_global('TestNew',3);d.changed(before);d.undo();self.assertFalse(d.patch.data['edits']);d.redo();self.assertEqual(d.patch.data['edits'][0]['edid'],'TestNew');d.close();d=a.open_records();self.assertEqual(d.patch.data['edits'][0]['edid'],'TestNew');d.close()
