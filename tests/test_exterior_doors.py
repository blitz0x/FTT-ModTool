import unittest
from types import SimpleNamespace
from unittest.mock import patch
from core import World, export, walk, U, P, z, group, record, fid, string, fields
from asset_browser import Catalog
from dlc import load_data, SLOTS
from ftt.construction.prefabs import capture, instantiate
from records import Index, Patch
from world_records import import_object, attach
from test_records import plugin
from interiors import new_cell
from ftt.travel.travel import set_link
import test_core

class ExteriorDoorTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f;self.w=World(size=1);self.m=f.m
    def obj(self,base=0x102):return dict(slot=0,base=base,x=1024,y=1024,offset=12,angle=90,scale=1.2)
    def test_base_door_export_and_prefab(self):
        w,m=self.w,self.m;w.objects=[self.obj()];self.assertEqual([e.id for e in Catalog(m).search(category='Doors')],[0x102]);p=self.f.root/'world.esm';export(w,m,p)
        r=next(r for r in walk(p.read_bytes()) if r.id==0x01003000);self.assertEqual(r.fields()['NAME'],fid(0x102));self.assertNotIn('XTEL',r.fields());self.assertEqual(U('<6f',r.fields()['DATA'])[:3],(1024.,1024.,w.height(1024,1024)+12))
        prefab=capture(w,w.objects,m,'Door assembly');self.assertEqual(instantiate(w,prefab,m,2000,2000)[0]['base'],0x102)
        c=new_cell(w,'Room');w.interiors.append(c);c['objects']=[dict(slot=0,base=0x102,x=4096,y=4096,offset=0,angle=0,scale=1.)];set_link(w,m,0,0,dict(x=2500,y=2500,offset=0,angle=0,distance=160));export(w,m,p);self.assertEqual(sum(r.typ=='REFR' and 'XTEL' in r.fields() for r in walk(p.read_bytes())),2)
    def test_dlc_door(self):
        p=plugin(self.f.root/'HonestHearts.esm',['FalloutNV.esm'],[group(0,'DOOR',record('DOOR',0x01000800,[('EDID',z('DLCEntrance')),('MODL',z('door.nif'))]))]);m=load_data(self.f.root);base=(SLOTS['honesthearts.esm']<<24)|0x800;self.assertIn(base,[e.id for e in Catalog(m).search(category='Doors')]);self.w.objects=[self.obj(base)];out=self.f.root/'DLC.esm';export(self.w,m,out);recs=list(walk(out.read_bytes()));self.assertEqual([string(v) for k,v in fields(recs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm']);self.assertEqual(next(r for r in recs if r.id==0x02003000).fields()['NAME'],fid(0x01000800))
    def test_custom_door(self):
        idx=Index([self.m.path]);patcher=Patch();e=patcher.stage(idx,idx.by_key['falloutnv.esm',0x102],{'EDID':'MyDoor'},True);base,item=import_object(self.w,self.m,patcher,idx,e);self.w.custom_records[str(base)]=item;self.assertIn(base,[e.id for e in Catalog(attach(self.w,self.m)).search(category='Doors')]);self.w.objects=[self.obj(base)];out=self.f.root/'Custom.esm';export(self.w,self.m,out);rs=list(walk(out.read_bytes()));self.assertEqual(next(r for r in rs if r.id==base).typ,'DOOR');self.assertEqual(next(r for r in rs if r.id==0x01003000).fields()['NAME'],fid(base))
    def test_gui_library_and_gallery(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.world=self.w;a.sync();a.locations.open((0,-1));a.update();a.kind.set('Doors');a.update();self.assertEqual([e.id for e in a.asset_results],[0x102]);a.open_gallery();a.update();g=a.gallery;g.category.set('Doors');g.refresh();a.update();self.assertEqual([e.id for e in g.rows],[0x102]);g.select(g.rows[0]);g.toggle_selected();self.assertIn(0x102,a.favorites);g.place();a.update();self.assertEqual(a.pending.id,0x102);self.assertEqual(a.tool.get(),'Place')
        a.mode.set('Map');a.redraw();x,y,s=a.mapbox;a.click(SimpleNamespace(x=x+s/2,y=y+s/2,state=0));a.end_stroke();self.assertEqual(a.world.objects[0]['base'],0x102);a.undo_action();self.assertFalse(a.world.objects);a.redo_action();self.assertEqual(a.world.objects[0]['base'],0x102)
