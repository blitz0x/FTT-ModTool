import copy, unittest, zipfile, tempfile, os, time
from pathlib import Path
from unittest.mock import patch as mock
from core import World, export, export_archive, walk, fields, U, P, z, record, group, node_count, fid, string
from records import Index, Patch
from world_records import import_object, attach, CUSTOM_SOURCE, merge
from asset_browser import Catalog
from interior_assets import InteriorCatalog
from interiors import new_cell
from dlc import load_data,SLOTS
from test_records import plugin
import test_core

class WorldRecordTests(unittest.TestCase):
    def setUp(self):
        fixture=test_core.Tests();fixture.setUp();self.addCleanup(fixture.tearDown);self.root=fixture.root;self.master=fixture.m;self.idx=Index([self.master.path]);self.patch=Patch();self.world=World(size=1)
    def add(self,row=None,edid='MyRock',name='Custom rock',world=None,index=None,master=None):
        w=world or self.world;idx=index or self.idx;m=master or self.master
        row=row or idx.by_key['falloutnv.esm',0x101]
        e=self.patch.stage(idx,row,{'EDID':edid,**({'FULL':name} if row.name else {})},True)
        base,item=import_object(w,m,self.patch,idx,e);w.custom_records[str(base)]=item;return base,e
    def test_single_plugin_and_stable_reimport(self):
        w=self.world;base,e=self.add();m=attach(w,self.master)
        self.assertEqual(m.entries[base].source,CUSTOM_SOURCE);self.assertNotIn(base,self.master.entries)
        self.assertEqual([r.id for r in Catalog(m).search('', 'Custom objects')],[base]);self.assertEqual([r.id for r in InteriorCatalog(m).search('', 'Custom objects')],[base])
        w.objects=[dict(slot=0,base=base,x=100,y=200)];c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[dict(slot=0,base=base,x=4096,y=4096,offset=0,angle=0,scale=1)]
        path=self.root/'World.esm';report=export(w,self.master,path);recs=list(walk(path.read_bytes()));self.assertEqual(report['custom_objects'],1);self.assertEqual(next(r for r in recs if r.id==base).fields()['EDID'],z('MyRock'));self.assertEqual(sum(r.typ=='REFR' and U('<I',r.fields()['NAME'])[0]==base for r in recs),2);self.assertGreater(U('<I',recs[0].fields()['HEDR'],8)[0],base&0xffffff)
        row=self.idx.by_key['falloutnv.esm',0x101];e=self.patch.stage(self.idx,row,{'EDID':'RenamedRock','MODL':'new.nif'},True,e['local']);same,item=import_object(w,self.master,self.patch,self.idx,e);self.assertEqual(base,same);w.custom_records[str(same)]=item
        project=self.root/'project.json';w.save(project);w=World.load(project);export(w,self.master,path);self.assertEqual(next(r for r in walk(path.read_bytes()) if r.id==base).fields()['MODL'],z('new.nif'));self.assertEqual(w.objects[0]['base'],base)
        archive=self.root/'mod.zip';export_archive(w,self.master,archive);self.assertEqual(zipfile.ZipFile(archive).read(w.edid+'.esm'),path.read_bytes())
        self.assertIs(attach(World(size=1),m),self.master)
    def test_dlc_remapping_and_opaque(self):
        # Two independent DLCs; known STAT reference remaps across a pinned opaque CONT record.
        dm=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'STAT',record('STAT',0x01000800,[('EDID',z('DMRock')),('MODL',z('rock.nif')),('RNAM',fid(0x01000801))])),group(0,'SOUN',record('SOUN',0x01000801,[('EDID',z('RockSound'))]))]);hh=plugin(self.root/'HonestHearts.esm',['FalloutNV.esm'],[group(0,'CONT',record('CONT',0x01000800,[('EDID',z('HHCrate')),('ZZZZ',fid(0x01000801))]))]);idx=Index([self.master.path,dm,hh]);m=load_data(self.root)
        a,_=self.add(idx.by_key['deadmoney.esm',0x01000800],'DMCustom',index=idx,master=m);b,_=self.add(idx.by_key['honesthearts.esm',0x01000800],'HHCustom',index=idx,master=m)
        w=self.world;w.objects=[dict(slot=i,base=n,x=100+i*100,y=200) for i,n in enumerate((a,b))];out=self.root/'World.esm';report=export(w,m,out);self.assertEqual(report['masters'],['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm']);recs=list(walk(out.read_bytes()));byid={r.id:r for r in recs};self.assertEqual(byid[0x03000000|(a&0xffffff)].fields()['RNAM'],fid(0x02000801));self.assertEqual(byid[0x03000000|(b&0xffffff)].fields()['ZZZZ'],fid(0x01000801));self.assertEqual(byid[0x03003000].fields()['NAME'],fid(0x03000000|(a&0xffffff)))
        (self.root/'DeadMoney.esm').unlink();previous=out.read_bytes();self.assertRaises(ValueError,export,w,load_data(self.root),out);self.assertEqual(out.read_bytes(),previous)
    def test_reject_unsupported_and_missing(self):
        base,e=self.add();w=self.world;w.objects=[dict(slot=0,base=base,x=100,y=200)];w.custom_records.clear();self.assertRaisesRegex(ValueError,'Missing custom object',export,w,self.master,self.root/'Bad.esm')
        third=plugin(self.root/'Other.esp',['FalloutNV.esm'],[group(0,'STAT',record('STAT',0x01000800,[('EDID',z('OtherRock')),('MODL',z('rock.nif'))]))]);idx=Index([self.master.path,third]);e=self.patch.stage(idx,idx.by_key['other.esp',0x01000800],{'EDID':'OtherCustom'},True);self.assertRaisesRegex(ValueError,'third-party master',import_object,World(size=1),self.master,self.patch,idx,e)
    def test_incompatible_opaque_prefix(self):
        paths=[plugin(self.root/n,['FalloutNV.esm'],[group(0,'CONT',record('CONT',0x01000800,[('EDID',z(n.split('.')[0]+'Crate')),('ZZZZ',b'opaque')]))]) for n in ('DeadMoney.esm','HonestHearts.esm')];m=load_data(self.root);idx=Index([self.master.path,*paths]);self.add(idx.by_key['deadmoney.esm',0x01000800],'Crate1',index=idx,master=m);e=self.patch.stage(idx,idx.by_key['honesthearts.esm',0x01000800],{'EDID':'Crate2'},True);self.assertRaisesRegex(ValueError,'incompatible master tables',import_object,self.world,m,self.patch,idx,e);self.assertEqual(len(self.world.custom_records),1)
    def test_custom_light_and_linked_door(self):
        from test_lighting import light_parts
        from core import Master
        path=self.master.path;raw=path.read_bytes();head=next(walk(raw));body=raw[24+len(head.raw):]+group(0,'LIGH',record('LIGH',0x201,light_parts()))
        path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        m=Master(path);idx=Index([path]);light,_=self.add(idx.by_key['falloutnv.esm',0x201],'MyLight',index=idx,master=m);door,_=self.add(idx.by_key['falloutnv.esm',0x102],'MyDoor',index=idx,master=m)
        self.assertEqual(attach(self.world,m).lights[light],m.lights[0x201]);w=self.world;w.objects=[dict(slot=0,base=light,x=1024,y=1024,offset=128)];c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[dict(slot=0,base=door,x=4096,y=4096,offset=0,angle=0,scale=1,link=dict(x=2048,y=2048,offset=0,angle=0,distance=96))]
        out=self.root/'LightsDoors.esm';export(w,m,out);recs=list(walk(out.read_bytes()));doors=[r for r in recs if r.typ=='REFR' and 'XTEL' in r.fields()];self.assertEqual(len(doors),2);self.assertEqual({U('<I',r.fields()['NAME'])[0] for r in doors},{door});self.assertEqual({U('<I',r.fields()['XTEL'])[0] for r in doors},{r.id for r in doors});self.assertTrue(any(r.typ=='LIGH' and r.id==light for r in recs))
    def test_direct_publish_custom(self):
        from mo2 import Connection
        base,_=self.add();w=self.world;w.objects=[dict(slot=0,base=base,x=1024,y=1024)]
        mods=self.root/'mods';mods.mkdir();profile=self.root/'Default';profile.mkdir();exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').touch();c=Connection(str(exe),str(mods),str(profile),'NVForever','NVForever')
        with mock('mo2.require_closed'),mock('mo2.active_game',return_value=[]):report,folder,name=c.publish(w,self.master)
        self.assertEqual(report['custom_objects'],1);self.assertTrue(any(r.id==base and r.typ=='STAT' for r in walk((folder/name).read_bytes())))
    def test_plain_export_parity(self):
        # The original writer has no custom-object groups, and must remain byte-identical.
        w=World(size=1);out=self.root/'Plain.esm';export(w,self.master,out);self.assertNotIn('custom_objects',export(w,self.master,out));self.assertEqual([r.typ for r in walk(out.read_bytes())].count('STAT'),0)
    @staticmethod
    def safe_destroy(a):
        import tkinter as tk
        try:a.destroy()
        except tk.TclError:pass
    def test_gui_transfer_undo_and_recovery(self):
        from app import App
        with mock.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(self.safe_destroy,a);a.game_master=self.master;a.world=World(size=1);a.sync();d=a.open_records();deadline=time.monotonic()+8
        while d.busy and time.monotonic()<deadline:a.update();time.sleep(.02)
        self.assertFalse(d.busy);e=d.patch.stage(d.index,d.index.by_key['falloutnv.esm',0x101],{'EDID':'GUIRock'},True);d.refresh_staged();d.staged.selection_set(0);d.add_to_world();self.assertEqual(a.kind.get(),'Custom objects');base=next(iter(a.world.custom_records));self.assertEqual(a.current_asset().id,int(base));a.undo_action();self.assertFalse(a.world.custom_records);self.assertNotIn(int(base),a.game_master.entries);a.redo_action();self.assertIn(int(base),a.game_master.entries);d.close()
        from types import SimpleNamespace as E
        a.kind.set('Custom objects');a.refresh_assets();a.assets.selection_set(0);a.place_mode();a.mode.set('Map');a.coords=lambda e:(1024,1024);a.click(E(x=100,y=100,state=0));self.assertEqual(a.world.objects[0]['base'],int(base));self.assertRaisesRegex(ValueError,'still placed',a.remove_custom_object,int(base));a.world.interiors.append(new_cell(a.world,'Room'));a.autosave();a.destroy()
        with mock.dict(os.environ,{'NVF_SOFTWARE':'1'}):b=App(self.root/'settings.json')
        try:b.game_master=self.master;b.refresh_project_assets();self.assertIn(base,b.world.custom_records);self.assertIn(int(base),b.game_master.entries);win=b.open_interiors();win.category.set('Custom objects');win.search_reset();self.assertEqual([e.id for e in win.results],[int(base)]);self.assertTrue(win.select_by_id(int(base)));win.place_selected();b.update();win.draw();x,y,_=win.camera.project(4096,4096,0);win.click(E(x=x,y=y,state=0));self.assertEqual(win.cell()['objects'][0]['base'],int(base));win.close()
        finally:b.destroy()
