import unittest, tempfile, json, hashlib
from unittest.mock import patch
from pathlib import Path
from core import *
from dlc import load_data, SLOTS, dependencies
from mo2 import Connection, profile_lists
from landscape import dab
import test_core

class Integration(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.Tests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown);self.root=self.fixture.root
        self.dlc('HonestHearts.esm', ['FalloutNV.esm'])
    def dlc(self,name,deps):
        own=len(deps)<<24
        body=group(0,'STAT',record('STAT',own|0x101,[('EDID',z(name+' Rock')),('MODL',z('rock.nif'))]))+group(0,'TXST',record('TXST',own|0x110,[('TX00',z('landscape/test.dds'))]))+group(0,'LTEX',record('LTEX',own|0x111,[('EDID',z(name+' soil')),('TNAM',fid(own|0x110))]))
        header=[('HEDR',P('<fII',1.34,node_count(body),0x1000))]
        for d in deps:header.extend([('MAST',z(d)),('DATA',P('<Q',0))])
        (self.root/name).write_bytes(record('TES4',0,header,1)+body)
    def test_stable_ids_and_mapped_export(self):
        m=load_data(self.root);slot=SLOTS['honesthearts.esm'];rock=(slot<<24)|0x101;tex=(slot<<24)|0x111
        self.assertEqual(m.entries[rock].source,'HonestHearts.esm');self.assertEqual(m.landscape_paths[tex],'textures/landscape/test.dds')
        self.dlc('DeadMoney.esm',['FalloutNV.esm']);m2=load_data(self.root);self.assertEqual(m2.entries[rock].edid,m.entries[rock].edid)
        w=World(size=1,objects=[dict(slot=0,base=rock,x=100,y=200)]);dab(w,(1024,1024),512,20,tex)
        out=self.root/'Build.esm';report=export(w,m2,out);recs=list(walk(out.read_bytes()));self.assertEqual([string(v) for k,v in fields(recs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm'])
        r=next(r for r in recs if r.typ=='REFR' and r.id&0xffffff==0x3000);self.assertEqual(r.id,0x02003000);self.assertEqual(U('<I',r.fields()['NAME'])[0],0x01000101)
        land=next(r for r in recs if r.typ=='LAND');self.assertIn(0x01000111,[U('<I',v)[0] for k,v in fields(land.data()) if k=='ATXT']);self.assertEqual(land.path[-1][1],fid(0x02001000));self.assertEqual(report['masters'],['FalloutNV.esm','HonestHearts.esm'])
        (self.root/'HonestHearts.esm').unlink();self.assertRaises(ValueError,export,w,load_data(self.root),out)
    def test_dependency_chain_and_vanilla_byte_parity(self):
        self.dlc('DeadMoney.esm',['FalloutNV.esm','HonestHearts.esm']);m=load_data(self.root);w=World(size=1);a=self.root/'A.esm';b=self.root/'B.esm';export(w,self.fixture.m,a);export(w,m,b);self.assertEqual(a.read_bytes(),b.read_bytes())
        w.objects=[dict(slot=0,base=(SLOTS['deadmoney.esm']<<24)|0x101,x=100,y=200)]
        self.assertEqual(dependencies(w,m),[0,SLOTS['honesthearts.esm'],SLOTS['deadmoney.esm']]);export(w,m,b)
    def test_mo2_publish_and_launch(self):
        mods=self.root/'mods';mods.mkdir();profile=self.root/'Default';profile.mkdir();exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').write_text('# comment\n+Other\n-Disabled\n');(profile/'plugins.txt').write_text('FalloutNV.esm\nHonestHearts.esm\n');c=Connection(str(exe),str(mods),str(profile),'FNV','NVForever');w=World(size=1);m=load_data(self.root)
        before=(profile/'modlist.txt').read_bytes();r,folder,plugin=c.publish(w,m);self.assertTrue((folder/plugin).exists());self.assertEqual((profile/'modlist.txt').read_bytes(),before);self.assertFalse(c.status(w)[0]);self.assertRaises(ValueError,c.launch,w,m)
        (profile/'modlist.txt').write_text('+'+folder.name+'\n+Other\n');(profile/'plugins.txt').write_text('FalloutNV.esm\n'+plugin+'\n');w.heights[0][0]+=1;c.publish(w,m)
        with patch('mo2.subprocess.Popen') as launch: c.launch(w,m);self.assertEqual(launch.call_args.args[0],[str(exe),'-i','FNV','-p','Default','run','-e','NVForever'])
        (folder/plugin).write_bytes(b'external');self.assertRaisesRegex(ValueError,'externally',c.publish,w,m)
    def test_collision_and_running_guard(self):
        mods=self.root/'mods';mods.mkdir();profile=self.root/'P';profile.mkdir();exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').touch();c=Connection(str(exe),str(mods),str(profile));w=World(size=1);m=load_data(self.root)
        with patch('mo2.active_game',return_value=['nvforever.exe']):self.assertRaisesRegex(ValueError,'Close game',c.publish,w,m)
        old=mods/'Old archive';old.mkdir();(old/(w.edid+'.esm')).touch();self.assertRaisesRegex(ValueError,'already exists',c.publish,w,m)
    def test_route_with_dlc_asset(self):
        m=load_data(self.root);rock=(SLOTS['honesthearts.esm']<<24)|0x101
        w=World(size=1,objects=[dict(slot=0,base=rock,x=100,y=200)],route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30));p=self.root/'Route.esp';export(w,m,p)
        recs=list(walk(p.read_bytes()));doors=[r for r in recs if r.typ=='REFR' and 'XTEL' in r.fields()];self.assertEqual({r.id for r in doors},{0x02000802,0x02000803});self.assertEqual({U('<I',r.fields()['XTEL'])[0] for r in doors},{r.id for r in doors});self.assertEqual(next(r for r in recs if r.id==0x103).data(),m.interiors[0x103].data())
    def test_mo2_dialog(self):
        from app import App
        app=App(self.root/'prefs.json')
        try:
            app.game_master=load_data(self.root);app.mo2_dialog();app.update();self.assertTrue(app.mo2_window.winfo_exists())
            app.mo2_window.destroy()
        finally:app.destroy()
